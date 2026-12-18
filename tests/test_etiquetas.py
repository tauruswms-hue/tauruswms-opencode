"""Etiquetas con código de barras: ubicaciones (las de la grilla) y contenedores (con stock o serie nueva).

Crea una empresa propia y la borra al final. Requisito: MySQL.
"""

import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection
from modules.etiquetas_pdf import codigo_imprimible, generar_etiquetas_pdf

PASSWORD = 'Test@2024!'


def _paginas(pdf):
    return pdf.count(b'/Type /Page\n') or pdf.count(b'/Type /Page ') or pdf.count(b'/Type /Page>')


def test_codigo_imprimible():
    assert codigo_imprimible('A-01-02') and codigo_imprimible('C000001')
    assert not codigo_imprimible('') and not codigo_imprimible('ÑANDÚ') and not codigo_imprimible('X' * 41)


def test_pdf_de_a_24_por_hoja():
    etiquetas = [{'codigo': f'U{i:03d}', 'titulo': 'Ubicación', 'detalle': 'Prueba'} for i in range(25)]
    pdf = generar_etiquetas_pdf(etiquetas)
    assert pdf.startswith(b'%PDF') and b'/Count 2' in pdf
    assert b'/Count 1' in generar_etiquetas_pdf([{'codigo': 'ÑANDÚ', 'titulo': 'x'}])   # sin barras, igual se imprime
    assert b'/Count 1' in generar_etiquetas_pdf([])


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa etiquetas', 1)", ('TET' + suf,))
    tid = ca.lastrowid
    username = 'tet' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('Rack', '', %s)", (tid,))
    id_tipo = cw.lastrowid
    cw.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES ('TET-M', 'M', 1, %s)", (tid,))
    id_mat = cw.lastrowid
    ubic = {}
    for codigo, activo in (('TET-A1', 1), ('TET-A2', 1), ('TET-X', 0)):
        cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) VALUES (%s, 'U', %s, %s, %s)",
                   (codigo, id_tipo, activo, tid))
        ubic[codigo] = cw.lastrowid
    cw.execute("INSERT INTO stockcontable (Ubicacion, Material, StockTotal, StockDisponible, IDContenedor, tenant_id) "
               "VALUES (%s, %s, 4, 4, 'Z000002', %s)", (ubic['TET-A1'], id_mat, tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username, 'ubic': ubic}
    for tabla in ('stockcontable', 'materiales', 'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


@pytest.fixture
def capturadas(monkeypatch):
    """Las etiquetas que cada pedido manda al PDF (el PDF va comprimido: no se busca texto en los bytes)."""
    import modules.etiquetas_pdf as modulo
    lista = []
    original = modulo.generar_etiquetas_pdf

    def capturar(etiquetas, titulo='Etiquetas'):
        lista.append(etiquetas)
        return original(etiquetas, titulo)
    monkeypatch.setattr(modulo, 'generar_etiquetas_pdf', capturar)
    return lista


def _entrar(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})


@requires_db
def test_etiquetas_de_ubicaciones(client, empresa, capturadas):
    _entrar(client, empresa)
    assert 'id="linkEtiquetas"' in client.get('/ubicaciones').get_data(as_text=True)
    resp = client.get('/ubicaciones/exportar/etiquetas')          # sin elegir: las activas
    assert resp.status_code == 200 and resp.mimetype == 'application/pdf' and resp.get_data().startswith(b'%PDF')
    assert [e['codigo'] for e in capturadas[-1]] == ['TET-A1', 'TET-A2']
    assert capturadas[-1][0]['titulo'] == 'Ubicación · Rack'
    client.post('/ubicaciones/exportar/etiquetas', data={'ids': [empresa['ubic']['TET-X'], 'basura']})
    assert [e['codigo'] for e in capturadas[-1]] == ['TET-X']


@requires_db
def test_etiquetas_de_contenedores(client, empresa, capturadas):
    _entrar(client, empresa)
    client.get('/stockcontable/exportar/etiquetas?modo=stock&ubicacion=TET-A')
    assert capturadas[-1] == [{'codigo': 'Z000002', 'titulo': 'Contenedor', 'detalle': 'En TET-A1 · TET-M'}]
    resp = client.get('/stockcontable/exportar/etiquetas?modo=serie&prefijo=z&desde=1&cantidad=3&digitos=6')
    assert resp.mimetype == 'application/pdf'
    assert [(e['codigo'], e['detalle']) for e in capturadas[-1]] == [
        ('Z000001', ''), ('Z000002', 'YA TIENE STOCK: no lo uses para otro'), ('Z000003', '')]
    resp = client.get('/stockcontable/exportar/etiquetas?modo=serie&prefijo=LARGO&desde=1&cantidad=2&digitos=9')
    assert resp.status_code == 302
    with client.session_transaction() as s:
        assert any('más de 10 caracteres' in m for _, m in s.get('_flashes', []))
