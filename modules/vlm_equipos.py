"""VLM / Carruseles: configuración de cada equipo y su consola (menú Almacén).

Un equipo es el conjunto de sus compartimentos (ubicaciones cuyo pasillo es el código del equipo, ver
modules/vlm.py); un mismo depósito puede no tener ninguno o tener varios. Acá se carga lo que no sale
de las ubicaciones: nombre, tipo, marca y modelo, bocas y estaciones, el indicador de posición (LED o
láser) y la conexión con su PLC: `modbus_tcp` (perfil DH Systems / Fatek, modules/vlm_plc.py) o
`manual` (sin conexión). Los compartimentos se generan desde la misma pantalla (POST /ubicaciones/generar
con volver=vlm).

La consola (/vlm/consola/<id>) muestra el estado que deja el controlador (vlm_controlador.py) en
vlm_estado y encola órdenes en vlm_comandos (traer y guardar bandejas, encender LED); el navegador nunca
habla con el PLC. También asigna el LED de cada compartimento (ubicaciones.indicador).

Un equipo inactivo no se ofrece al cerrar una recepción (`vlm.equipos`) ni recibe guardados nuevos
(`vlm.exigir_equipo_activo`); sus compartimentos y su stock no se tocan. Eliminar un equipo
(`vlm.eliminar_equipo`) lo borra con sus compartimentos, si ninguno tiene stock ni operaciones abiertas.
"""

import json
import re
from datetime import datetime, timedelta

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from modules import vlm
from modules import vlm_plc as plc
from modules.batch_utils import DatoInvalido
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_interno
from modules.modbus import ClienteModbus, ModbusError
from modules.sql_dialect import is_duplicate_key_error

vlm_equipos_bp = Blueprint('vlm_equipos', __name__)

TIPOS = ('VLM', 'Carrusel')
PROTOCOLOS = {
    'manual': 'Manual (sin conexión)',
    'modbus_tcp': 'Modbus TCP (DH Systems / PLC Fatek)',
}
INDICADORES = {'led': 'LED', 'laser': 'Puntero láser', 'ninguno': 'Sin indicador'}
LARGOS = {'nombre': 100, 'marca': 60, 'modelo': 60, 'host': 100, 'observaciones': 500}
CONTROLADOR_VIVO = 15         # segundos: si el estado es más viejo, el controlador no está corriendo
MAX_PENDIENTES = 10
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


def _estaciones(datos, boca, usadas):
    """'1', '1,2' ... '1,2,3,4': las estaciones (1 a 4) de la boca, sin repetir entre bocas.

    El equipo tiene hasta 4 estaciones, todas en una boca o repartidas entre las dos. El formulario
    las manda como casillas (`estaciones_b<boca>`, una por estación) más `estaciones_b<boca>_enviado`,
    para distinguir "ninguna marcada" de "sin el dato".
    """
    lista = []
    presente = f'estaciones_b{boca}' in datos or f'estaciones_b{boca}_enviado' in datos
    for valor in datos.getlist(f'estaciones_b{boca}'):
        valor = str(valor or '').strip()
        if not valor:
            continue
        n = _entero({'n': valor}, 'n', f'Estación de la boca {boca}', 1, 4)
        if n in usadas or n in lista:
            raise DatoInvalido(f'Estación {n}: está repetida (cada estación es de una sola boca).')
        lista.append(n)
    lista.sort()                               # la primera es la de los LED de la boca
    if not lista and not presente and boca not in usadas:
        lista = [boca]                         # sin el dato: la estación con el número de la boca
    if not lista:
        raise DatoInvalido(f'Boca {boca}: indicá al menos una estación.')
    usadas.update(lista)
    return ','.join(str(n) for n in lista)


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
        raise DatoInvalido('Conexión: elegí manual o Modbus TCP.')
    indicador = str(datos.get('indicador') or 'led').strip()
    if indicador not in INDICADORES:
        raise DatoInvalido('Indicador: LED, puntero láser o sin indicador.')
    bocas = _entero(datos, 'bocas', 'Bocas', 1, 2, por_defecto=1)
    usadas = set()
    resultado = {
        'codigo': codigo,
        'nombre': _texto(datos, 'nombre', 'Nombre', obligatorio=True),
        'tipo': tipo,
        'marca': _texto(datos, 'marca', 'Marca'),
        'modelo': _texto(datos, 'modelo', 'Modelo'),
        'bocas': bocas,
        'estaciones_boca1': _estaciones(datos, 1, usadas),
        'estaciones_boca2': _estaciones(datos, 2, usadas) if bocas == 2 else None,
        'indicador': indicador,
        'indicador_max': _entero(datos, 'indicador_max', 'Cantidad de LED / pulsos del láser', 1, 9999,
                                 por_defecto=32) if indicador != 'ninguno' else 32,
        'protocolo': protocolo,
        'host': None, 'puerto': None, 'unit_id': None, 'timeout_ms': None, 'intervalo_ms': None,
        'observaciones': _texto(datos, 'observaciones', 'Observaciones'),
    }
    if protocolo == 'modbus_tcp':
        host = _texto(datos, 'host', 'IP o nombre del PLC', obligatorio=True)
        if not _HOST.match(host):
            raise DatoInvalido('IP o nombre del PLC: solo letras, números, puntos y guiones (por ejemplo 192.168.1.50).')
        resultado.update(
            host=host,
            puerto=_entero(datos, 'puerto', 'Puerto', 1, 65535, por_defecto=502),
            unit_id=_entero(datos, 'unit_id', 'Unit ID (esclavo)', 0, 247, por_defecto=1),
            timeout_ms=_entero(datos, 'timeout_ms', 'Tiempo de espera (ms)', 100, 60000, por_defecto=3000),
            intervalo_ms=_entero(datos, 'intervalo_ms', 'Lectura cada (ms)', 200, 10000, por_defecto=500),
        )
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


def _fila_estado(cursor, id_equipo):
    cursor.execute("SELECT * FROM vlm_estado WHERE id_equipo = %s", (id_equipo,))
    return cursor.fetchone()


def resumen_conexion(equipo, fila):
    """{'vivo', 'conectado', 'texto'} para mostrar en la tarjeta y la consola."""
    if equipo.get('protocolo') != 'modbus_tcp':
        return {'vivo': False, 'conectado': False, 'texto': 'Manual (sin conexión)'}
    vivo = bool(fila and fila.get('fecha_lectura')
                and datetime.now() - fila['fecha_lectura'] < timedelta(seconds=CONTROLADOR_VIVO))
    if not vivo:
        return {'vivo': False, 'conectado': False, 'texto': 'El controlador no está corriendo'}
    if not fila.get('conectado'):
        return {'vivo': True, 'conectado': False, 'texto': 'Sin conexión con el PLC'}
    return {'vivo': True, 'conectado': True, 'texto': 'Conectado'}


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
            cursor.execute("SELECT * FROM vlm_estado WHERE (%s IS NULL OR tenant_id = %s)", (tenant_id, tenant_id))
            estados = {f['id_equipo']: f for f in cursor.fetchall()}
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
        fila['conexion'] = resumen_conexion(fila, estados.get(fila['id'])) if fila['configurado'] else None
        fila.pop('fecha_alta', None)
        equipos.append(fila)
    return render_template('vlm_equipos.html', equipos=equipos, tipos_equipo=TIPOS, protocolos=PROTOCOLOS,
                           indicadores=INDICADORES, largos=LARGOS, tipos_almacenamiento=tipos_almacenamiento,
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
@vlm_equipos_bp.route('/vlm/eliminar/codigo/<codigo>', methods=['POST'])
def eliminar(id_equipo=None, codigo=None):
    """Elimina el equipo con todos sus compartimentos (vlm.eliminar_equipo); por código, uno sin configurar."""
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            if id_equipo is not None:
                equipo = _equipo(cursor, id_equipo, tenant_id)
                if not equipo:
                    flash('Equipo no encontrado.', 'warning')
                    return redirect(url_for('vlm_equipos.listar'))
                codigo = equipo['codigo']
            else:
                codigo = str(codigo or '').strip().upper()
                cursor.execute("SELECT id FROM vlm_equipos WHERE codigo = %s AND (%s IS NULL OR tenant_id = %s)",
                               (codigo, tenant_id, tenant_id))
                fila = cursor.fetchone()
                id_equipo = fila['id'] if fila else None
            borrados, inactivados = vlm.eliminar_equipo(cursor, tenant_id, codigo, id_equipo)
            if not id_equipo and not borrados and not inactivados:
                flash('Equipo no encontrado.', 'warning')
                return redirect(url_for('vlm_equipos.listar'))
        conn.commit()
        detalle = []
        if borrados:
            detalle.append(f'se borraron {borrados} compartimento(s)')
        if inactivados:
            detalle.append(f'{inactivados} compartimento(s) con historial quedaron inactivos')
        flash(f'Equipo {codigo} eliminado' + (': ' + ' y '.join(detalle) if detalle else '') + '.', 'success')
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo eliminar el equipo', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_equipos.listar'))


def probar_conexion(equipo, fila_estado=None):
    """(ok, mensaje). Si el controlador está conectado, informa lo que leyó (el PLC no admite un segundo
    cliente); si no, lee los registros una vez."""
    if equipo['protocolo'] != 'modbus_tcp':
        return False, 'El equipo está configurado como manual: no tiene conexión para probar.'
    destino = f'{equipo["host"]}:{equipo["puerto"] or 502}'
    conexion = resumen_conexion(equipo, fila_estado)
    if conexion['vivo']:
        if not conexion['conectado']:
            return False, f'El controlador no logra conectarse con {destino}: {fila_estado.get("error") or "sin detalle"}'
        estado = plc.leer_estado(json.loads(fila_estado['registros'] or '[]'), equipo)
        return True, f'El controlador está conectado con {destino}: equipo {estado["almacen_texto"].lower()}.'
    try:
        with ClienteModbus(equipo['host'], equipo['puerto'] or 502, equipo['unit_id'] or 1,
                           (equipo['timeout_ms'] or 3000) / 1000) as cliente:
            estado = plc.leer_estado(cliente.leer(0, plc.CANTIDAD_REGISTROS), equipo)
    except ModbusError as e:
        return False, f'{e} Revisá la IP, el puerto y que el servidor llegue a la red del equipo.'
    modos = ', '.join(f'boca {b}: modo {"PC" if d["modo_pc"] else "PLC"}' for b, d in estado['bocas'].items())
    return True, (f'{destino} respondió: equipo {estado["almacen_texto"].lower()} ({modos}). '
                  'El controlador (servicio TaurusVLM) no está corriendo.')


@vlm_equipos_bp.route('/vlm/probar/<int:id_equipo>', methods=['POST'])
def probar(id_equipo):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
            fila = _fila_estado(cursor, id_equipo) if equipo else None
    finally:
        conn.close()
    if not equipo:
        return jsonify({'ok': False, 'msg': 'Equipo no encontrado.'}), 404
    ok, msg = probar_conexion(equipo, fila)
    return jsonify({'ok': ok, 'msg': msg})


# ── Consola ────────────────────────────────────────────────────────────────

def _compartimentos(cursor, equipo):
    """[{id, codigo, bandeja (número), compartimento, indicador}] del equipo, por bandeja y compartimento."""
    cursor.execute(f"""
        SELECT u.id, u.codigo, u.estante, u.posicion, u.indicador
        FROM ubicaciones u {vlm._JOIN_COMPARTIMENTO}
        WHERE {vlm._ES_COMPARTIMENTO} AND u.pasillo = %s AND (%s IS NULL OR u.tenant_id = %s)
        ORDER BY u.estante, u.posicion, u.codigo
    """, (equipo['codigo'], equipo['tenant_id'], equipo['tenant_id']))
    filas = []
    for f in cursor.fetchall():
        filas.append({**f, 'bandeja': vlm.numero_bandeja(f['estante'])})
    return [f for f in filas if f['bandeja']]


def estado_consola(cursor, equipo):
    """Lo que muestra la consola: conexión, estado del PLC, bandejas en las estaciones y últimas órdenes."""
    fila = _fila_estado(cursor, equipo['id']) or {}
    conexion = resumen_conexion(equipo, fila)
    estado = None
    if conexion['conectado'] and fila.get('registros'):
        estado = plc.leer_estado(json.loads(fila['registros']), equipo)
        for b, datos in estado['bocas'].items():
            datos['puede_traer'] = plc.motivo_no_traer(estado, b)
            datos['puede_guardar'] = plc.motivo_no_guardar(estado, b)
    try:
        bandejas = {int(k): v for k, v in json.loads(fila.get('bandejas') or '{}').items()}
    except (TypeError, ValueError):
        bandejas = {}
    cursor.execute("""SELECT id, tipo, boca, valor, estado, error, usuario, fecha_creacion, fecha_fin
                      FROM vlm_comandos WHERE id_equipo = %s ORDER BY id DESC LIMIT 12""", (equipo['id'],))
    comandos = [{**c, 'fecha_creacion': c['fecha_creacion'].strftime('%d/%m %H:%M:%S') if c['fecha_creacion'] else '',
                 'fecha_fin': c['fecha_fin'].strftime('%H:%M:%S') if c['fecha_fin'] else ''}
                for c in cursor.fetchall()]

    def _hora(valor):
        return valor.strftime('%d/%m %H:%M:%S') if valor else None
    return {
        'conexion': conexion, 'error': fila.get('error'), 'lectura': _hora(fila.get('fecha_lectura')),
        'estado': estado, 'bandejas': {str(k): v for k, v in bandejas.items()},
        'validaciones': {'1': _hora(fila.get('validacion_b1')), '2': _hora(fila.get('validacion_b2'))},
        'comandos': comandos,
    }


def _equipo_conectable(cursor, id_equipo, tenant_id):
    equipo = _equipo(cursor, id_equipo, tenant_id)
    if not equipo:
        raise DatoInvalido('Equipo no encontrado.')
    if not equipo['activo']:
        raise DatoInvalido(f'El equipo {equipo["codigo"]} está inactivo.')
    if equipo['protocolo'] != 'modbus_tcp':
        raise DatoInvalido(f'El equipo {equipo["codigo"]} está configurado como manual: no recibe órdenes.')
    return equipo


@vlm_equipos_bp.route('/vlm/consola/<int:id_equipo>')
def consola(id_equipo):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
            if not equipo:
                flash('Equipo no encontrado.', 'warning')
                return redirect(url_for('vlm_equipos.listar'))
            compartimentos = _compartimentos(cursor, equipo)
            inicial = estado_consola(cursor, equipo)
    finally:
        conn.close()
    bandejas = {}
    for c in compartimentos:
        bandejas.setdefault(c['bandeja'], []).append(c)
    equipo.pop('fecha_alta', None)
    return render_template('vlm_consola.html', equipo=equipo, bandejas=bandejas, inicial=inicial,
                           estaciones=plc.estaciones_de(equipo), indicadores=INDICADORES)


@vlm_equipos_bp.route('/vlm/consola/<int:id_equipo>/estado')
def consola_estado(id_equipo):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
            if not equipo:
                return jsonify({'ok': False, 'msg': 'Equipo no encontrado.'}), 404
            return jsonify({'ok': True, **estado_consola(cursor, equipo)})
    finally:
        conn.close()


def encolar(cursor, equipo, tipo, boca, valor, usuario):
    """Valida y encola una orden para el controlador. Devuelve el id."""
    if tipo not in ('traer', 'guardar', 'led_origen', 'led_destino'):
        raise DatoInvalido('Orden inválida.')
    boca = _entero({'b': boca}, 'b', 'Boca', 1, int(equipo['bocas'] or 1), por_defecto=1)
    if tipo == 'traer':
        valor = _entero({'v': valor}, 'v', 'Bandeja', 1, vlm.MAX_BANDEJAS)
        if valor not in {c['bandeja'] for c in _compartimentos(cursor, equipo)}:
            raise DatoInvalido(f'El equipo {equipo["codigo"]} no tiene la bandeja {valor}.')
    elif tipo == 'guardar':
        valor = None
    else:
        if equipo['indicador'] == 'ninguno':
            raise DatoInvalido('El equipo está configurado sin indicador de posición.')
        valor = _entero({'v': valor}, 'v', 'LED', 0, int(equipo['indicador_max'] or 32), por_defecto=0)
    cursor.execute("SELECT COUNT(*) AS n FROM vlm_comandos WHERE id_equipo = %s AND estado IN ('pendiente', 'enviado')",
                   (equipo['id'],))
    if int(cursor.fetchone()['n'] or 0) >= MAX_PENDIENTES:
        raise DatoInvalido(f'Hay {MAX_PENDIENTES} órdenes esperando: revisá que el controlador esté corriendo.')
    cursor.execute("""INSERT INTO vlm_comandos (id_equipo, tipo, boca, valor, estado, usuario, fecha_creacion, tenant_id)
                      VALUES (%s, %s, %s, %s, 'pendiente', %s, %s, %s)""",
                   (equipo['id'], tipo, boca, valor, usuario, datetime.now(), equipo['tenant_id']))
    return cursor.lastrowid


@vlm_equipos_bp.route('/vlm/comando/<int:id_equipo>', methods=['POST'])
def comando(id_equipo):
    tenant_id = get_tenant_filter()
    datos = request.get_json(silent=True) or {}
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo_conectable(cursor, id_equipo, tenant_id)
            id_comando = encolar(cursor, equipo, str(datos.get('tipo') or ''), datos.get('boca'), datos.get('valor'),
                                 session.get('nombre', 'sistema'))
        conn.commit()
        return jsonify({'ok': True, 'id': id_comando})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': str(e)}), 400
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': error_interno('No se pudo encolar la orden', e)}), 500
    finally:
        conn.close()


@vlm_equipos_bp.route('/vlm/indicador/<int:id_equipo>', methods=['POST'])
def indicador(id_equipo):
    """Fija (o borra, con valor vacío) el LED / pulsos del láser de un compartimento del equipo."""
    tenant_id = get_tenant_filter()
    datos = request.get_json(silent=True) or {}
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            equipo = _equipo(cursor, id_equipo, tenant_id)
            if not equipo:
                raise DatoInvalido('Equipo no encontrado.')
            ids = {c['id'] for c in _compartimentos(cursor, equipo)}
            try:
                id_ubicacion = int(datos.get('id_ubicacion') or 0)
            except (TypeError, ValueError):
                id_ubicacion = 0
            if id_ubicacion not in ids:
                raise DatoInvalido('El compartimento no es de este equipo.')
            texto = str(datos.get('valor') if datos.get('valor') is not None else '').strip()
            valor = _entero({'v': texto}, 'v', 'LED', 1, int(equipo['indicador_max'] or 32)) if texto else None
            cursor.execute("UPDATE ubicaciones SET indicador = %s WHERE id = %s", (valor, id_ubicacion))
        conn.commit()
        return jsonify({'ok': True, 'valor': valor})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': str(e)}), 400
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': error_interno('No se pudo guardar el LED', e)}), 500
    finally:
        conn.close()
