"""Cerrar sesiones del WMS desde el panel: de un usuario o de toda una empresa.

El panel sube `sesion_version` del usuario o de la empresa; la sesión abierta con la
versión anterior se corta en el próximo request. Cambiar la contraseña desde el panel
también la corta. Requisito: MySQL. Todo lo creado se borra al final.
"""

import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection

PASSWORD = 'Test@2024!'
CERRADA = 'Un administrador cerró su sesión. Inicie sesión nuevamente.'


@pytest.fixture
def empresas():
    """Empresa A con dos usuarios y empresa B con uno."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    cur = admin.cursor()
    datos = {}
    for k, usuarios in (('A', ('a1', 'a2')), ('B', ('b1',))):
        codigo = f'TCS{k}{suf}'
        cur.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", (codigo, 'Empresa ' + codigo))
        tid = cur.lastrowid
        datos[k] = {'tenant_id': tid}
        for u in usuarios:
            username = f'tcs{u}{suf.lower()}'
            cur.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                        "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
            datos[u] = {'id': cur.lastrowid, 'username': username, 'tenant_id': tid}
    admin.commit()
    yield datos
    ids = (datos['A']['tenant_id'], datos['B']['tenant_id'])
    cur = admin.cursor()
    cur.execute("DELETE FROM usuarios WHERE tenant_id IN (%s, %s)", ids)
    cur.execute("DELETE FROM tenants WHERE id IN (%s, %s)", ids)
    admin.commit()
    admin.close()


def _cliente(usuario, password=PASSWORD):
    """Cliente del WMS ya logueado (sin contexto preservado: convive con el del panel)."""
    from app import app as wms_app
    c = wms_app.test_client()
    resp = c.post('/login', data={'username': usuario['username'], 'password': password})
    assert resp.status_code == 302 and resp.headers['Location'].endswith('/'), 'no pudo ingresar'
    _flashes(c)
    return c


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


def _sigue_adentro(client):
    resp = client.get('/recepciones')
    return resp.status_code == 200


def _cortada(client):
    resp = client.get('/recepciones')
    return resp.status_code == 302 and '/login' in resp.headers['Location'] and CERRADA in _flashes(client)


def _cifrado(tenant_id):
    from modules.admin import encode_id
    return encode_id(tenant_id)


@requires_db
def test_cerrar_sesion_de_un_usuario(admin_logged_client, empresas):
    a1, a2 = _cliente(empresas['a1']), _cliente(empresas['a2'])
    resp = admin_logged_client.post(
        f"/admin/usuarios/cerrar-sesion/{empresas['a1']['id']}/{_cifrado(empresas['A']['tenant_id'])}")
    assert resp.status_code == 302
    assert 'Sesión cerrada: el usuario tendrá que volver a ingresar.' in _flashes(admin_logged_client)
    assert _cortada(a1)
    assert _sigue_adentro(a2)
    # Vuelve a entrar y sigue normalmente
    assert _sigue_adentro(_cliente(empresas['a1']))


@requires_db
def test_usuario_de_otra_empresa_no_se_toca(admin_logged_client, empresas):
    a1 = _cliente(empresas['a1'])
    # El id del usuario con el tenant equivocado no cierra nada
    admin_logged_client.post(
        f"/admin/usuarios/cerrar-sesion/{empresas['a1']['id']}/{_cifrado(empresas['B']['tenant_id'])}")
    assert 'Usuario no encontrado para este tenant.' in _flashes(admin_logged_client)
    assert _sigue_adentro(a1)


@requires_db
def test_cerrar_sesiones_de_la_empresa(admin_logged_client, empresas):
    a1, a2, b1 = (_cliente(empresas[u]) for u in ('a1', 'a2', 'b1'))
    admin_logged_client.post(f"/admin/tenants/cerrar-sesiones/{_cifrado(empresas['A']['tenant_id'])}")
    assert ('Sesiones cerradas: todos los usuarios de la empresa tendrán que volver a ingresar.'
            in _flashes(admin_logged_client))
    assert _cortada(a1) and _cortada(a2)
    assert _sigue_adentro(b1)
    assert _sigue_adentro(_cliente(empresas['a2']))


@requires_db
def test_cambio_de_contrasena_corta_la_sesion(admin_logged_client, empresas):
    a1, a2 = _cliente(empresas['a1']), _cliente(empresas['a2'])
    u = empresas['a1']
    base = {'id': u['id'], 'tenant_id': u['tenant_id'], 'username': u['username'], 'nombre': 'Usuario',
            'rol': 'ADMIN', 'activo': '1'}
    admin_logged_client.post('/admin/usuarios/guardar', data=base)   # sin contraseña: no corta
    assert _sigue_adentro(a1)
    admin_logged_client.post('/admin/usuarios/guardar', data={**base, 'password': 'Nueva@2024!'})
    assert _cortada(a1)
    assert _sigue_adentro(a2)
    assert _sigue_adentro(_cliente(u, 'Nueva@2024!'))


@requires_db
def test_sesion_anterior_al_control_sigue_valida(empresas):
    a1 = _cliente(empresas['a1'])
    with a1.session_transaction() as s:
        s.pop('sesion_version')
    assert _sigue_adentro(a1)


@requires_db
def test_login_registra_ultimo_acceso_y_el_panel_muestra_los_botones(admin_logged_client, empresas):
    _cliente(empresas['a1'])
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT ultimo_acceso FROM usuarios WHERE id = %s", (empresas['a1']['id'],))
    assert cur.fetchone()['ultimo_acceso'] is not None
    admin.close()
    html = admin_logged_client.get(f"/admin/tenants/ver/{_cifrado(empresas['A']['tenant_id'])}").get_data(as_text=True)
    assert 'Cerrar sesiones' in html
    assert html.count('title="Cerrar sesión"') == 2
