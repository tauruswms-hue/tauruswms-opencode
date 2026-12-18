"""Maestros paginados y filtrados en el servidor: materiales, clientes y ubicaciones.

Crea una empresa propia con más filas que una página y la borra al final. Requisito: MySQL
para las pruebas de pantalla.
"""

import uuid

import pytest
from conftest import requires_db
from werkzeug.datastructures import MultiDict
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection
from modules.listado_paginado import Pagina, condicion_estado, condicion_texto, ids_elegidos

PASSWORD = 'Test@2024!'


def test_parametros_invalidos_toman_los_valores_por_defecto():
    pag = Pagina(MultiDict({'pagina': '-3', 'por_pagina': '7', 'orden': 'x; DROP', 'dir': 'otro'}),
                 {'codigo': ['m.codigo']}, 'codigo')
    assert (pag.pagina, pag.por_pagina, pag.orden, pag.dir) == (1, 50, 'codigo', 'asc')
    assert pag.order_by() == 'm.codigo ASC'


def test_numeros_de_pagina_con_saltos():
    pag = Pagina(MultiDict({'pagina': '10', 'por_pagina': '25'}), {'c': ['c']}, 'c')
    pag.total = 500                                   # 20 páginas
    assert pag.numeros() == [1, None, 8, 9, 10, 11, 12, None, 20]
    assert (pag.desde, pag.hasta) == (226, 250)


def test_busqueda_por_palabras_y_comodines_escapados():
    sql, params = condicion_texto('aceite 50%', ('a', 'b'))
    assert sql == ' AND (a LIKE %s OR b LIKE %s) AND (a LIKE %s OR b LIKE %s)'
    assert params == ['%aceite%', '%aceite%', '%50\\%%', '%50\\%%']
    assert condicion_texto('   ', ('a',)) == ('', [])
    assert condicion_estado('activos', 'x.activo') == ' AND x.activo = 1'
    assert condicion_estado('cualquiera', 'x.activo') == ''
    assert ids_elegidos(MultiDict([('z', '3'), ('z', 'a'), ('z', '3'), ('z', '5')]), 'z') == [3, 5]


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa paginado', 1)", ('TPG' + suf,))
    tid = ca.lastrowid
    username = 'tpg' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('Rack PG', '', %s)", (tid,))
    rack = cw.lastrowid
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('Muelle PG', 'S', %s)", (tid,))
    muelle = cw.lastrowid
    for i in range(1, 61):                               # 60: más de una página de 50
        activo = 0 if i % 10 == 0 else 1
        cw.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES (%s, %s, %s, %s)",
                   (f'PG-{i:03d}', 'Aceite girasol' if i <= 5 else f'Producto {i}', activo, tid))
        cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES (%s, %s, %s, %s)",
                   (f'CPG-{i:03d}', f'Cliente {i:03d}', activo, tid))
        cw.execute("INSERT INTO ubicaciones (codigo, descipcion, tipoubicacion, activo, tenant_id) "
                   "VALUES (%s, 'Pasillo', %s, %s, %s)", (f'U-{i:03d}', muelle if i > 57 else rack, activo, tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username, 'muelle': muelle}
    for tabla in ('materiales', 'clientes', 'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


@pytest.fixture
def cliente_web(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    return client


def _filas(html, marca):
    """Filas de la grilla: cuántas veces aparece la marca de la primera celda."""
    return html.count(marca)


@requires_db
def test_materiales_por_pagina_busqueda_y_estado(cliente_web):
    html = cliente_web.get('/materiales').get_data(as_text=True)
    assert _filas(html, '<code>PG-') == 50 and 'Mostrando 1 a 50 de 60' in html
    assert '<code>PG-060</code>' in html                 # más nuevos primero
    html = cliente_web.get('/materiales?pagina=2').get_data(as_text=True)
    assert _filas(html, '<code>PG-') == 10 and '<code>PG-001</code>' in html
    html = cliente_web.get('/materiales?q=aceite+girasol&orden=codigo').get_data(as_text=True)
    assert _filas(html, '<code>PG-') == 5 and html.index('PG-001') < html.index('PG-005')
    html = cliente_web.get('/materiales?estado=inactivos').get_data(as_text=True)
    assert _filas(html, '<code>PG-') == 6
    # una página fuera de rango muestra la última
    assert 'Mostrando 51 a 60 de 60' in cliente_web.get('/materiales?pagina=99').get_data(as_text=True)


@requires_db
def test_clientes_ordenados_y_paginados(cliente_web):
    html = cliente_web.get('/clientes?por_pagina=25&orden=razonsocial&dir=desc').get_data(as_text=True)
    assert _filas(html, '<code>CPG-') == 25 and html.index('CPG-060') < html.index('CPG-059')
    assert 'por_pagina=25' in html and 'pagina=3' in html           # enlaces a las otras páginas
    html = cliente_web.get('/clientes?q=CPG-007').get_data(as_text=True)
    assert _filas(html, '<code>CPG-') == 1


@requires_db
def test_ubicaciones_filtros_y_etiquetas(cliente_web, empresa, monkeypatch):
    html = cliente_web.get(f'/ubicaciones?tipo={empresa["muelle"]}').get_data(as_text=True)
    assert _filas(html, '<strong>U-') == 3 and '<strong>U-058</strong>' in html
    assert 'filtrado=1' in html and f'tipo={empresa["muelle"]}' in html
    html = cliente_web.get('/ubicaciones?q=U-01&estado=activos').get_data(as_text=True)
    assert _filas(html, '<strong>U-') == 9                         # U-010 a U-019 menos U-010 (inactiva)
    # Las etiquetas imprimen lo filtrado en todas las páginas, no solo la visible
    capturadas = []
    monkeypatch.setattr('modules.etiquetas_pdf.generar_etiquetas_pdf',
                        lambda etiquetas, titulo='': capturadas.extend(etiquetas) or b'%PDF')
    resp = cliente_web.get('/ubicaciones/exportar/etiquetas?filtrado=1&estado=activos&por_pagina=25')
    assert resp.status_code == 200 and len(capturadas) == 54
