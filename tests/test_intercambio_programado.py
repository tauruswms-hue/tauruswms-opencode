"""Intercambio programado por empresa y aviso de errores en el inicio.

Cada empresa tiene su frecuencia (tenants.intercambio_frecuencia_min): en cada corrida de la
tarea (NULL), cada N minutos o solo manual (0). La tarea (procesar_programado) saltea a las
que no les toca: sus registros quedan pendientes y su salida sin publicar. El inicio del WMS
avisa los registros en error y los pendientes demorados. Requisito: MySQL con las tres bases.
"""

import datetime
import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio import le_toca, procesar_intercambio, procesar_programado

PASSWORD = 'Test@2024!'
AHORA = datetime.datetime(2026, 12, 18, 10, 0, 0)


def test_le_toca():
    hace = lambda minutos: AHORA - datetime.timedelta(minutes=minutos)
    assert le_toca(None, None, AHORA) and le_toca(None, hace(1), AHORA)
    assert not le_toca(0, None, AHORA) and not le_toca(0, hace(9999), AHORA)
    assert le_toca(60, None, AHORA)
    assert not le_toca(60, hace(30), AHORA)
    assert le_toca(60, hace(60), AHORA)
    assert le_toca(15, hace(14.5), AHORA)          # margen: la corrida anterior terminó unos segundos tarde
    assert not le_toca(15, hace(13), AHORA)


@pytest.fixture
def empresas():
    """Tres empresas: A cada 60 minutos, B en cada corrida, M solo manual; un usuario ADMIN en A."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    cur = admin.cursor()
    datos = {}
    for k, frecuencia in (('A', 60), ('B', None), ('M', 0)):
        codigo = f'TIP{k}{suf}'
        cur.execute("INSERT INTO tenants (codigo, nombre, activo, intercambio_frecuencia_min) VALUES (%s, %s, 1, %s)",
                    (codigo, 'Empresa ' + codigo, frecuencia))
        datos[k] = {'codigo': codigo, 'tenant_id': cur.lastrowid}
    username = f'tipa{suf.lower()}'
    cur.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)",
                (username, generate_password_hash(PASSWORD), datos['A']['tenant_id']))
    datos['A']['username'] = username
    admin.commit()
    datos['huerfano'] = f'TIPX{suf}'   # código sin empresa
    yield datos
    ids = [datos[k]['tenant_id'] for k in 'ABM']
    codigos = [datos[k]['codigo'] for k in 'ABM'] + [datos['huerfano']]
    inter = get_intercambio_connection()
    ci = inter.cursor()
    for tabla in ('intercambio_rutas', 'intercambio_log', 'intercambio_salida_stock'):
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s, %s, %s)", codigos)
    inter.commit()
    inter.close()
    wms = get_db_connection()
    cw = wms.cursor()
    for tabla in ('stock_movimientos', 'rutas'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN (%s, %s, %s)", ids)
    wms.commit()
    wms.close()
    cur = admin.cursor()
    cur.execute("DELETE FROM usuarios WHERE tenant_id IN (%s, %s, %s)", ids)
    cur.execute("DELETE FROM tenants WHERE id IN (%s, %s, %s)", ids)
    admin.commit()
    admin.close()


def _cargar_ruta(codigo):
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("INSERT INTO intercambio_rutas (tenant_codigo, nombre_ruta, accion) VALUES (%s, 'TIP-RUTA', 'alta')",
               (codigo,))
    rid = ci.lastrowid
    inter.commit()
    inter.close()
    return rid


def _estado(rid):
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("SELECT estado FROM intercambio_rutas WHERE id = %s", (rid,))
    estado = ci.fetchone()['estado']
    inter.close()
    return estado


def _ajuste(tenant_id):
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO stock_movimientos (tenant_id, fecha, accion, cantidad) VALUES (%s, NOW(), 'AJUSTE', 1)",
               (tenant_id,))
    wms.commit()
    wms.close()


def _salida(codigo):
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("SELECT COUNT(*) AS n FROM intercambio_salida_stock WHERE tenant_codigo = %s", (codigo,))
    n = ci.fetchone()['n']
    inter.close()
    return n


def _ultima(tenant_id, valor=None, poner=False):
    admin = _get_admin_connection()
    cur = admin.cursor()
    if poner:
        cur.execute("UPDATE tenants SET intercambio_ultima_corrida = %s WHERE id = %s", (valor, tenant_id))
        admin.commit()
    cur.execute("SELECT intercambio_ultima_corrida FROM tenants WHERE id = %s", (tenant_id,))
    resultado = cur.fetchone()['intercambio_ultima_corrida']
    admin.close()
    return resultado


@requires_db
def test_corrida_programada_respeta_la_frecuencia(empresas):
    a, b, m = empresas['A'], empresas['B'], empresas['M']
    ahora = datetime.datetime.now().replace(microsecond=0)
    _ultima(a['tenant_id'], ahora - datetime.timedelta(minutes=10), poner=True)   # A corrió hace 10 minutos
    rutas = {k: _cargar_ruta(empresas[k]['codigo']) for k in 'ABM'}
    huerfano = _cargar_ruta(empresas['huerfano'])
    for k in 'ABM':
        _ajuste(empresas[k]['tenant_id'])

    resultado = procesar_programado(usuario='test', ahora=ahora)
    assert b['codigo'] in resultado['empresas']
    assert a['codigo'] in resultado['omitidas'] and m['codigo'] in resultado['omitidas']
    assert _estado(rutas['B']) == 'procesado'
    assert _estado(rutas['A']) == 'pendiente' and _estado(rutas['M']) == 'pendiente'
    assert _estado(huerfano) == 'error'        # sin empresa: se procesa siempre y queda en error
    assert _salida(b['codigo']) == 1 and _salida(a['codigo']) == 0 and _salida(m['codigo']) == 0
    assert _ultima(b['tenant_id']) == ahora and _ultima(m['tenant_id']) is None

    # Una hora después le toca a A; M (solo manual) sigue esperando
    despues = ahora + datetime.timedelta(minutes=60)
    procesar_programado(usuario='test', ahora=despues)
    assert _estado(rutas['A']) == 'procesado' and _salida(a['codigo']) == 1
    assert _ultima(a['tenant_id']) == despues
    assert _estado(rutas['M']) == 'pendiente'

    # El botón (proceso de la empresa) no mira la frecuencia
    procesar_intercambio(tenant_id=m['tenant_id'], usuario='test')
    assert _estado(rutas['M']) == 'procesado' and _salida(m['codigo']) == 1


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [msg for _, msg in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


@requires_db
def test_panel_guarda_la_frecuencia(admin_logged_client, empresas):
    from modules.admin import encode_id
    a = empresas['A']
    cifrado = encode_id(a['tenant_id'])
    html = admin_logged_client.get(f'/admin/tenants/ver/{cifrado}').get_data(as_text=True)
    assert 'Intercambio programado' in html and '<option value="60" selected>Cada hora</option>' in html

    admin_logged_client.post(f'/admin/tenants/intercambio/{cifrado}', data={'frecuencia': '0'})
    assert 'Intercambio programado: solo manual (botón de la pantalla).' in _flashes(admin_logged_client)
    admin_logged_client.post(f'/admin/tenants/intercambio/{cifrado}', data={'frecuencia': '7'})
    assert 'Frecuencia inválida.' in _flashes(admin_logged_client)
    admin_logged_client.post(f'/admin/tenants/intercambio/{cifrado}', data={'frecuencia': ''})
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT intercambio_frecuencia_min FROM tenants WHERE id = %s", (a['tenant_id'],))
    assert cur.fetchone()['intercambio_frecuencia_min'] is None
    admin.close()


@requires_db
def test_inicio_avisa_errores_y_pendientes_demorados(empresas):
    from app import app as wms_app
    a = empresas['A']
    client = wms_app.test_client()
    client.post('/login', data={'username': a['username'], 'password': PASSWORD})
    assert 'aviso-intercambio' not in client.get('/').get_data(as_text=True)

    rid = _cargar_ruta(a['codigo'])
    assert 'aviso-intercambio' not in client.get('/').get_data(as_text=True)   # pendiente reciente: nada
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("UPDATE intercambio_rutas SET fecha_carga = %s WHERE id = %s",
               (datetime.datetime.now() - datetime.timedelta(hours=2), rid))
    rid_error = _cargar_ruta(a['codigo'])
    ci.execute("UPDATE intercambio_rutas SET estado = 'error', error_mensaje = 'x' WHERE id = %s", (rid_error,))
    inter.commit()
    inter.close()
    html = client.get('/').get_data(as_text=True)
    assert '1 registro(s) del sistema de gestión con error' in html
    assert '1 pendiente(s) sin procesar hace más de una hora' in html
    assert 'href="/intercambio?estado=error"' in html

    # Con Intercambio apagado para la empresa no se avisa
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("INSERT INTO tenant_modulos (tenant_id, modulo, habilitado) VALUES (%s, 'intercambio', 0)",
                (a['tenant_id'],))
    admin.commit()
    admin.close()
    assert 'aviso-intercambio' not in client.get('/').get_data(as_text=True)
