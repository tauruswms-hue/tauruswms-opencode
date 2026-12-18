"""Conteo cíclico: cada ubicación con stock se cuenta cada N días, las más atrasadas primero.

Crea una empresa propia con cinco ubicaciones con stock y la borra al final. Requisito: MySQL.
"""

import datetime
import uuid

import pytest
from conftest import cambiar_rol, requires_db
from werkzeug.security import generate_password_hash

from modules import conteo_ciclico
from modules.db_config import _get_admin_connection, get_db_connection

PASSWORD = 'Test@2024!'
HOY = datetime.date.today()


def test_tanda():
    assert conteo_ciclico.tanda(5, 3) == 2
    assert conteo_ciclico.tanda(30, 30) == 1
    assert conteo_ciclico.tanda(2, 30) == 1
    assert conteo_ciclico.tanda(0, 30) == 0


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo, conteo_ciclico_dias) VALUES (%s, 'Empresa conteo', 1, 3)",
               ('TCC' + suf,))
    tid = ca.lastrowid
    username = 'tcc' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TCC', '', %s)", (tid,))
    id_tipo = cw.lastrowid
    cw.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES ('TCC-M', 'M', 1, %s)", (tid,))
    id_mat = cw.lastrowid
    ubic = {}
    for codigo in ('U1', 'U2', 'U3', 'U4', 'U5', 'VACIA'):
        cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) VALUES (%s, %s, %s, 1, %s)",
                   ('TCC-' + codigo, codigo, id_tipo, tid))
        ubic[codigo] = cw.lastrowid
        if codigo != 'VACIA':
            cw.execute("INSERT INTO stockcontable (Ubicacion, Material, StockTotal, StockDisponible, IDContenedor, tenant_id) "
                       "VALUES (%s, %s, 3, 3, %s, %s)", (ubic[codigo], id_mat, 'C' + codigo + suf[:4], tid))
    # U1 se contó hace 10 días y U2 hace 1 día; U3, U4 y U5 nunca
    cw.execute("INSERT INTO inventarios_cabecera (numero, estado, tenant_id) VALUES (%s, 'Ajustado', %s)", ('TCC-INV' + suf, tid))
    id_inv = cw.lastrowid
    for codigo, dias in (('U1', 10), ('U2', 1)):
        cw.execute("INSERT INTO inventarios_detalle (id_inventario, id_ubicacion, id_material, stock_sistema, stock_contado, "
                   "fecha_conteo, tenant_id) VALUES (%s, %s, %s, 3, 3, %s, %s)",
                   (id_inv, ubic[codigo], id_mat, datetime.datetime.now() - datetime.timedelta(days=dias), tid))
    wms.commit()
    yield {'tenant_id': tid, 'codigo': 'TCC' + suf, 'username': username, 'ubic': ubic}
    for tabla in ('inventarios_detalle', 'inventarios_cabecera', 'stockcontable', 'materiales', 'ubicaciones',
                  'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


def _ubicaciones_del(id_inventario):
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("SELECT DISTINCT u.codigo FROM inventarios_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion "
               "WHERE d.id_inventario = %s ORDER BY u.codigo", (id_inventario,))
    codigos = [f['codigo'] for f in cw.fetchall()]
    cw.execute("SELECT origen, estado FROM inventarios_cabecera WHERE id = %s", (id_inventario,))
    cab = cw.fetchone()
    wms.close()
    return codigos, cab


def _cerrar(id_inventario):
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("UPDATE inventarios_cabecera SET estado = 'Cerrado' WHERE id = %s", (id_inventario,))
    wms.commit()
    wms.close()


@requires_db
def test_genera_las_mas_atrasadas_y_no_se_superpone(empresa):
    tid = empresa['tenant_id']
    conn = get_db_connection()
    try:
        res = conteo_ciclico.resumen(conn, tid, 3)
        assert (res['ubicaciones'], res['por_dia'], res['atrasadas'], res['abierto']) == (5, 2, 4, None)

        numero, id_inv, ubicaciones, posiciones = conteo_ciclico.generar(conn, tid, 'test', 3)
        assert (ubicaciones, posiciones) == (2, 2)
        codigos, cab = _ubicaciones_del(id_inv)
        assert codigos == ['TCC-U3', 'TCC-U4'] and cab == {'origen': 'ciclico', 'estado': 'Abierto'}
        assert conteo_ciclico.resumen(conn, tid, 3)['abierto']['numero'] == numero

        with pytest.raises(conteo_ciclico.ConteoNoGenerado, match='sigue abierto'):
            conteo_ciclico.generar(conn, tid, 'test', 3)
        _cerrar(id_inv)
        with pytest.raises(conteo_ciclico.ConteoNoGenerado, match='ya se generó'):
            conteo_ciclico.generar(conn, tid, 'test', 3)

        # Mañana: la que nunca se contó (U5) y la más vieja (U1); U3 y U4 no se contaron y vuelven a estar primero
        _, id_inv2, _, _ = conteo_ciclico.generar(conn, tid, 'test', 3, hoy=HOY + datetime.timedelta(days=1))
        assert _ubicaciones_del(id_inv2)[0] == ['TCC-U3', 'TCC-U4']
    finally:
        conn.close()


@requires_db
def test_tarea_programada(empresa):
    resultado = conteo_ciclico.generar_programado(usuario='test', tenant_id=empresa['tenant_id'])
    assert list(resultado) == [empresa['codigo']]
    assert ': 2 ubicación(es), 2 posición(es)' in resultado[empresa['codigo']]
    assert 'sigue abierto' in conteo_ciclico.generar_programado(usuario='test', tenant_id=empresa['tenant_id'])[empresa['codigo']]


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


@requires_db
def test_pantalla_y_boton(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    _flashes(client)
    html = client.get('/inventario').get_data(as_text=True)
    assert 'Conteo cíclico:' in html and '5 ubicación(es) con stock: 2 por día' in html
    assert '4 sin contar hace más de 3 días' in html and 'Generar conteo de hoy' in html
    resp = client.post('/inventario/ciclico/generar')
    assert resp.status_code == 302 and '/inventario/ver/' in resp.headers['Location']
    assert any(m.startswith('Conteo cíclico INV-') for m in _flashes(client))
    html = client.get('/inventario').get_data(as_text=True)
    assert 'badge-ciclico' in html and 'Generar conteo de hoy' not in html


@pytest.fixture
def rol_lector():
    """Rol temporal que solo ve inventarios (como CONSULTA en el seed)."""
    nombre = 'TCC_LECTOR_' + uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO roles (nombre, activo) VALUES (%s, 1)", (nombre,))
    for ruta in ('/inventario', '/inventario/ver/*'):
        ca.execute("INSERT INTO roles_rutas (rol, ruta) VALUES (%s, %s)", (nombre, ruta))
    admin.commit()
    yield nombre
    ca.execute("DELETE FROM roles_rutas WHERE rol = %s", (nombre,))
    ca.execute("DELETE FROM roles WHERE nombre = %s", (nombre,))
    admin.commit()
    admin.close()


@requires_db
def test_sin_permiso_de_crear_no_genera(client, empresa, rol_lector):
    cambiar_rol(empresa['username'], rol_lector)
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    html = client.get('/inventario').get_data(as_text=True)
    assert 'Conteo cíclico:' in html and 'Generar conteo de hoy' not in html
    client.post('/inventario/ciclico/generar')
    conn = get_db_connection()
    try:
        assert conteo_ciclico.resumen(conn, empresa['tenant_id'], 3)['abierto'] is None
    finally:
        conn.close()


@requires_db
def test_parametro_del_panel(admin_logged_client, empresa):
    tid = empresa['tenant_id']
    admin_logged_client.post(f'/admin/parametros/editar/{tid}', data={'nombre': 'Empresa conteo', 'conteo_ciclico_dias': ''})
    assert conteo_ciclico.dias_ciclo(tid) is None
    admin_logged_client.post(f'/admin/parametros/editar/{tid}', data={'nombre': 'Empresa conteo', 'conteo_ciclico_dias': '30'})
    assert conteo_ciclico.dias_ciclo(tid) == 30
