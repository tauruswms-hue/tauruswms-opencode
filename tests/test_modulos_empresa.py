"""Módulos opcionales por empresa (Intercambio, API, App móvil, Reportes).

El panel los habilita o deshabilita en la ficha de la empresa; un módulo apagado no
está disponible para nadie de esa empresa, sea cual sea su rol, y la otra empresa no
se ve afectada. Requisito: MySQL con las tres bases. Todo lo creado se borra al final.
"""

import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.api import _hash_token
from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio import procesar_intercambio
from modules.modulos_empresa import MODULOS_OPCIONALES

PASSWORD = 'Test@2024!'


@pytest.fixture
def empresas():
    """Dos empresas temporales con un usuario ADMIN y un token de API cada una."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    cur = admin.cursor()
    datos = {}
    for k in ('A', 'B'):
        codigo = f'TME{k}{suf}'
        token = uuid.uuid4().hex
        cur.execute("INSERT INTO tenants (codigo, nombre, activo, api_token) VALUES (%s, %s, 1, %s)",
                    (codigo, 'Empresa ' + codigo, _hash_token(token)))
        tid = cur.lastrowid
        username = f'tme{k.lower()}{suf.lower()}'
        cur.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                    "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
        datos[k] = {'codigo': codigo, 'tenant_id': tid, 'username': username, 'token': token}
    admin.commit()
    yield datos
    ids = [d['tenant_id'] for d in datos.values()]
    codigos = [d['codigo'] for d in datos.values()]
    inter = get_intercambio_connection()
    ci = inter.cursor()
    for tabla in ('intercambio_rutas', 'intercambio_log', 'intercambio_salida_stock'):
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s)", codigos)
    inter.commit()
    inter.close()
    wms = get_db_connection()
    cw = wms.cursor()
    for tabla in ('stock_movimientos', 'rutas'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN (%s, %s)", ids)
    wms.commit()
    wms.close()
    cur = admin.cursor()
    cur.execute("DELETE FROM usuarios WHERE tenant_id IN (%s, %s)", ids)
    cur.execute("DELETE FROM tenants WHERE id IN (%s, %s)", ids)   # tenant_modulos se borra en cascada
    admin.commit()
    admin.close()


def _apagar(admin_client, empresa, *modulos):
    """Guarda desde el panel la ficha de módulos con todo encendido salvo `modulos`."""
    from modules.admin import encode_id
    cifrado = encode_id(empresa['tenant_id'])
    datos = {'modulo_' + k: '1' for k in MODULOS_OPCIONALES if k not in modulos}
    return admin_client.post(f'/admin/tenants/modulos/{cifrado}', data=datos)


def _cliente_wms():
    """Cliente del WMS sin contexto preservado: se usa junto al del panel, que sí lo preserva."""
    from app import app as wms_app
    return wms_app.test_client()


def _entrar(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


@requires_db
def test_sin_configurar_todo_habilitado(client, empresas):
    _entrar(client, empresas['A'])
    for ruta in ('/intercambio', '/reportes', '/movil'):
        assert client.get(ruta).status_code == 200, ruta
    resp = client.get('/api/v1/materiales', headers={'Authorization': 'Bearer ' + empresas['A']['token']})
    assert resp.status_code == 200


@requires_db
def test_modulo_apagado_se_bloquea_y_sale_del_menu(admin_logged_client, empresas):
    client = _cliente_wms()
    a, b = empresas['A'], empresas['B']
    resp = _apagar(admin_logged_client, a, 'intercambio', 'reportes', 'movil')
    assert resp.status_code == 302
    assert any('Deshabilitados para esta empresa: Intercambio, App móvil, Reportes' in m
               for m in _flashes(admin_logged_client))

    _entrar(client, a)
    _flashes(client)
    for ruta in ('/intercambio', '/intercambio/procesar', '/reportes', '/reportes/exportar/stock/csv', '/movil'):
        resp = client.get(ruta) if not ruta.endswith('procesar') else client.post(ruta)
        assert resp.status_code == 302 and resp.headers['Location'].endswith('/'), ruta
    assert 'El módulo Intercambio no está habilitado para su empresa.' in _flashes(client)
    inicio = client.get('/').get_data(as_text=True)
    assert 'href="/intercambio"' not in inicio and 'href="/reportes"' not in inicio

    # La otra empresa sigue con todo
    otro = _cliente_wms()
    _entrar(otro, b)
    assert otro.get('/intercambio').status_code == 200
    assert 'href="/intercambio"' in otro.get('/').get_data(as_text=True)


@requires_db
def test_aplica_tambien_a_superadmin(admin_logged_client, empresas):
    client = _cliente_wms()
    from conftest import cambiar_rol
    a = empresas['A']
    cambiar_rol(a['username'], 'SUPERADMIN')
    _apagar(admin_logged_client, a, 'reportes')
    _entrar(client, a)
    assert client.get('/reportes').status_code == 302
    assert client.get('/intercambio').status_code == 200


@requires_db
def test_api_apagada_responde_403(admin_logged_client, empresas):
    client = _cliente_wms()
    a, b = empresas['A'], empresas['B']
    _apagar(admin_logged_client, a, 'api')
    resp = client.get('/api/v1/materiales', headers={'Authorization': 'Bearer ' + a['token']})
    assert resp.status_code == 403
    assert resp.get_json() == {'ok': False, 'error': 'El módulo API no está habilitado para su empresa.'}
    resp = client.get('/api/v1/materiales', headers={'Authorization': 'Bearer ' + b['token']})
    assert resp.status_code == 200


@requires_db
def test_intercambio_apagado_no_aplica_ni_publica(admin_logged_client, empresas):
    a, b = empresas['A'], empresas['B']
    _apagar(admin_logged_client, a, 'intercambio')
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ids = {}
    for k in ('A', 'B'):
        ci.execute("INSERT INTO intercambio_rutas (tenant_codigo, nombre_ruta, accion) VALUES (%s, 'TME-RUTA', 'alta')",
                   (empresas[k]['codigo'],))
        ids[k] = ci.lastrowid
    inter.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    for k in ('A', 'B'):
        cw.execute("INSERT INTO stock_movimientos (tenant_id, fecha, accion, cantidad) VALUES (%s, NOW(), 'AJUSTE', 1)",
                   (empresas[k]['tenant_id'],))
    wms.commit()
    wms.close()

    procesar_intercambio(usuario='test')   # proceso general, como la tarea programada
    inter.commit()
    ci.execute("SELECT id, estado, error_mensaje FROM intercambio_rutas WHERE id IN (%s, %s)", (ids['A'], ids['B']))
    estados = {f['id']: (f['estado'], f['error_mensaje']) for f in ci.fetchall()}
    assert estados[ids['A']][0] == 'error' and 'no tiene habilitado Intercambio' in estados[ids['A']][1]
    assert estados[ids['B']] == ('procesado', None)
    ci.execute("SELECT tenant_codigo FROM intercambio_salida_stock WHERE tenant_codigo IN (%s, %s)",
               (a['codigo'], b['codigo']))
    assert [f['tenant_codigo'] for f in ci.fetchall()] == [b['codigo']]
    inter.close()


@requires_db
def test_panel_muestra_y_vuelve_a_habilitar(admin_logged_client, empresas):
    from modules.admin import encode_id
    a = empresas['A']
    _apagar(admin_logged_client, a, 'movil')
    cifrado = encode_id(a['tenant_id'])
    html = admin_logged_client.get(f'/admin/tenants/ver/{cifrado}').get_data(as_text=True)
    assert 'Módulos habilitados' in html
    assert 'name="modulo_movil" value="1" >' in html            # apagado
    assert 'name="modulo_intercambio" value="1" checked>' in html  # encendido
    _apagar(admin_logged_client, a)   # todo encendido
    _flashes(admin_logged_client)
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT modulo, habilitado FROM tenant_modulos WHERE tenant_id = %s", (a['tenant_id'],))
    assert {f['modulo']: f['habilitado'] for f in cur.fetchall()} == dict.fromkeys(MODULOS_OPCIONALES, 1)
    admin.close()
