"""Bootstrap compartido por las dos apps Flask (app.py y admin.py).

Evita duplicar en cada app: chequeo de secretos por defecto, hardening de
sesión y handlers de error 404/403/500.
"""

import datetime
import os

# Secretos/passwords de desarrollo cuyo uso en production debe bloquearse.
DEFAULT_SECRETS = (
    'taurus-wms-secret-2024-dev', 'taurus-admin-secret-2024-dev',
    'taurus-wms-salt-2024', 'Admin@2024!', 'Taurus_2001', 'dev-fallback',
    'CAMBIAR',  # placeholder de conexiones.json
)


def check_default_secrets(app_env, secret_vars, logger, label=''):
    """Fuerza el cambio de secretos/passwords por defecto en production.

    `secret_vars` es una lista de tuplas (nombre_var, valor). En production
    lanza RuntimeError; en otros entornos solo loguea un warning.
    """
    encontrados = [f'{k}={v}' for k, v in secret_vars if v and v in DEFAULT_SECRETS]
    if not encontrados:
        return
    mensaje = ('Se detectaron credenciales/secretos por defecto. Cambiarlos '
               'antes de producción: ' + ', '.join(encontrados))
    if app_env == 'production':
        raise RuntimeError(mensaje)
    logger.warning('[SEGURIDAD] %s', mensaje)


def passwords_bd(app_env, logger):
    """Passwords del archivo de conexiones, para pasarlas a check_default_secrets.

    En production un archivo faltante o inválido impide el arranque; en otros
    entornos se loguea el problema y se sigue (los tests sin BD no lo necesitan).
    """
    from modules.db_config import ConexionesError, passwords_conexiones
    try:
        return passwords_conexiones()
    except ConexionesError as e:
        if app_env == 'production':
            raise RuntimeError(str(e)) from None
        logger.error('[CONEXIONES] %s', e)
        return []


def configurar_logging():
    """Formato y nivel del log de las apps (sale por consola; los servicios lo guardan en archivo).

    Nivel: TAURUS_LOG_LEVEL (DEBUG, INFO, WARNING...); por defecto INFO, o
    DEBUG con TAURUS_DEBUG=1. Cada línea lleva fecha, nivel y módulo, así un
    error con código de referencia (modules/errores.py) se ubica en el log.
    """
    import logging

    from dotenv import load_dotenv
    load_dotenv('.env')   # el nivel puede venir del .env, que las apps cargan después
    nivel = os.getenv('TAURUS_LOG_LEVEL', '').strip().upper()
    if not nivel:
        nivel = 'DEBUG' if os.getenv('TAURUS_DEBUG', '').strip().lower() in ('1', 'true', 'si', 'yes') else 'INFO'
    logging.basicConfig(
        level=getattr(logging, nivel, logging.INFO),
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )


def opciones_servidor_desarrollo(app_env, puerto):
    """Opciones de app.run() para arrancar con `python app.py` / `python admin.py`.

    El servidor de Flask es solo para desarrollo: en servidores se usa waitress.
    El modo debug (recarga y depurador interactivo, que permite ejecutar código)
    queda apagado salvo que se pida con TAURUS_DEBUG=1, nunca en production, y
    cuando está prendido escucha solo en 127.0.0.1 para no exponer el
    depurador a la red. Sin debug escucha en TAURUS_HOST (default 0.0.0.0).
    """
    debug = (os.getenv('TAURUS_DEBUG', '').strip().lower() in ('1', 'true', 'si', 'yes')
             and app_env != 'production')
    host = '127.0.0.1' if debug else (os.getenv('TAURUS_HOST', '').strip() or '0.0.0.0')
    return {'host': host, 'port': puerto, 'debug': debug}


def harden_session_config(app, app_env):
    """Aplica el hardening de cookies de sesión."""
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = (app_env == 'production')
    app.config['PERMANENT_SESSION_LIFETIME'] = datetime.timedelta(hours=8)


def almacen_limites():
    """Dónde guardan sus contadores los límites de pedidos (login y API).

    TAURUS_LIMITER_STORAGE, en el formato de Flask-Limiter; por defecto en la
    memoria de la app (`memory://`). Alcanza con un solo proceso de waitress
    (lo habitual: los hilos comparten la memoria), pero cada proceso cuenta por
    su lado y los contadores se pierden al reiniciar. Con varios procesos o
    servidores, un almacén compartido: `redis://host:6379` (requiere el paquete
    `redis`) o `memcached://host:11211` (requiere `pymemcache`).
    """
    from dotenv import load_dotenv
    load_dotenv('.env')   # modules/admin.py crea su limitador antes de que admin.py cargue el .env
    return os.getenv('TAURUS_LIMITER_STORAGE', '').strip() or 'memory://'


def confiar_en_proxy(app, logger=None):
    """Detrás de un proxy inverso (HTTPS), toma la IP y el esquema del cliente de X-Forwarded-*.

    TAURUS_PROXIES = cantidad de proxies delante de la app (default 0: no confía en
    esos encabezados). Sin esto, el límite de intentos de login y el de la API
    contarían a todos los usuarios como una sola IP, la del proxy. No activarlo
    si la app es accesible sin pasar por el proxy: cualquiera podría falsear su IP.
    """
    valor = os.getenv('TAURUS_PROXIES', '').strip()
    try:
        cantidad = int(valor) if valor else 0
    except ValueError:
        cantidad = 0
        if logger:
            logger.warning('TAURUS_PROXIES=%r no es un número: se ignora', valor)
    if cantidad > 0:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=cantidad, x_proto=cantidad, x_host=cantidad)
        if logger:
            logger.info('Detrás de %d proxy(s): se usan los encabezados X-Forwarded-*', cantidad)
    return cantidad


def no_store_login_responses(app, login_paths):
    """Evita que el navegador guarde en caché las respuestas de login.

    Complementa los atributos anti-autofill del HTML: aunque un gestor ignore
    esos atributos, el HTML con el formulario no queda en la caché ni en el
    historial del navegador.
    """
    from flask import request

    rutas = frozenset(login_paths)

    @app.after_request
    def _sin_cache(respuesta):
        if request.path in rutas:
            respuesta.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            respuesta.headers['Pragma'] = 'no-cache'
            respuesta.headers['Expires'] = '0'
        return respuesta


def register_error_handlers(app, logger, template='error.html'):
    """Registra handlers globales de error con una plantilla por app."""
    app_name = app.name or ''

    @app.errorhandler(404)
    def not_found(_e):
        logger.warning('%s 404 Not Found: %s', app_name, request_path())
        if request_path().startswith('/api/'):
            from flask import jsonify
            return jsonify(ok=False, error='La URL solicitada no existe en la API.'), 404
        return render_error(template, 404, 'Página no encontrada',
                            'La URL solicitada no existe o fue movida.')

    @app.errorhandler(429)
    def demasiados_pedidos(e):
        logger.warning('%s 429 Too Many Requests: %s (%s)', app_name, request_path(), e.description)
        mensaje = f'Demasiados pedidos seguidos (límite: {e.description}). Espere un momento e intente nuevamente.'
        if wants_json() or request_path().startswith('/api/'):
            from flask import jsonify
            return jsonify(ok=False, success=False, error=mensaje), 429
        return render_error(template, 429, 'Demasiados intentos', mensaje)

    @app.errorhandler(403)
    def forbidden(_e):
        logger.warning('%s 403 Forbidden: %s', app_name, request_path())
        return render_error(template, 403, 'Acceso denegado',
                            'No tiene permisos para acceder a este recurso.')

    from flask_wtf.csrf import CSRFError

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        # Token CSRF ausente/vencido: casi siempre la sesión expiró o la cookie
        # fue reemplazada. Mantiene el 400 pero explica qué hacer.
        logger.warning('%s CSRF rechazado en %s: %s', app_name, request_path(), e.description)
        mensaje = 'La sesión expiró o el formulario quedó vencido'
        detalle = ('Los cambios no se guardaron. Recargue la página (o vuelva a '
                   'iniciar sesión) e intente nuevamente.')
        if wants_json():
            from flask import jsonify
            return jsonify(success=False, error=f'{mensaje}. {detalle}'), 400
        return render_error(template, 400, mensaje, detalle)

    @app.errorhandler(500)
    def internal_error(e):
        from modules.errores import nueva_referencia
        ref = nueva_referencia()
        original = getattr(e, 'original_exception', None) or e
        logger.error('[%s] %s 500 Error en %s: %r', ref, app_name, request_path(), original,
                     exc_info=original if isinstance(original, BaseException) else True)
        detalle = f'Ocurrió un error inesperado (código {ref}). Si se repite, informe el código al administrador.'
        if wants_json() or request_path().startswith('/api/'):
            from flask import jsonify
            return jsonify(ok=False, success=False, error=detalle), 500
        return render_error(template, 500, 'Error interno del servidor', detalle)


def request_path():
    from flask import request
    return request.path


def wants_json():
    """True si el request es AJAX/JSON (fetch con JSON o X-Requested-With)."""
    from flask import request
    if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return True
    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    return best == 'application/json' and request.accept_mimetypes[best] > request.accept_mimetypes['text/html']


def render_error(template, codigo, mensaje, detalle):
    from flask import render_template
    return render_template(template, codigo=codigo, mensaje=mensaje, detalle=detalle), codigo
