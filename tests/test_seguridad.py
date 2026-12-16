"""Tests de seguridad de Fase 1: CSRF, rate limiting, sesión y secretos."""

import datetime
import logging
import re

import pytest

import admin as adm
import app as wms
from modules.bootstrap import check_default_secrets


# --------------------------------------------------------------------------
# CSRF
# --------------------------------------------------------------------------
def test_csrf_post_sin_token_rechazado(client):
    """Con CSRF activo, un POST sin token debe ser rechazado (400)."""
    wms.app.config['WTF_CSRF_ENABLED'] = True
    resp = client.post('/login', data={'username': 'x', 'password': 'y'})
    assert resp.status_code == 400


def test_csrf_post_con_token_aceptado(client):
    """Con CSRF activo, un POST con token válido no debe ser rechazado."""
    import re
    wms.app.config['WTF_CSRF_ENABLED'] = True
    html = client.get('/login').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    resp = client.post('/login', data={
        'username': 'x', 'password': 'y', 'csrf_token': token,
    })
    assert resp.status_code == 200  # credenciales inválidas, pero no CSRF


def test_csrf_header_en_login_admin(admin_client):
    """El login del admin también exige CSRF."""
    adm.app.config['WTF_CSRF_ENABLED'] = True
    resp = admin_client.post('/admin/login', data={
        'username': 'x', 'password': 'y',
    })
    assert resp.status_code == 400


def test_csrf_error_explica_que_no_se_guardo(admin_client):
    """El 400 de CSRF muestra un mensaje claro en vez del genérico."""
    adm.app.config['WTF_CSRF_ENABLED'] = True
    resp = admin_client.post('/admin/login', data={'username': 'x', 'password': 'y'})
    assert resp.status_code == 400
    assert 'Los cambios no se guardaron' in resp.get_data(as_text=True)


def test_csrf_error_json_para_ajax(client):
    """Los requests AJAX reciben JSON en vez de HTML."""
    wms.app.config['WTF_CSRF_ENABLED'] = True
    resp = client.post('/login', json={'username': 'x'})
    assert resp.status_code == 400
    assert resp.get_json()['success'] is False


def test_cookie_de_sesion_admin_no_colisiona_con_wms(admin_client):
    """La cookie 'session' del WMS (mismo host) no invalida la sesión del admin."""
    import re
    adm.app.config['WTF_CSRF_ENABLED'] = True
    assert adm.app.config['SESSION_COOKIE_NAME'] != wms.app.config['SESSION_COOKIE_NAME']
    html = admin_client.get('/admin/login').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    admin_client.set_cookie('session', 'cookie-firmada-por-el-wms', domain='localhost')
    resp = admin_client.post('/admin/login', data={
        'username': 'x', 'password': 'y', 'csrf_token': token,
    })
    assert resp.status_code == 200


# --------------------------------------------------------------------------
# Los gestores de contraseñas no deben ofrecer guardar ni autocompletar
# --------------------------------------------------------------------------
ATRIBUTOS_SIN_GESTOR = (
    'autocomplete="off"',
    'data-1p-ignore',
    'data-bwignore="true"',
    'data-lpignore="true"',
    'data-form-type="other"',
)


def _assert_sin_gestor_de_contrasenas(html):
    cuerpo = re.search(r'<body[^>]*>', html)
    elementos = [
        re.search(r'<form[^>]*>', html),
        re.search(r'<input[^>]*name="username"[^>]*>', html),
        re.search(r'<input[^>]*type="password"[^>]*>', html),
    ]
    assert cuerpo and all(elementos), 'Faltan el body, el form o los campos del login'
    for atributo in ATRIBUTOS_SIN_GESTOR[1:]:
        assert atributo in cuerpo.group(0), f'{atributo} falta en {cuerpo.group(0)[:80]}'
    for elemento in elementos:
        for atributo in ATRIBUTOS_SIN_GESTOR:
            assert atributo in elemento.group(0), f'{atributo} falta en {elemento.group(0)[:80]}'


def _assert_no_store(resp):
    assert resp.headers['Cache-Control'] == 'no-store, no-cache, must-revalidate, max-age=0'
    assert resp.headers['Pragma'] == 'no-cache'
    assert resp.headers['Expires'] == '0'


def test_login_wms_no_ofrece_guardar_contrasena(client):
    _assert_sin_gestor_de_contrasenas(client.get('/login').get_data(as_text=True))


def test_login_admin_no_ofrece_guardar_contrasena(admin_client):
    _assert_sin_gestor_de_contrasenas(admin_client.get('/admin/login').get_data(as_text=True))


def test_login_wms_no_queda_en_cache(client):
    _assert_no_store(client.get('/login'))


def test_login_admin_no_queda_en_cache(admin_client):
    _assert_no_store(admin_client.get('/admin/login'))


# --------------------------------------------------------------------------
# Rate limiting en login
# --------------------------------------------------------------------------
def test_rate_limit_login_bloquea_tras_5(client):
    """6 intentos POST a /login deben dejar el 6to en 429."""
    wms.app.config['RATELIMIT_ENABLED'] = True
    wms.limiter.enabled = True
    wms.limiter.reset()
    for _ in range(5):
        r = client.post('/login', data={'username': 'x', 'password': 'y'})
        assert r.status_code != 429
    resp = client.post('/login', data={'username': 'x', 'password': 'y'})
    assert resp.status_code == 429
    wms.limiter.reset()


def test_rate_limit_admin_login_bloquea_tras_5(admin_client):
    adm.app.config['RATELIMIT_ENABLED'] = True
    from modules.admin import admin_limiter
    admin_limiter.enabled = True
    admin_limiter.reset()
    for _ in range(5):
        r = admin_client.post('/admin/login', data={'username': 'x', 'password': 'y'})
        assert r.status_code != 429
    resp = admin_client.post('/admin/login', data={'username': 'x', 'password': 'y'})
    assert resp.status_code == 429
    admin_limiter.reset()


# --------------------------------------------------------------------------
# Hardening de sesión
# --------------------------------------------------------------------------
def test_config_sesion_hardened():
    assert wms.app.config['SESSION_COOKIE_HTTPONLY'] is True
    assert wms.app.config['SESSION_COOKIE_SAMESITE'] == 'Lax'
    assert wms.app.config['PERMANENT_SESSION_LIFETIME'] == datetime.timedelta(hours=8)
    assert adm.app.config['SESSION_COOKIE_HTTPONLY'] is True
    assert adm.app.config['SESSION_COOKIE_SAMESITE'] == 'Lax'
    assert adm.app.config['PERMANENT_SESSION_LIFETIME'] == datetime.timedelta(hours=8)


def test_login_sesion_permanente(logged_client):
    """Tras login, la sesión debe marcarse como permanente (vida 8h)."""
    with logged_client.session_transaction() as sess:
        assert sess.permanent is True


def test_cookie_http_only_y_samesite(client, usuario_wms):
    """La cookie de sesión debe salir con HttpOnly y SameSite=Lax."""
    resp = client.post('/login', data={
        'username': usuario_wms['username'], 'password': usuario_wms['password'],
    })
    set_cookie = resp.headers.get('Set-Cookie', '')
    assert 'HttpOnly' in set_cookie
    assert 'SameSite=Lax' in set_cookie


# --------------------------------------------------------------------------
# Secretos por defecto
# --------------------------------------------------------------------------
def test_check_secretos_lanza_en_production():
    """En producción, secretos por defecto deben bloquear el arranque."""
    secretos = [
        ('SECRET_KEY', 'taurus-wms-secret-2024-dev'),
        ('ADMIN_SECRET_KEY', 'x'),
        ('SECRET_SALT', 'x'),
        ('DB_ADMIN_PASSWORD', 'x'),
    ]
    with pytest.raises(RuntimeError):
        check_default_secrets('production', secretos, logging.getLogger('test'))


def test_check_secretos_ok_en_dev():
    """En desarrollo no debe lanzar, solo advertir."""
    secretos = [
        ('SECRET_KEY', 'taurus-wms-secret-2024-dev'),
        ('SECRET_SALT', 'x'),
        ('DB_ADMIN_PASSWORD', 'x'),
    ]
    check_default_secrets('development', secretos, logging.getLogger('test'))  # no debe lanzar


def test_admin_check_secretos_lanza_en_production():
    secretos = [
        ('ADMIN_SECRET_KEY', 'taurus-admin-secret-2024-dev'),
        ('SECRET_KEY', 'x'),
        ('SECRET_SALT', 'x'),
        ('DB_ADMIN_PASSWORD', 'x'),
    ]
    with pytest.raises(RuntimeError):
        check_default_secrets('production', secretos, logging.getLogger('test'))


# --------------------------------------------------------------------------
# SQL injection: placeholders en queries
# --------------------------------------------------------------------------
def test_sql_placeholders_en_pedidos():
    """Los queries de pedidos usan %s, no interpolan strings de request."""
    import re
    source = __import__('modules.pedidos', fromlist=['x']).__file__
    with open(source, encoding='utf-8') as f:
        content = f.read()
    # no debe haber f-strings con request.form/args dentro de execute
    patrones_prohibidos = re.findall(
        r'f["\'][^"\']*\{[^}]*request\.(?:form|args|json|values)',
        content)
    assert patrones_prohibidos == []


def _ip_y_esquema(monkeypatch, proxies):
    from flask import Flask, request

    from modules.bootstrap import confiar_en_proxy
    monkeypatch.setenv('TAURUS_PROXIES', proxies)
    app = Flask(__name__)

    @app.route('/ip')
    def ip():
        return f'{request.remote_addr} {request.scheme}'

    confiar_en_proxy(app)
    r = app.test_client().get('/ip', environ_base={'REMOTE_ADDR': '10.0.0.1'},
                              headers={'X-Forwarded-For': '192.168.1.50', 'X-Forwarded-Proto': 'https'})
    return r.get_data(as_text=True)


def test_sin_proxy_ignora_x_forwarded(monkeypatch):
    """Por defecto no se confía en X-Forwarded-*: un cliente no puede cambiar su IP."""
    assert _ip_y_esquema(monkeypatch, '') == '10.0.0.1 http'
    assert _ip_y_esquema(monkeypatch, 'abc') == '10.0.0.1 http'


def test_detras_de_proxy_toma_la_ip_del_cliente(monkeypatch):
    """Con TAURUS_PROXIES=1 el límite de login cuenta la IP del usuario, no la del proxy."""
    assert _ip_y_esquema(monkeypatch, '1') == '192.168.1.50 https'


def test_api_limite_responde_json(client):
    """Pasado el límite de la API, la respuesta es JSON en español, como el resto de sus errores."""
    wms.limiter.enabled = True
    wms.limiter.reset()
    try:
        for _ in range(60):
            assert client.get('/api/v1/materiales').status_code == 401
        resp = client.get('/api/v1/materiales')
        assert resp.status_code == 429
        assert resp.is_json and resp.get_json()['ok'] is False
        assert 'Demasiados pedidos' in resp.get_json()['error']
    finally:
        wms.limiter.reset()


def test_api_ruta_inexistente_responde_json(client):
    resp = client.get('/api/v1/no-existe')
    assert resp.status_code == 404
    assert resp.get_json() == {'ok': False, 'error': 'La URL solicitada no existe en la API.'}
    assert not client.get('/no-existe').is_json


def test_login_bloqueado_muestra_pagina_en_espanol(client):
    wms.limiter.enabled = True
    wms.limiter.reset()
    try:
        for _ in range(6):
            resp = client.post('/login', data={'username': 'x', 'password': 'y'})
        assert resp.status_code == 429
        assert 'Demasiados intentos' in resp.get_data(as_text=True)
    finally:
        wms.limiter.reset()


def test_almacen_de_limites_configurable(monkeypatch):
    from modules.bootstrap import almacen_limites
    monkeypatch.delenv('TAURUS_LIMITER_STORAGE', raising=False)
    assert almacen_limites() == 'memory://'
    monkeypatch.setenv('TAURUS_LIMITER_STORAGE', 'redis://cache:6379')
    assert almacen_limites() == 'redis://cache:6379'
