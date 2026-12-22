import datetime
import json
import logging
import os
import time
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash

from modules.bootstrap import configurar_logging

configurar_logging()
logger = logging.getLogger(__name__)

from modules import vencimientos
from modules.api import api_bp
from modules.bootstrap import (
    almacen_limites,
    check_default_secrets,
    confiar_en_proxy,
    harden_session_config,
    no_store_login_responses,
    opciones_servidor_desarrollo,
    passwords_bd,
    register_error_handlers,
)
from modules.categorias import categorias_bp
from modules.clases_pedido import clases_pedido_bp
from modules.clientes import clientes_bp
from modules.context import (
    LOGIN_IDLE_TIMEOUT_SECONDS,
    SESSION_MAX_AGE_SECONDS,
    destino_volver,
    get_tenant_filter,
    url_volver,
)
from modules.db_config import (
    _get_admin_connection,
    get_db_connection,
    get_db_engine,
    get_wms_runtime_config,
    probar_conexion,
    ruta_conexiones,
)
from modules.despacho import despacho_bp
from modules.errores import error_archivo, error_interno
from modules.intercambio import alertas_empresa, intercambio_bp
from modules.inventario import inventario_bp
from modules.materiales import materiales_bp
from modules.modulos_empresa import mensaje_deshabilitado, modulo_de_ruta, modulos_deshabilitados
from modules.movil import movil_bp
from modules.navegacion import (
    MAX_FAVORITOS,
    MODOS,
    RUTAS_VALIDAS,
    SECCIONES_CLAVES,
    construir_navegacion,
    normalizar_preferencias,
)
from modules.omc import omc_bp
from modules.parametros import parametros_bp
from modules.pedidos import pedidos_bp
from modules.permisos_cache import obtener_rutas_cached
from modules.preparacion import preparacion_bp
from modules.proveedores import proveedores_bp
from modules.recepciones import recepciones_bp
from modules.reportes import reportes_bp
from modules.rutas import rutas_bp
from modules.schema_generator import ROUTE_CATALOG
from modules.sql_dialect import quote as sql_quote
from modules.stockcontable import stockcontable_bp
from modules.tipos_almacenamiento import tipos_almacenamiento_bp
from modules.tipoubicacion import tipoubicacion_bp
from modules.transportes import transportes_bp
from modules.ubicaciones import ubicaciones_bp
from modules.unidades import unidades_bp
from modules.vlm_consultas import vlm_consultas_bp
from modules.vlm_equipos import vlm_equipos_bp
from modules.vlm_picking import vlm_picking_bp
from modules.zonas import zonas_bp

app = Flask(__name__)
app.register_blueprint(materiales_bp)
app.register_blueprint(ubicaciones_bp)
app.register_blueprint(parametros_bp)
app.register_blueprint(unidades_bp)
app.register_blueprint(tipoubicacion_bp)
app.register_blueprint(categorias_bp)
app.register_blueprint(proveedores_bp)
app.register_blueprint(clientes_bp)
app.register_blueprint(transportes_bp)
app.register_blueprint(rutas_bp)
app.register_blueprint(pedidos_bp)
app.register_blueprint(preparacion_bp)
app.register_blueprint(clases_pedido_bp)
app.register_blueprint(stockcontable_bp)
app.register_blueprint(recepciones_bp)
app.register_blueprint(zonas_bp)
app.register_blueprint(tipos_almacenamiento_bp)
app.register_blueprint(vlm_equipos_bp)
app.register_blueprint(vlm_picking_bp)
app.register_blueprint(vlm_consultas_bp)
app.register_blueprint(omc_bp)
app.register_blueprint(inventario_bp)
app.register_blueprint(despacho_bp)
app.register_blueprint(intercambio_bp)
app.register_blueprint(movil_bp)
app.register_blueprint(api_bp)
app.register_blueprint(reportes_bp)

env_path = Path('.') / '.env'
load_dotenv(dotenv_path=env_path)

APP_ENV = os.getenv('APP_ENV', 'development').strip().lower()

_SECRET_KEY = os.getenv('SECRET_KEY')
if not _SECRET_KEY:
    raise RuntimeError("Falta SECRET_KEY en .env (ver .env.example)")
app.secret_key = _SECRET_KEY

check_default_secrets(APP_ENV, [
    ('SECRET_KEY', os.getenv('SECRET_KEY')),
    ('ADMIN_SECRET_KEY', os.getenv('ADMIN_SECRET_KEY')),
    ('SECRET_SALT', os.getenv('SECRET_SALT')),
    *passwords_bd(APP_ENV, logger),
], logger)

harden_session_config(app, APP_ENV)
confiar_en_proxy(app, logger)

csrf = CSRFProtect(app)
csrf.exempt(api_bp)

limiter = Limiter(key_func=get_remote_address, storage_uri=almacen_limites(), app=app)
limiter.limit("60 per minute")(api_bp)

register_error_handlers(app, logger)
no_store_login_responses(app, ('/login',))


# ============================================================================
# FUNCIONES GENERALES
# ============================================================================
def verificar_mysql():
    try:
        conn = get_db_connection()
        conn.close()
        return True, "✅ Motor BD Conectado"
    except Exception as e:
        # El detalle (host, usuario, motivo) va al log, no a la pantalla
        logger.warning("Motor BD no disponible: %r", e)
        return False, "⚠️ Motor BD no disponible (detalle en el log del servidor)"


def _version_permisos():
    """Versión global de permisos: cambia en el panel y cruza procesos."""
    conn = _get_admin_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT valor FROM configuracion WHERE clave = %s", ('permisos_version',))
        fila = cursor.fetchone()
        return fila['valor'] if fila else '0'
    finally:
        cursor.close()
        conn.close()


def obtener_rutas_por_rol(rol):
    """Obtiene las rutas habilitadas para un rol específico.

    roles_rutas vive en taurus_admin, no en taurus_wms. El resultado se cachea
    por (rol, versión): el panel incrementa la versión al cambiar roles o rutas,
    así el cambio aplica en el siguiente request aunque sean procesos distintos.
    """

    def _consultar():
        conn = _get_admin_connection()
        cursor = conn.cursor()

        # Un rol desactivado no otorga permisos aunque conserve filas en roles_rutas.
        sentencia = """
            SELECT rr.ruta FROM roles_rutas rr
            JOIN roles r ON r.nombre = rr.rol AND r.activo
            WHERE rr.rol = %s
        """
        cursor.execute(sentencia, (rol,))
        rutas = cursor.fetchall()

        cursor.close()
        conn.close()

        # Si hay una ruta con '*', significa acceso total
        for ruta in rutas:
            if ruta['ruta'] == '*':
                return ['*']  # Acceso total

        # Si no, devolver la lista de rutas específicas
        return [ruta['ruta'] for ruta in rutas]

    try:
        version = _version_permisos()
    except Exception as e:
        logger.error("Error al leer la versión de permisos: %s", e)
        version = '0'
    try:
        return obtener_rutas_cached(rol, _consultar, version=version)
    except Exception as e:
        logger.error("Error al obtener rutas por rol: %s", e)
        return []


def _match_permiso(permiso, path, ruta):
    """Evalúa si un patrón de permiso coincide con el path/endpoint actual."""
    if permiso == path or (ruta and permiso == ruta):
        return True
    if permiso.endswith('/*'):
        base = permiso[:-2]
        return path == base or path.startswith(base + '/')
    if permiso.endswith('*'):
        return path.startswith(permiso[:-1])
    return False


def _ruta_en_catalogo(path):
    """Indica si el path actual es una ruta gestionada por roles (ROUTE_CATALOG)."""
    for grupo in ROUTE_CATALOG:
        for permiso in grupo['rutas']:
            if _match_permiso(permiso, path, None):
                return True
    return False


def verificar_permiso_ruta(ruta, rol):
    """Verifica si un rol tiene permiso para acceder a la ruta actual.

    Los permisos se evalúan contra el path real (request.path) con soporte de
    comodines:
      - exacto:      "/materiales"
      - prefijo:     "/inventario/*" cubre "/inventario" y "/inventario/crear"
      - parcial:     "/recepciones/buscar_*" cubre cualquier subruta
      - acceso total: "*"

    Las rutas que no están en ROUTE_CATALOG no se controlan por roles: solo
    requieren autenticación (login, logout, index, helpers internos, etc.).
    """
    if not rol:
        return False

    # SUPERADMIN tiene acceso total (coherente con el middleware)
    if rol == 'SUPERADMIN':
        return True

    rutas_habilitadas = session.get('rutas_permitidas')
    if rutas_habilitadas is None:
        rutas_habilitadas = obtener_rutas_por_rol(rol)

    # Si tiene acceso total (*)
    if '*' in rutas_habilitadas:
        return True

    path = request.path

    # Rutas no gestionadas por roles: solo requieren autenticación
    if not _ruta_en_catalogo(path):
        return True

    return any(_match_permiso(permiso, path, ruta) for permiso in rutas_habilitadas)


def tiene_permiso_ruta(path_objetivo):
    """Indica si el usuario actual tiene permiso sobre una ruta (para la UI).

    Un módulo opcional deshabilitado para la empresa no se ofrece a nadie (ni a SUPERADMIN).
    """
    if modulo_de_ruta(path_objetivo) in getattr(g, 'modulos_off', ()):
        return False
    rol = session.get('rol')
    if not rol:
        return False
    if rol == 'SUPERADMIN':
        return True
    rutas = session.get('rutas_permitidas')
    if not rutas:
        rutas = obtener_rutas_por_rol(rol)
    if '*' in rutas:
        return True
    return any(_match_permiso(permiso, path_objetivo, None) for permiso in rutas)


app.jinja_env.globals['tiene_permiso_ruta'] = tiene_permiso_ruta


@app.context_processor
def inyectar_navegacion():
    """Entrega a las plantillas el menú filtrado y el enlace de retorno (?desde=)."""

    if 'user_id' not in session:
        return {'nav': construir_navegacion(lambda _ruta: False, request.path, {}), 'volver': None}

    # Los enlaces entre transacciones pasan ?desde=<modulo>; el destino sale de
    # una lista cerrada y se oculta si el rol no tiene permiso sobre esa ruta.
    volver = None
    desde = request.args.get('desde')
    destino = destino_volver(desde)
    url = url_volver(desde, request.args.get('cliente'), request.args.get('id_pedido'))
    if destino and url and tiene_permiso_ruta(url.partition('?')[0]):
        volver = {'url': url, 'etiqueta': destino[1]}

    def puede_mostrarse(ruta):
        # Las rutas fuera de ROUTE_CATALOG sólo exigen login (caso de '/' y '/estado').
        return not _ruta_en_catalogo(ruta) or tiene_permiso_ruta(ruta)

    return {
        'nav': construir_navegacion(
            puede_mostrarse,
            request.path,
            session.get('sidebar_collapsed', {}),
        ),
        'volver': volver,
    }


def verificar_permiso_decorator(f):
    """Decorador para verificar permisos en rutas específicas"""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Debe iniciar sesión para acceder a esta página', 'error')
            return redirect(url_for('login'))

        rol = session.get('rol')
        ruta_actual = request.endpoint

        if not verificar_permiso_ruta(ruta_actual, rol):
            flash('No tiene permisos para acceder a esta página', 'error')
            return redirect(url_for('index'))

        return f(*args, **kwargs)

    return decorated_function


# ============================================================================
# RUTAS PRINCIPALES
# ============================================================================
@app.route('/')
def index():
    if 'user_id' not in session or 'login_timestamp' not in session:
        return redirect(url_for('login'))

    tiempo_transcurrido = time.time() - session['login_timestamp']
    if tiempo_transcurrido > SESSION_MAX_AGE_SECONDS:
        session.clear()
        flash('La sesión ha expirado. Por favor, inicie sesión nuevamente.', 'info')
        return redirect(url_for('login'))

    # Renovar timestamp en cada visita al dashboard
    session['login_timestamp'] = time.time()

    estado_db = verificar_mysql()

    tenant_id = get_tenant_filter()
    pedidos_por_estado = {'Pendiente': 0, 'Preparado': 0, 'Despachado': 0}
    stock_por_tipo = {'Libre Venta': 0, 'Calidad': 0, 'Bloqueado': 0, 'Mal Estado': 0}
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT estado, COUNT(*) as total 
            FROM pedidos_cabecera 
            WHERE (%s IS NULL OR tenant_id = %s)
            GROUP BY estado
        """, (tenant_id, tenant_id))
        for row in cursor.fetchall():
            if row['estado'] in pedidos_por_estado:
                pedidos_por_estado[row['estado']] = row['total']

        cursor.execute("""
            SELECT TipoStock, SUM(StockTotal) AS total
            FROM stockcontable
            WHERE (%s IS NULL OR tenant_id = %s)
            GROUP BY TipoStock
        """, (tenant_id, tenant_id))
        for row in cursor.fetchall():
            clave = str(row['TipoStock']).upper()
            for k in stock_por_tipo:
                if k.upper() == clave:
                    stock_por_tipo[k] = int(row['total'])
                    break

        cursor.execute(f"""
            SELECT t.{sql_quote('descripcion')} AS tipo_ubi, SUM(sc.StockTotal) AS total
            FROM stockcontable sc
            JOIN ubicaciones u  ON sc.Ubicacion = u.id
            JOIN tipoubicacion t ON u.tipoubicacion = t.id
            WHERE (%s IS NULL OR sc.tenant_id = %s)
            GROUP BY t.id, t.{sql_quote('descripcion')}
            ORDER BY total DESC
        """, (tenant_id, tenant_id))
        stock_por_tipo_ubi = [
            {'tipo': row['tipo_ubi'], 'total': int(row['total'])}
            for row in cursor.fetchall()
        ]

        cursor.execute("""
            SELECT COUNT(*) as total 
            FROM recepciones_cabecera 
            WHERE estado = 'Abierta' AND (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        row = cursor.fetchone()
        recepciones_abiertas = row['total'] if row else 0

        cursor.execute("""
            SELECT COUNT(*) as total 
            FROM omc 
            WHERE estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        row = cursor.fetchone()
        omc_pendientes = row['total'] if row else 0

        cursor.close()
        conn.close()
    except Exception:
        stock_por_tipo_ubi = []
        recepciones_abiertas = 0
        omc_pendientes = 0

    stock_total = sum(stock_por_tipo.values())

    return render_template('index.html',
                           estado_db=estado_db[1],
                           estado_db_ok=estado_db[0],
                           pedidos_por_estado=pedidos_por_estado,
                           stock_por_tipo=stock_por_tipo,
                           stock_total=stock_total,
                           stock_por_tipo_ubi=stock_por_tipo_ubi,
                           recepciones_abiertas=recepciones_abiertas,
                           omc_pendientes=omc_pendientes,
                           aviso_intercambio=_aviso_intercambio(tenant_id),
                           aviso_vencimientos=_aviso_vencimientos(tenant_id))


def _aviso_vencimientos(tenant_id):
    """Stock vencido sin bloquear y lotes próximos a vencer, para quien puede ver Reportes."""
    if not tenant_id or not tiene_permiso_ruta('/reportes'):
        return None
    try:
        dias = vencimientos.parametros(tenant_id)['dias']
        conn = get_db_connection()
        try:
            res = vencimientos.resumen(conn, tenant_id, dias)
        finally:
            conn.close()
    except Exception:
        logger.warning('No se pudo leer el aviso de vencimientos', exc_info=True)
        return None
    return res if res['vencidos'] or res['proximos'] else None


def _aviso_intercambio(tenant_id):
    """Registros de Intercambio en error o pendientes hace rato, para quien puede ver esa pantalla."""
    if not tenant_id or not tiene_permiso_ruta('/intercambio'):
        return None
    alertas = alertas_empresa(tenant_id)
    if not alertas or not (alertas['errores'] or alertas['demorados']):
        return None
    return alertas


def _registrar_acceso(usuario_id):
    """Guarda la fecha del último ingreso (la muestra la ficha de la empresa en el panel)."""
    try:
        conn = _get_admin_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE usuarios SET ultimo_acceso = %s WHERE id = %s",
                           (datetime.datetime.now(), usuario_id))
            conn.commit()
            cursor.close()
        finally:
            conn.close()
    except Exception:
        logger.warning("No se pudo registrar el último acceso del usuario %s", usuario_id, exc_info=True)


# ============================================================================
@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per 15 minutes", methods=['POST'])
def login():
    if 'user_id' in session and 'login_timestamp' in session:
        tiempo_transcurrido = time.time() - session['login_timestamp']
        if tiempo_transcurrido <= LOGIN_IDLE_TIMEOUT_SECONDS:  # 5 minutos
            return redirect(url_for('index'))
        else:
            session.clear()
            flash('La sesión ha expirado. Por favor, inicie sesión nuevamente.', 'info')

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password')
        if not username or not password:
            flash('Debe ingresar usuario y contraseña', 'error')
            return render_template('login.html')
        try:
            conn = _get_admin_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.id, u.username, u.password_hash, u.nombre, u.rol, u.tenant_id, u.activo as usuario_activo,
                       t.nombre as tenant_nombre, t.activo as tenant_activo,
                       u.sidebar_preferences, u.sesion_version, t.sesion_version AS tenant_sesion_version
                FROM usuarios u 
                JOIN tenants t ON u.tenant_id = t.id 
                WHERE u.username = %s
            """, (username,))
            usuario = cursor.fetchone()
            cursor.close()
            conn.close()

            if not usuario:
                flash('Usuario o contraseña incorrectos', 'error')
            elif not usuario['usuario_activo']:
                flash('El usuario está desactivado. Contacte al administrador.', 'error')
            elif not usuario['tenant_activo']:
                flash('La empresa está desactivada. Contacte al administrador.', 'error')
            elif check_password_hash(usuario['password_hash'], password):
                if not usuario['tenant_id']:
                    flash('Error: El usuario no tiene un tenant asignado. Contacte al administrador.', 'error')
                    return render_template('login.html')
                
                session['user_id'] = usuario['id']
                session['username'] = usuario['username']
                session['nombre'] = usuario['nombre']
                session['rol'] = usuario['rol']
                session['login_timestamp'] = time.time()
                session.permanent = True
                session['tenant_id'] = usuario['tenant_id']
                session['tenant_nombre'] = usuario['tenant_nombre']
                session['sesion_version'] = list(_version_sesion(usuario))
                _registrar_acceso(usuario['id'])

                rutas_permitidas = obtener_rutas_por_rol(usuario['rol'])
                session['rutas_permitidas'] = rutas_permitidas

                sidebar_prefs = usuario.get('sidebar_preferences')
                if sidebar_prefs:
                    session['sidebar_collapsed'] = json.loads(sidebar_prefs) if isinstance(sidebar_prefs, str) else sidebar_prefs
                else:
                    session['sidebar_collapsed'] = {}

                flash(f'Bienvenido al sistema {usuario["nombre"]}', 'success')
                
                return redirect(url_for('index'))
            else:
                flash('Usuario o contraseña incorrectos', 'error')

        except Exception as e:
            flash(error_interno('Error al iniciar sesión', e), 'error')

    return render_template('login.html')


# ============================================================================
@app.route('/logout')
def logout():
    session.clear()
    flash('Sesión cerrada exitosamente', 'info')
    return redirect(url_for('login'))


# ============================================================================
# RUTA: CONFIGURACIÓN DE BASE DE DATOS
# ============================================================================
@app.route('/configuracion-db')
@verificar_permiso_decorator
def configuracion_db():
    db_config = get_db_config_from_env()
    db_config['LAST_MODIFIED'] = get_env_file_modification_time()
    logger.info("Configuración DB cargada: %s:%s/%s", db_config['DB_HOST'], db_config['DB_PORT'], db_config['DB_NAME'])
    return render_template('configuracion_db.html', db_config=db_config)


# ============================================================================
# FUNCIONES AUXILIARES PARA CONFIGURACIÓN
# ============================================================================
def get_db_config_from_env():
    """Obtiene la configuración de la BD WMS desde el archivo de conexiones."""
    config = get_wms_runtime_config()
    return {
        'DB_HOST': config['host'],
        'DB_PORT': str(config['port']),
        'DB_NAME': config['database'],
        'DB_USER': config['user'],
        'DB_PASSWORD': config['password'],
        'DB_CHARSET': config['charset'],
    }


def get_env_file_modification_time():
    """Obtiene la fecha de última modificación del archivo de conexiones."""
    ruta = ruta_conexiones()
    if ruta.exists():
        timestamp = ruta.stat().st_mtime
        return datetime.datetime.fromtimestamp(timestamp).strftime('%d/%m/%Y %H:%M:%S')
    return None


# ============================================================================
# RUTA: PROBAR CONEXIÓN A BASE DE DATOS
# ============================================================================
@app.route('/test_db_connection', methods=['POST'])
@verificar_permiso_decorator
def probar_conexion_db():
    """Prueba la conexión a la base de datos con la configuración proporcionada"""
    try:
        data = request.get_json()

        # Valores actuales del archivo de conexiones: completan lo que no venga en el formulario
        actual = get_wms_runtime_config()

        logger.info("Verificando conexión a BD...")
        logger.debug("Host: %s", data.get('host', actual['host']))
        logger.debug("Usuario: %s", data.get('username', actual['user']))
        logger.debug("Base de datos: %s", data.get('database', actual['database']))

        # Determinar qué contraseña usar
        password_input = data.get('password', '')
        if password_input and password_input != '********':
            # Usar la contraseña ingresada en el formulario (si no es el placeholder)
            password = password_input
            logger.debug("Usando contraseña del formulario")
        else:
            # Usar la contraseña del archivo de conexiones
            password = actual['password']
            logger.debug("Usando contraseña del archivo de conexiones")

        # Configuración de prueba
        test_config = {
            'host': data.get('host', actual['host']),
            'port': int(data.get('port', actual['port'])),
            'user': data.get('username', actual['user']),
            'password': password,
            'database': data.get('database', actual['database']),
            'charset': data.get('charset', actual['charset']),
        }

        # Intentar conexión con el engine efectivo (la app decide el engine;
        # los datos del formulario solo aportan host/puerto/usuario/password).
        engine = get_db_engine()
        probar_conexion(engine, **test_config)

        return jsonify({
            'success': True,
            'message': f'✅ Conexión exitosa a {test_config["database"]} en {test_config["host"]}:{test_config["port"]}'
        })

    except Exception as e:
        error_msg = str(e)
        logger.error("Error de conexión a BD: %s", error_msg)

        if "Access denied" in error_msg:
            error_msg = "Acceso denegado: Usuario o contraseña incorrectos"
        elif "Unknown database" in error_msg:
            error_msg = f"Base de datos '{test_config.get('database', '')}' no existe"
        elif "Can't connect" in error_msg:
            error_msg = f"No se puede conectar al servidor {test_config.get('host', '')}:{test_config.get('port', '')}"
        elif "Connection refused" in error_msg:
            error_msg = f"Conexión rechazada. Verifica que MySQL esté corriendo en {test_config.get('host', '')}:{test_config.get('port', '')}"

        return jsonify({
            'success': False,
            'message': f'❌ {error_msg}'
        })


# ============================================================================
# RUTAS DE GESTIÓN (TODAS PROTEGIDAS CON EL DECORADOR)
# ============================================================================

@app.route('/api/xlsx_sheetnames', methods=['POST'])
def api_xlsx_sheetnames():
    """Lista las pestañas de un archivo XLSX para que el importador permita elegir."""
    from modules.batch_utils import xlsx_sheetnames
    file = request.files.get('archivo')
    if not file or file.filename == '':
        return jsonify({'error': 'No se proporcionó archivo'}), 400
    if not file.filename.lower().endswith('.xlsx'):
        return jsonify({'error': 'El archivo no es XLSX'}), 400
    try:
        return jsonify({'hojas': xlsx_sheetnames(file)})
    except Exception as e:
        return jsonify({'error': error_archivo(e)}), 400


@app.route('/sidebar-preferences', methods=['POST'])
def guardar_sidebar_preferences():
    """Guarda secciones, ancho del menú y favoritos del usuario."""
    if 'user_id' not in session:
        return jsonify({'error': 'No autenticado'}), 401

    try:
        datos = request.get_json(silent=True) or {}
        preferencias = normalizar_preferencias(session.get('sidebar_collapsed', {}))

        seccion = datos.get('section')
        if seccion in SECCIONES_CLAVES and seccion != 'favoritos':
            preferencias[seccion] = bool(datos.get('value'))

        if datos.get('modo') in MODOS:
            preferencias['_modo'] = datos['modo']

        ruta = datos.get('favorito')
        if ruta in RUTAS_VALIDAS and (
            not _ruta_en_catalogo(ruta) or tiene_permiso_ruta(ruta)
        ):
            favoritos = preferencias['_favoritos']
            if datos.get('value') and ruta not in favoritos:
                favoritos.append(ruta)
            elif not datos.get('value') and ruta in favoritos:
                favoritos.remove(ruta)
            preferencias['_favoritos'] = favoritos[:MAX_FAVORITOS]

        preferencias = normalizar_preferencias(preferencias)

        conn = _get_admin_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE usuarios SET sidebar_preferences = %s WHERE id = %s",
                    (json.dumps(preferencias), session['user_id'])
                )
            conn.commit()
            session['sidebar_collapsed'] = preferencias
        finally:
            conn.close()

        return jsonify({
            'success': True,
            'preferencias': preferencias,
            'collapsed': preferencias,  # compatibilidad con clientes anteriores
        })
    except Exception as e:
        return jsonify({'error': error_interno('No se pudieron guardar las preferencias', e)}), 500


# ============================================================================
# RUTAS ADICIONALES
# ============================================================================
@app.route('/estado')
@verificar_permiso_decorator
def estado():
    _mysql_ok, mysql_msg = verificar_mysql()
    fecha_hora = datetime.datetime.fromtimestamp(session.get('login_timestamp', time.time()))
    fecha_formateada = fecha_hora.strftime('%d/%m/%Y %H:%M:%S')
    info = {
        'mysql': mysql_msg,
        'sesion_activa': 'user_id' in session,
        'usuario': session.get('username', 'NA'),
        'rol': session.get('rol', 'NA'),
        'inicio': fecha_formateada
    }

    return render_template('estado.html', info=info)


# ============================================================================
# MANUAL DE USUARIO (guía operativa en manual/, servida por la app)
# ============================================================================
MANUAL_DIR = Path(__file__).resolve().parent / 'manual'
MANUAL_EXTENSIONES = frozenset({'.html', '.css', '.js', '.jpg', '.png', '.gif', '.svg', '.ico', '.webp'})


@app.route('/manual')
@verificar_permiso_decorator
def manual():
    """Punto de entrada del manual online, enlazado desde el menú lateral."""
    return redirect(url_for('manual_archivo', archivo='index.html'))


@app.route('/manual/<path:archivo>')
@verificar_permiso_decorator
def manual_archivo(archivo):
    """Sirve sólo los archivos que forman parte del manual (nunca scripts ni .docx)."""
    if Path(archivo).suffix.lower() not in MANUAL_EXTENSIONES:
        abort(404)
    return send_from_directory(MANUAL_DIR, archivo)


# ============================================================================
# MIDDLEWARE PARA VERIFICAR AUTENTICACIÓN Y PERMISOS
# ============================================================================
def _version_sesion(fila):
    """Versión de sesión de usuario y empresa: el panel la sube para cerrar las sesiones abiertas."""
    return (int(fila.get('sesion_version') or 0), int(fila.get('tenant_sesion_version') or 0))


def _sesion_no_vigente():
    """Relee usuario y empresa de la sesión. Devuelve el motivo si ya no puede seguir, o None.

    Actualiza el rol de la sesión si cambió en el panel.
    """
    conn = _get_admin_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.activo, u.rol, u.tenant_id, t.activo AS tenant_activo,
                   u.sesion_version, t.sesion_version AS tenant_sesion_version
            FROM usuarios u JOIN tenants t ON t.id = u.tenant_id
            WHERE u.id = %s
        """, (session['user_id'],))
        usuario = cursor.fetchone()
        # Módulos opcionales deshabilitados para la empresa: los usan el control de abajo y el menú
        g.modulos_off = modulos_deshabilitados(cursor, session.get('tenant_id'))
        cursor.close()
    finally:
        conn.close()
    if not usuario or usuario['tenant_id'] != session.get('tenant_id'):
        return 'Su usuario ya no existe. Inicie sesión nuevamente.'
    if not usuario['activo']:
        return 'El usuario está desactivado. Contacte al administrador.'
    if not usuario['tenant_activo']:
        return 'La empresa está desactivada. Contacte al administrador.'
    # El panel cierra las sesiones de un usuario o de toda la empresa subiendo su versión.
    # Una sesión anterior a este control no trae la marca y vale como versión 0.
    if _version_sesion(usuario) != tuple(session.get('sesion_version') or (0, 0)):
        return 'Un administrador cerró su sesión. Inicie sesión nuevamente.'
    if usuario['rol'] != session.get('rol'):
        session['rol'] = usuario['rol']
    return None


@app.before_request
def verificar_autenticacion_y_permisos():
    """Verificar autenticación y permisos para rutas protegidas"""

    # Lista de rutas públicas (no requieren autenticación)
    rutas_publicas = ['login', 'static']

    # La API REST /api/v1 se autentica por token Bearer (no usa sesión).
    if request.path.startswith('/api/v1/'):
        return

    # Si la ruta es pública, permitir acceso
    if request.endpoint in rutas_publicas:
        return

    # Verificar si el usuario está autenticado
    if 'user_id' not in session:
        flash('Debe iniciar sesión para acceder a esta página', 'error')
        return redirect(url_for('login'))

    # Verificar expiración de sesión
    if 'login_timestamp' in session:
        tiempo_transcurrido = time.time() - session['login_timestamp']
        if tiempo_transcurrido > SESSION_MAX_AGE_SECONDS:  # 8 horas
            session.clear()
            flash('La sesión ha expirado. Por favor, inicie sesión nuevamente.', 'info')
            return redirect(url_for('login'))

    # El usuario y su empresa tienen que seguir activos: una baja desde el panel
    # corta la sesión abierta en el próximo request, y un cambio de rol aplica ya.
    motivo = _sesion_no_vigente()
    if motivo:
        session.clear()
        flash(motivo, 'error')
        return redirect(url_for('login'))

    # Módulo opcional deshabilitado para la empresa (panel admin, ficha de la empresa)
    modulo = modulo_de_ruta(request.path)
    if modulo in g.modulos_off:
        flash(mensaje_deshabilitado(modulo), 'error')
        return redirect(url_for('index'))

    # Verificar permisos por rol (aplica a todos los tenants, de forma global).
    # Se recalculan las rutas permitidas en cada request para que los cambios
    # hechos en el panel admin (roles_rutas) apliquen sin esperar re-login.
    rol = session.get('rol')
    if rol:
        session['rutas_permitidas'] = obtener_rutas_por_rol(rol)
        if rol != 'SUPERADMIN' and not verificar_permiso_ruta(request.endpoint, rol):
            flash('No tiene permisos para acceder a esta página', 'error')
            return redirect(url_for('index'))


# ============================================================================
# INICIO DE LA APLICACIÓN
# ============================================================================
if __name__ == '__main__':
    mysql_ok, mysql_msg = verificar_mysql()
    logger.info("Estado BD (%s): %s", get_db_engine(), mysql_msg)
    logger.info("=" * 50)
    logger.info("TAURUS WMS")
    logger.info("=" * 50)
    logger.info("URL http://localhost:5000")
    app.run(**opciones_servidor_desarrollo(APP_ENV, 5000))