"""VLM fase 2: guardado de una recepción con el PLC (equipos Modbus TCP, modules/vlm_plc.py).

Desde la pantalla del guardado el operario elige la boca y qué hace el botón Validar del equipo con
cada renglón (vaciar en el compartimento o guardar la caja entera) y "usa el equipo" (`iniciar`). Desde
ahí lo maneja el controlador (vlm_controlador.py), que en cada ciclo llama a `coordinar`:
  - pide las bandejas del guardado a la boca, en el orden de los renglones, hasta llenar sus estaciones;
  - cuando una bandeja está en una estación de la boca, toma su primer renglón pendiente como renglón
    en curso y enciende el LED de origen de esa estación con el indicador del compartimento
    (`ubicaciones.indicador`; sin indicador, la pantalla igual muestra el compartimento);
  - con Validar en esa boca confirma el renglón en curso (`vlm.guardar_renglon`, con el modo elegido)
    y pasa al siguiente; si no se puede (por ejemplo, vaciar mezclaría lotes) lo deja en curso y anota
    el motivo en `vlm_guardados.aviso`;
  - una bandeja sin renglones pendientes vuelve a su lugar (orden guardar) y se pide la siguiente.
Los botones de la pantalla siguen sirviendo para confirmar un renglón a mano. `dejar` devuelve el
guardado al modo manual (el controlador apaga el LED). Una boca la usa un guardado por vez.
"""

import json
import logging

from modules import vlm
from modules.batch_utils import DatoInvalido

logger = logging.getLogger(__name__)

MODOS_VALIDAR = {'vaciar': 'Vaciar en el compartimento', 'caja': 'Entra la caja entera'}


def equipo_conectable(cursor, tenant_id, codigo):
    """La configuración del equipo si recibe órdenes (activo y Modbus TCP); si no, None."""
    cursor.execute("""SELECT * FROM vlm_equipos WHERE codigo = %s AND activo = 1 AND protocolo = 'modbus_tcp'
                        AND (%s IS NULL OR tenant_id = %s)""", (codigo, tenant_id, tenant_id))
    return cursor.fetchone()


def _guardado_bloqueado(cursor, id_guardado, tenant_id):
    cursor.execute("""SELECT * FROM vlm_guardados WHERE id_guardado = %s AND (%s IS NULL OR tenant_id = %s)
                      FOR UPDATE""", (id_guardado, tenant_id, tenant_id))
    guardado = cursor.fetchone()
    if not guardado:
        raise DatoInvalido('El guardado no existe.')
    if guardado['estado'] != 'Pendiente':
        raise DatoInvalido(f"El guardado {guardado['numero']} ya está {guardado['estado']}.")
    return guardado


def iniciar(cursor, id_guardado, tenant_id, boca, modo, usuario):
    """El controlador pasa a manejar el guardado por la boca elegida. También cambia la boca o el modo."""
    guardado = _guardado_bloqueado(cursor, id_guardado, tenant_id)
    equipo = equipo_conectable(cursor, tenant_id, guardado['equipo'])
    if not equipo:
        raise DatoInvalido(f"El equipo {guardado['equipo']} no está conectado a su PLC (VLM / Carruseles): "
                           f"guardá con los botones de cada renglón.")
    try:
        boca = int(boca or 1)
    except (TypeError, ValueError):
        boca = 0
    if not 1 <= boca <= int(equipo['bocas'] or 1):
        raise DatoInvalido(f"El equipo {equipo['codigo']} no tiene la boca {boca}.")
    if modo not in vlm.MODOS_GUARDADO:
        raise DatoInvalido('Elegí qué hace Validar: vaciar en el compartimento o guardar la caja entera.')
    cursor.execute("""SELECT numero FROM vlm_guardados
                      WHERE equipo = %s AND boca = %s AND estado = 'Pendiente' AND id_guardado <> %s
                        AND (%s IS NULL OR tenant_id = %s)""",
                   (guardado['equipo'], boca, id_guardado, tenant_id, tenant_id))
    otro = cursor.fetchone()
    if otro:
        raise DatoInvalido(f"La boca {boca} del {guardado['equipo']} la está usando el guardado {otro['numero']}: "
                           f"terminalo o dejá el equipo desde ese guardado.")
    misma_boca = guardado['boca'] == boca
    cursor.execute("""UPDATE vlm_guardados SET boca = %s, modo_validar = %s, usuario_plc = %s, aviso = NULL,
                          id_detalle_en_curso = %s, estacion_en_curso = %s
                      WHERE id_guardado = %s""",
                   (boca, modo, usuario, guardado['id_detalle_en_curso'] if misma_boca else None,
                    guardado['estacion_en_curso'] if misma_boca else None, id_guardado))
    return equipo


def dejar(cursor, id_guardado, tenant_id):
    """Vuelve al modo manual: el controlador deja de pedir bandejas y apaga el LED."""
    _guardado_bloqueado(cursor, id_guardado, tenant_id)
    cursor.execute("""UPDATE vlm_guardados SET boca = NULL, id_detalle_en_curso = NULL, estacion_en_curso = NULL,
                          aviso = NULL WHERE id_guardado = %s""", (id_guardado,))


def _encolar(cursor, equipo, tipo, boca, valor, usuario, ahora):
    cursor.execute("""INSERT INTO vlm_comandos (id_equipo, tipo, boca, valor, estado, usuario, fecha_creacion, tenant_id)
                      VALUES (%s, %s, %s, %s, 'pendiente', %s, %s, %s)""",
                   (equipo['id'], tipo, boca, valor, usuario, ahora, equipo['tenant_id']))


def _validar(cursor, conn, guardado, renglon, ahora):
    """Confirma el renglón en curso. Devuelve None si se guardó; si no, el motivo."""
    cursor.execute("SAVEPOINT vlm_validar")
    try:
        vlm.guardar_renglon(cursor, conn, renglon['id'], guardado['modo_validar'], guardado['tenant_id'],
                            guardado['usuario_plc'] or f"VLM {guardado['equipo']}", ahora)
    except DatoInvalido as e:
        cursor.execute("ROLLBACK TO SAVEPOINT vlm_validar")
        return str(e)
    except Exception:
        cursor.execute("ROLLBACK TO SAVEPOINT vlm_validar")
        logger.exception('VLM %s: no se pudo guardar el renglón %s con Validar', guardado['equipo'], renglon['id'])
        return 'No se pudo guardar el renglón con Validar: confirmalo con los botones de la pantalla.'
    cursor.execute("RELEASE SAVEPOINT vlm_validar")
    return None


def coordinar(cursor, conn, equipo, estado, bandejas, validaciones, ahora):
    """Un paso de los guardados del equipo que usan el PLC (lo llama el controlador en cada ciclo).

    `estado`: lectura del PLC (vlm_plc.leer_estado); `bandejas`: {estación: N° de bandeja};
    `validaciones`: bocas en las que se apretó Validar en este ciclo. Encola las órdenes de traer y
    guardar bandejas. Devuelve {estación: LED} que tiene que quedar encendido para los guardados.
    """
    cursor.execute("""SELECT * FROM vlm_guardados WHERE equipo = %s AND boca IS NOT NULL AND estado = 'Pendiente'
                        AND (%s IS NULL OR tenant_id = %s) ORDER BY id_guardado FOR UPDATE""",
                   (equipo['codigo'], equipo['tenant_id'], equipo['tenant_id']))
    guardados = cursor.fetchall()
    leds = {}
    if not guardados:
        return leds
    cursor.execute("""SELECT tipo, boca, valor FROM vlm_comandos WHERE id_equipo = %s AND estado IN ('pendiente', 'enviado')""",
                   (equipo['id'],))
    en_cola = list(cursor.fetchall())
    con_indicador = equipo.get('indicador') != 'ninguno'
    for g in guardados:
        boca = g['boca']
        datos = estado['bocas'].get(boca)
        if datos is None:
            continue
        en_boca = {e: bandejas.get(e) for e, ocupada in sorted(datos['estaciones'].items()) if ocupada and bandejas.get(e)}
        cursor.execute("""SELECT d.id, d.bandeja, d.estado, u.indicador
                          FROM vlm_guardados_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                          WHERE d.id_guardado = %s ORDER BY d.id""", (g['id_guardado'],))
        renglones = cursor.fetchall()
        pendientes = [r for r in renglones if r['estado'] == 'Pendiente']
        aviso = g['aviso']

        actual = next((r for r in pendientes if r['id'] == g['id_detalle_en_curso']), None)
        estacion = g['estacion_en_curso']
        if actual and en_boca.get(estacion) != vlm.numero_bandeja(actual['bandeja']):
            actual = None                                       # la bandeja ya no está en la estación
        if actual and boca in validaciones:
            motivo = _validar(cursor, conn, g, actual, ahora)
            if motivo is None:
                pendientes.remove(actual)
                actual, aviso = None, None
            else:
                aviso = motivo
        if actual is None:
            estacion = None
            for r in pendientes:
                numero = vlm.numero_bandeja(r['bandeja'])
                estacion = next((e for e, b in en_boca.items() if b == numero), None)
                if estacion:
                    actual = r
                    break
        if actual and con_indicador and actual['indicador']:
            leds[estacion] = actual['indicador']

        # Bandejas: devolver las terminadas y pedir las que faltan, sin pasarse de las estaciones de la boca
        del_guardado = {vlm.numero_bandeja(r['bandeja']) for r in renglones}
        por_guardar = []
        for r in pendientes:
            numero = vlm.numero_bandeja(r['bandeja'])
            if numero and numero not in por_guardar:
                por_guardar.append(numero)
        cola_boca = [c for c in en_cola if c['boca'] == boca]
        terminadas = [b for b in en_boca.values() if b in del_guardado and b not in por_guardar]
        if terminadas and not any(c['tipo'] == 'guardar' for c in cola_boca):
            _encolar(cursor, equipo, 'guardar', boca, None, g['usuario_plc'], ahora)
            en_cola.append({'tipo': 'guardar', 'boca': boca, 'valor': None})
        pedidas = {c['valor'] for c in cola_boca if c['tipo'] == 'traer'}
        lugar = len(datos['estaciones']) - sum(1 for o in datos['estaciones'].values() if o) - len(pedidas)
        for numero in por_guardar:
            if lugar <= 0:
                break
            if numero in en_boca.values() or numero in pedidas:
                continue
            _encolar(cursor, equipo, 'traer', boca, numero, g['usuario_plc'], ahora)
            en_cola.append({'tipo': 'traer', 'boca': boca, 'valor': numero})
            lugar -= 1

        nuevo = (actual['id'] if actual else None, estacion if actual else None, aviso)
        if nuevo != (g['id_detalle_en_curso'], g['estacion_en_curso'], g['aviso']):
            cursor.execute("""UPDATE vlm_guardados SET id_detalle_en_curso = %s, estacion_en_curso = %s, aviso = %s
                              WHERE id_guardado = %s""", (*nuevo, g['id_guardado']))
    return leds


def estado_pantalla(cursor, cabecera, tenant_id, equipo, conexion):
    """Lo que muestra la pantalla del guardado mientras lo maneja el equipo."""
    cursor.execute("""SELECT d.id, d.bandeja, d.estado FROM vlm_guardados_detalle d
                      WHERE d.id_guardado = %s AND (%s IS NULL OR d.tenant_id = %s)""",
                   (cabecera['id_guardado'], tenant_id, tenant_id))
    renglones = cursor.fetchall()
    resultado = {
        'estado': cabecera['estado'], 'boca': cabecera['boca'], 'modo': cabecera['modo_validar'],
        'en_curso': cabecera['id_detalle_en_curso'], 'estacion': cabecera['estacion_en_curso'],
        'aviso': cabecera['aviso'], 'conexion': conexion,
        'guardados': sorted(r['id'] for r in renglones if r['estado'] != 'Pendiente'), 'bandejas': {},
    }
    if not equipo:
        return resultado
    cursor.execute("SELECT bandejas FROM vlm_estado WHERE id_equipo = %s", (equipo['id'],))
    fila = cursor.fetchone() or {}
    try:
        en_estacion = {int(b): int(e) for e, b in json.loads(fila.get('bandejas') or '{}').items()}
    except (TypeError, ValueError):
        en_estacion = {}
    cursor.execute("""SELECT tipo, valor, estado FROM vlm_comandos WHERE id_equipo = %s AND estado IN ('pendiente', 'enviado')""",
                   (equipo['id'],))
    cola = cursor.fetchall()
    for bandeja in {r['bandeja'] for r in renglones}:
        numero = vlm.numero_bandeja(bandeja)
        if numero in en_estacion:
            texto = f'En la estación {en_estacion[numero]}'
        elif any(c['tipo'] == 'traer' and c['valor'] == numero for c in cola):
            texto = 'Viniendo' if any(c['tipo'] == 'traer' and c['valor'] == numero and c['estado'] == 'enviado'
                                      for c in cola) else 'Pedida'
        else:
            texto = ''
        resultado['bandejas'][bandeja or '—'] = texto
    return resultado
