"""VLM / Carruseles: configuración de cada equipo (pantalla del menú Almacén).

Un equipo es el conjunto de sus compartimentos (ubicaciones cuyo pasillo es el código del equipo, ver
modules/vlm.py). Acá se carga lo que no sale de las ubicaciones: nombre, tipo, marca y modelo, cuántas
aberturas (ventanas) tiene, la conexión con su PLC (Modbus TCP o RTU, o manual = sin conexión) y el
mapa de registros que usará la comunicación con el equipo. Los compartimentos se generan desde la misma
pantalla (POST /ubicaciones/generar con volver=vlm).

Un equipo inactivo no se ofrece al cerrar una recepción (`vlm.equipos`) ni recibe guardados nuevos
(`vlm.exigir_equipo_activo`); sus compartimentos y su stock no se tocan.
"""

import json
import re
import socket
import time

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from modules import vlm
from modules.batch_utils import DatoInvalido
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_interno
from modules.sql_dialect import is_duplicate_key_error

vlm_equipos_bp = Blueprint('vlm_equipos', __name__)

TIPOS = ('VLM', 'Carrusel')
PROTOCOLOS = {
    'manual': 'Manual (sin conexión)',
    'modbus_tcp': 'Modbus TCP',
    'modbus_rtu': 'Modbus RTU (serie)',
}
TIPOS_REGISTRO = {
    'holding': 'Holding register',
    'input': 'Input register',
    'coil': 'Coil',
    'discreta': 'Entrada discreta',
}
# (clave, rótulo, tipo habitual, ayuda): lo que el WMS va a necesitar del PLC
REGISTROS = (
    ('bandeja_solicitada', 'Bandeja a llamar', 'holding', 'Donde el WMS escribe el número de bandeja'),
    ('orden', 'Orden', 'holding', 'Disparo de la orden (llamar / devolver)'),
    ('abertura', 'Abertura', 'holding', 'Ventana a la que se llama la bandeja (si tiene más de una)'),
    ('estado', 'Estado del equipo', 'input', 'Listo, en movimiento, bandeja en ventana, error'),
    ('bandeja_en_ventana', 'Bandeja en la ventana', 'input', 'Número de la bandeja que está en la abertura'),
    ('error', 'Código de error', 'input', 'Alarma o error del equipo'),
    ('puntero', 'Puntero de luz', 'holding', 'Compartimento a señalar (si tiene indicador)'),
)
BAUDIOS = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)
PARIDADES = {'N': 'Ninguna', 'E': 'Par', 'O': 'Impar'}
LARGOS = {'nombre': 100, 'marca': 60, 'modelo': 60, 'host': 100, 'puerto_serie': 30, 'observaciones': 500}
_HOST = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.\-]*$')
_SI = ('1', 'on', 'true', 'si', 'sí', 'yes')


def _texto(datos, campo, rotulo, obligatorio=False):
    valor = str(datos.get(campo) or '').strip()
    if obligatorio and not valor:
        raise DatoInvalido(f'{rotulo}: es obligatorio.')
    if len(valor) > LARGOS.get(campo, 1000):
        raise DatoInvalido(f'{rotulo}: admite hasta {LARGOS[campo]} caracteres.')
    return valor or None


def _entero(datos, campo, rotulo, minimo, maximo, por_defecto=None):
    texto = str(datos.get(campo) if datos.get(campo) is not None else '').strip()
    if not texto:
        if por_defecto is None:
            raise DatoInvalido(f'{rotulo}: es obligatorio.')
        return por_defecto
    try:
        n = int(texto)
    except ValueError:
        raise DatoInvalido(f'{rotulo}: tiene que ser un número entero.') from None
    if not minimo <= n <= maximo:
        raise DatoInvalido(f'{rotulo}: entre {minimo} y {maximo}.')
    return n


def mapa_de(equipo):
    """El mapa de registros guardado: {clave: {tipo, direccion}} (vacío si no hay o no se puede leer)."""
    try:
        mapa = json.loads((equipo or {}).get('mapa_registros') or '{}')
    except (TypeError, ValueError):
        return {}
    return mapa if isinstance(mapa, dict) else {}


def validar(datos):
    """Los datos del formulario, verificados y listos para guardar."""
    codigo = str(datos.get('codigo') or '').strip().upper()
    if not vlm._EQUIPO.match(codigo):
        raise DatoInvalido('Código: hasta 12 letras, números o guion bajo, sin espacios (por ejemplo VLM1).')
    tipo = str(datos.get('tipo') or 'VLM').strip()
    if tipo not in TIPOS:
        raise DatoInvalido('Tipo: VLM o Carrusel.')
    protocolo = str(datos.get('protocolo') or 'manual').strip()
    if protocolo not in PROTOCOLOS:
        raise DatoInvalido('Conexión: elegí manual, Modbus TCP o Modbus RTU.')
    resultado = {
        'codigo': codigo,
        'nombre': _texto(datos, 'nombre', 'Nombre', obligatorio=True),
        'tipo': tipo,
        'marca': _texto(datos, 'marca', 'Marca'),
        'modelo': _texto(datos, 'modelo', 'Modelo'),
        'aberturas': _entero(datos, 'aberturas', 'Aberturas', 1, 9, por_defecto=1),
        'protocolo': protocolo,
        'host': None, 'puerto': None, 'unit_id': None, 'puerto_serie': None,
        'baudios': None, 'paridad': None, 'timeout_ms': None, 'mapa_registros': None,
        'observaciones': _texto(datos, 'observaciones', 'Observaciones'),
    }
    if protocolo == 'manual':
        return resultado

    resultado['unit_id'] = _entero(datos, 'unit_id', 'Unit ID (esclavo)', 0, 247, por_defecto=1)
    resultado['timeout_ms'] = _entero(datos, 'timeout_ms', 'Tiempo de espera (ms)', 100, 60000, por_defecto=3000)
    if protocolo == 'modbus_tcp':
        host = _texto(datos, 'host', 'IP o nombre del PLC', obligatorio=True)
        if not _HOST.match(host):
            raise DatoInvalido('IP o nombre del PLC: solo letras, números, puntos y guiones (por ejemplo 192.168.1.50).')
        resultado['host'] = host
        resultado['puerto'] = _entero(datos, 'puerto', 'Puerto', 1, 65535, por_defecto=502)
    else:
        resultado['puerto_serie'] = _texto(datos, 'puerto_serie', 'Puerto serie', obligatorio=True)
        baudios = _entero(datos, 'baudios', 'Velocidad (baudios)', 1, 10_000_000, por_defecto=9600)
        if baudios not in BAUDIOS:
            raise DatoInvalido('Velocidad (baudios): ' + ', '.join(str(b) for b in BAUDIOS) + '.')
        resultado['baudios'] = baudios
        paridad = str(datos.get('paridad') or 'N').strip().upper()
        if paridad not in PARIDADES:
            raise DatoInvalido('Paridad: ninguna, par o impar.')
        resultado['paridad'] = paridad

    mapa = {}
    for clave, rotulo, tipo_habitual, _ in REGISTROS:
        direccion = str(datos.get(f'reg_{clave}') or '').strip()
        if not direccion:
            continue
        n = _entero({'d': direccion}, 'd', f'Registro "{rotulo}"', 0, 65535)
        tipo_reg = str(datos.get(f'reg_{clave}_tipo') or tipo_habitual).strip()
        if tipo_reg not in TIPOS_REGISTRO:
            raise DatoInvalido(f'Registro "{rotulo}": tipo inválido.')
        mapa[clave] = {'tipo': tipo_reg, 'direccion': n}
    resultado['mapa_registros'] = json.dumps(mapa) if mapa else None
    return resultado


def _equipo(cursor, id_equipo, tenant_id):
    cursor.execute("SELECT * FROM vlm_equipos WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                   (id_equipo, tenant_id, tenant_id))
    return cursor.fetchone()


def _pendientes(cursor, codigo, tenant_id):
    cursor.execute("""SELECT COUNT(*) AS n FROM vlm_guardados
                      WHERE equipo = %s AND estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)""",
                   (codigo, tenant_id, tenant_id))
    return int(cursor.fetchone()['n'] or 0)


@vlm_equipos_bp.route('/vlm')
def listar():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            config = vlm.configuraciones(cursor, tenant_id)
            compartimentos = vlm.compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=False)
            cursor.execute("""SELECT equipo, COUNT(*) AS n FROM vlm_guardados
                              WHERE estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s) GROUP BY equipo""",
                           (tenant_id, tenant_id))
            pendientes = {str(f['equipo']).upper(): int(f['n']) for f in cursor.fetchall()}
            cursor.execute("SELECT * FROM tipos_almacenamiento WHERE (%s IS NULL OR tenant_id = %s) ORDER BY codigo",
                           (tenant_id, tenant_id))
            tipos_almacenamiento = cursor.fetchall()
            cursor.execute("SELECT * FROM tipoubicacion WHERE (%s IS NULL OR tenant_id = %s) ORDER BY descripcion",
                           (tenant_id, tenant_id))
            tipos = cursor.fetchall()
            cursor.execute("SELECT * FROM zonas WHERE (%s IS NULL OR tenant_id = %s) ORDER BY codigo",
                           (tenant_id, tenant_id))
            zonas = cursor.fetchall()
    finally:
        conn.close()

    equipos = []
    for codigo in sorted(set(config) | set(compartimentos)):
        fila = dict(config.get(codigo) or {'codigo': codigo, 'id': None})
        fila['configurado'] = codigo in config
        fila['compartimentos_info'] = compartimentos.get(codigo)
        fila['pendientes'] = pendientes.get(codigo, 0)
        fila['mapa'] = mapa_de(fila)
        fila.pop('fecha_alta', None)
        equipos.append(fila)
    return render_template('vlm_equipos.html', equipos=equipos, tipos_equipo=TIPOS, protocolos=PROTOCOLOS,
                           registros=REGISTROS, tipos_registro=TIPOS_REGISTRO, baudios=BAUDIOS,
                           paridades=PARIDADES, largos=LARGOS, tipos_almacenamiento=tipos_almacenamiento,
                           tipos=tipos, zonas=zonas)


@vlm_equipos_bp.route('/vlm/guardar', methods=['POST'])
def guardar():
    tenant_id = get_tenant_filter()
    d = request.form
    conn = get_db_connection()
    try:
        try:
            id_equipo = int((d.get('id') or '0').strip() or 0)
        except ValueError:
            raise DatoInvalido('Equipo inválido.') from None
        datos = validar(d)
        with conn.cursor() as cursor:
            anterior = None
            if id_equipo:
                anterior = _equipo(cursor, id_equipo, tenant_id)
                if not anterior:
                    raise DatoInvalido('El equipo que se intenta modificar no existe.')
                if anterior['codigo'].upper() != datos['codigo']:
                    compartimentos = vlm.compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=False)
                    if anterior['codigo'].upper() in compartimentos:
                        raise DatoInvalido(f'No se puede cambiar el código de {anterior["codigo"]}: ya tiene '
                                           'compartimentos con ese código.')
            activo = (str(d.get('activo') or '').strip().lower() in _SI) if 'activo' in d else (
                bool(anterior['activo']) if anterior else True)
            columnas = list(datos)
            if anterior:
                cursor.execute(f"""UPDATE vlm_equipos SET {', '.join(c + ' = %s' for c in columnas)}, activo = %s
                                   WHERE id = %s""", (*datos.values(), activo, id_equipo))
            else:
                cursor.execute(f"""INSERT INTO vlm_equipos ({', '.join(columnas)}, activo, tenant_id)
                                   VALUES ({', '.join(['%s'] * len(columnas))}, %s, %s)""",
                               (*datos.values(), activo, tenant_id))
            aviso = ''
            if anterior and anterior['activo'] and not activo:
                n = _pendientes(cursor, datos['codigo'], tenant_id)
                aviso = (f'{datos["codigo"]} quedó inactivo: no se ofrece al cerrar recepciones.'
                         + (f' Tiene {n} guardado(s) pendiente(s), que se pueden terminar igual.' if n else ''))
        conn.commit()
        flash(f'Equipo {datos["codigo"]} guardado.', 'success')
        if aviso:
            flash(aviso, 'warning')
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            flash('Ya hay un equipo con ese código.', 'danger')
        else:
            flash(error_interno('No se pudo guardar el equipo', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_equipos.listar'))


@vlm_equipos_bp.route('/vlm/eliminar/<int:id_equipo>', methods=['POST'])
def eliminar(id_equipo):
    """Borra la configuración de un equipo sin compartimentos (si los tiene, se inactiva)."""
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
            if not equipo:
                flash('Equipo no encontrado.', 'warning')
                return redirect(url_for('vlm_equipos.listar'))
            info = vlm.compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=False).get(equipo['codigo'].upper())
            if info:
                flash(f'No se puede eliminar {equipo["codigo"]}: tiene {info["compartimentos"]} compartimento(s). '
                      'Se puede inactivar desde su edición.', 'danger')
                return redirect(url_for('vlm_equipos.listar'))
            cursor.execute("DELETE FROM vlm_equipos WHERE id = %s", (id_equipo,))
        conn.commit()
        flash(f'Equipo {equipo["codigo"]} eliminado.', 'success')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo eliminar el equipo', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_equipos.listar'))


def probar_conexion(equipo):
    """(ok, mensaje): abre una conexión TCP con el PLC (no lee registros todavía)."""
    if equipo['protocolo'] == 'manual':
        return False, 'El equipo está configurado como manual: no tiene conexión para probar.'
    if equipo['protocolo'] != 'modbus_tcp':
        return False, ('Modbus RTU va por puerto serie: se prueba cuando esté la comunicación con el equipo '
                       '(o con un conversor serie-TCP, configurándolo como Modbus TCP).')
    destino = f'{equipo["host"]}:{equipo["puerto"]}'
    inicio = time.monotonic()
    try:
        with socket.create_connection((equipo['host'], int(equipo['puerto'])),
                                      timeout=(equipo['timeout_ms'] or 3000) / 1000):
            pass
    except TimeoutError:
        return False, f'{destino} no respondió en {equipo["timeout_ms"] or 3000} ms.'
    except OSError as e:
        motivo = 'rechazó la conexión' if isinstance(e, ConnectionRefusedError) else 'no se pudo alcanzar'
        return False, f'{destino}: {motivo}. Revisá la IP, el puerto y que el servidor llegue a la red del equipo.'
    ms = round((time.monotonic() - inicio) * 1000)
    return True, f'{destino} respondió en {ms} ms (conexión TCP abierta; la lectura de registros llega con la comunicación con el equipo).'


@vlm_equipos_bp.route('/vlm/probar/<int:id_equipo>', methods=['POST'])
def probar(id_equipo):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
    finally:
        conn.close()
    if not equipo:
        return jsonify({'ok': False, 'msg': 'Equipo no encontrado.'}), 404
    ok, msg = probar_conexion(equipo)
    return jsonify({'ok': ok, 'msg': msg})
