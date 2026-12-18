"""Vencimientos: aviso de lotes próximos a vencer y bloqueo del stock vencido.

Crea una empresa propia (usuario, ubicación, material y posiciones con distintos
vencimientos) y la borra al final. Requisito: MySQL.
"""

import datetime
import uuid

import pytest
from conftest import cambiar_rol, requires_db
from werkzeug.security import generate_password_hash

from modules import vencimientos
from modules.db_config import _get_admin_connection, get_db_connection

PASSWORD = 'Test@2024!'
HOY = datetime.date.today()


def _dia(n):
    return HOY + datetime.timedelta(days=n)


# contenedor: (tipo de stock, vencimiento, saliendo)
POSICIONES = {
    'V1': ('Libre Venta', _dia(-1), 0),    # vencido: se bloquea
    'V2': ('Calidad', _dia(-10), 0),       # vencido: se bloquea
    'V3': ('Libre Venta', _dia(-1), 5),    # vencido con OMC en curso: no se toca
    'H': ('Libre Venta', _dia(0), 0),      # vence hoy: todavía se usa
    'P': ('Libre Venta', _dia(10), 0),     # próximo
    'F': ('Libre Venta', _dia(60), 0),     # fuera del aviso de 30 días
    'B': ('Bloqueado', _dia(-5), 0),       # ya bloqueado: no se lista
    'N': ('Libre Venta', None, 0),         # sin vencimiento
}


def test_situacion():
    assert vencimientos._situacion(-1) == 'Vencido'
    assert vencimientos._situacion(0) == 'Vence hoy'
    assert vencimientos._situacion(1) == 'Vence mañana'
    assert vencimientos._situacion(12) == 'Vence en 12 días'


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa vencimientos', 1)", ('TVE' + suf,))
    tid = ca.lastrowid
    username = 'tve' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TVE', '', %s)", (tid,))
    id_tipo = cw.lastrowid
    cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) VALUES ('TVE-U', 'U', %s, 1, %s)",
               (id_tipo, tid))
    id_ubic = cw.lastrowid
    cw.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES ('TVE-M', 'Yogur', 1, %s)", (tid,))
    id_mat = cw.lastrowid
    ids = {}
    for cont, (tipo, venc, saliendo) in POSICIONES.items():
        cw.execute("INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, FechaVencimiento, StockTotal, "
                   "StockDisponible, StockSaliendo, IDContenedor, tenant_id) VALUES (%s, %s, %s, %s, %s, 10, %s, %s, %s, %s)",
                   (id_ubic, id_mat, 'L-' + cont, tipo, venc, 10 - saliendo, saliendo, cont + suf[:4], tid))
        ids[cont] = cw.lastrowid
    wms.commit()
    yield {'tenant_id': tid, 'codigo': 'TVE' + suf, 'username': username, 'ids': ids}
    for tabla in ('stock_movimientos', 'stockcontable', 'materiales', 'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


def _tipos(empresa):
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("SELECT ID, TipoStock FROM stockcontable WHERE tenant_id = %s", (empresa['tenant_id'],))
    por_id = {f['ID']: f['TipoStock'] for f in cw.fetchall()}
    wms.close()
    return {cont: por_id[i] for cont, i in empresa['ids'].items()}


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


def _entrar(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    _flashes(client)


@requires_db
def test_listar_y_resumen(empresa):
    conn = get_db_connection()
    try:
        filas = vencimientos.listar(conn, empresa['tenant_id'], 30)
        assert [f['Lote'] for f in filas] == ['L-V2', 'L-V1', 'L-V3', 'L-H', 'L-P']
        por_lote = {f['Lote']: f for f in filas}
        assert por_lote['L-H']['situacion'] == 'Vence hoy' and not por_lote['L-H']['vencido']
        assert por_lote['L-V3']['en_omc'] and por_lote['L-V1']['vencido']
        assert vencimientos.resumen(conn, empresa['tenant_id'], 30) == {'vencidos': 3, 'proximos': 2, 'dias': 30}
        assert vencimientos.resumen(conn, empresa['tenant_id'], 90)['proximos'] == 3
    finally:
        conn.close()


@requires_db
def test_inicio_y_reportes_avisan(client, empresa):
    _entrar(client, empresa)
    html = client.get('/').get_data(as_text=True)
    assert 'aviso-vencimientos' in html
    assert '3 posición(es) con stock vencido sin bloquear' in html and '2 vencen en los próximos 30 días' in html
    html = client.get('/reportes').get_data(as_text=True)
    assert 'Vencimientos (5)' in html and 'Bloquear vencidos' in html
    resp = client.get('/reportes/exportar/vencimientos/csv')
    assert resp.status_code == 200 and 'L-V2' in resp.get_data(as_text=True)


@requires_db
def test_bloquear_desde_la_pantalla(client, empresa):
    _entrar(client, empresa)
    resp = client.post('/stockcontable/editar/bloquear-vencidos')
    assert resp.status_code == 302 and resp.headers['Location'].endswith('/reportes#vencimientos')
    mensajes = _flashes(client)
    assert 'Se bloquearon 2 posición(es) con stock vencido.' in mensajes
    assert any('1 posición(es) vencidas tienen una OMC en curso' in m for m in mensajes)
    tipos = _tipos(empresa)
    assert tipos['V1'] == tipos['V2'] == 'Bloqueado'
    assert tipos['V3'] == tipos['H'] == tipos['P'] == 'Libre Venta'
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("SELECT detalle FROM stock_movimientos WHERE tenant_id = %s AND accion = 'BLOQUEO_VENCIDO'",
               (empresa['tenant_id'],))
    detalles = sorted(f['detalle'] for f in cw.fetchall())
    wms.close()
    assert len(detalles) == 2 and any('Calidad → Bloqueado (10 unidades)' in d for d in detalles)
    # Lo ya bloqueado no se vuelve a tocar
    client.post('/stockcontable/editar/bloquear-vencidos')
    assert not any(m.startswith('Se bloquearon') for m in _flashes(client))


@requires_db
def test_sin_permiso_no_bloquea(client, empresa):
    cambiar_rol(empresa['username'], 'CONSULTA')
    _entrar(client, empresa)
    assert 'Bloquear vencidos' not in client.get('/reportes').get_data(as_text=True)
    client.post('/stockcontable/editar/bloquear-vencidos')
    assert _tipos(empresa)['V1'] == 'Libre Venta'


@requires_db
def test_tarea_programada_respeta_el_parametro(empresa):
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("UPDATE tenants SET bloquear_vencidos = 0 WHERE id = %s", (empresa['tenant_id'],))
    admin.commit()
    assert vencimientos.bloquear_programado(usuario='test', tenant_id=empresa['tenant_id']) == {}
    assert _tipos(empresa)['V1'] == 'Libre Venta'
    ca.execute("UPDATE tenants SET bloquear_vencidos = 1 WHERE id = %s", (empresa['tenant_id'],))
    admin.commit()
    admin.close()
    resultado = vencimientos.bloquear_programado(usuario='test', tenant_id=empresa['tenant_id'])
    assert resultado == {empresa['codigo']: {'bloqueados': 2, 'en_omc': 1}}
    assert _tipos(empresa)['V2'] == 'Bloqueado'


@requires_db
def test_parametros_del_panel(admin_logged_client, empresa):
    tid = empresa['tenant_id']
    html = admin_logged_client.get(f'/admin/parametros/editar/{tid}').get_data(as_text=True)
    assert 'name="dias_aviso_vencimiento"' in html and 'id="bloquear_vencidos" name="bloquear_vencidos" value="1" checked' in html
    admin_logged_client.post(f'/admin/parametros/editar/{tid}',
                             data={'nombre': 'Empresa vencimientos', 'dias_aviso_vencimiento': '15'})
    assert vencimientos.parametros(tid) == {'dias': 15, 'bloquear': False}
    admin_logged_client.post(f'/admin/parametros/editar/{tid}',
                             data={'nombre': 'Empresa vencimientos', 'dias_aviso_vencimiento': '-3'})
    assert vencimientos.parametros(tid)['dias'] == 15
