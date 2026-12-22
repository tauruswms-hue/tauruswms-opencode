"""Operaciones de un VLM con su PLC: guardado de recepciones (fase 2), picking de pedidos (fase 3) e
inventario (fase 4).

Un documento (guardado `vlm_guardados`, picking `vlm_pickings` o inventario `vlm_inventarios`) tiene
renglones, cada uno en un
compartimento de una bandeja. Desde su pantalla el operario elige la boca y "usa el equipo"
(`iniciar`); desde ahí lo maneja el controlador (vlm_controlador.py), que en cada ciclo llama a
`coordinar` para cada documento Pendiente con boca:
  - pide las bandejas con renglones pendientes a la boca, en el orden de los renglones, hasta llenar
    sus estaciones, y devuelve (orden guardar) las del documento que ya no tienen renglones pendientes;
  - toma como renglón en curso el primero pendiente cuya bandeja está en una estación de la boca y
    enciende en esa estación el LED de origen con el indicador del compartimento
    (`ubicaciones.indicador`) y, en el picking, el LED de destino con el cajón del pedido;
  - con Validar en esa boca confirma el renglón en curso (`vlm.guardar_renglon` con el modo elegido,
    `vlm_picking.tomar` con la cantidad reservada, o en el inventario "el conteo coincide con el
    sistema") y pasa al siguiente; si no se puede, lo deja en curso y anota el motivo en `aviso`.
  - el inventario queda Terminado cuando no le quedan renglones por contar ni bandejas en la boca (el
    guardado y el picking cambian de estado solos con su último renglón).
Los botones de cada renglón siguen sirviendo para confirmarlo a mano. `dejar` vuelve al modo manual
(el controlador apaga los LED). Una boca la usa un documento por vez.
"""

import json
import logging

from modules import vlm
from modules import vlm_plc as plc
from modules.batch_utils import DatoInvalido

logger = logging.getLogger(__name__)

MODOS_VALIDAR = {'vaciar': 'Vaciar en el compartimento', 'caja': 'Entra la caja entera'}


def _renglones_guardado(cursor, id_documento):
    cursor.execute("""SELECT d.id, d.bandeja, d.estado, u.indicador, NULL AS cajon
                      FROM vlm_guardados_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                      WHERE d.id_guardado = %s ORDER BY d.id""", (id_documento,))
    return cursor.fetchall()


def _renglones_picking(cursor, id_documento):
    cursor.execute("""SELECT d.id, d.bandeja, d.estado, u.indicador, d.cajon
                      FROM vlm_pickings_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                      WHERE d.id_picking = %s AND d.estado <> 'Anulado' ORDER BY d.id""", (id_documento,))
    return cursor.fetchall()


def _validar_guardado(cursor, conn, cabecera, renglon, ahora):
    vlm.guardar_renglon(cursor, conn, renglon['id'], cabecera['modo_validar'], cabecera['tenant_id'],
                        cabecera['usuario_plc'] or f"VLM {cabecera['equipo']}", ahora)


def _validar_picking(cursor, conn, cabecera, renglon, ahora):
    from modules import vlm_picking
    vlm_picking.tomar(cursor, conn, renglon['id'], None, cabecera['tenant_id'],
                      cabecera['usuario_plc'] or f"VLM {cabecera['equipo']}", ahora)


def _renglones_inventario(cursor, id_documento):
    """Líneas del inventario; quedan "Contado" si ya se contaron o si el inventario ya no está Abierto."""
    cursor.execute("""SELECT d.id, u.estante AS bandeja, u.indicador, NULL AS cajon,
                             CASE WHEN d.stock_contado IS NULL AND ic.estado = 'Abierto' THEN 'Pendiente'
                                  ELSE 'Contado' END AS estado
                      FROM vlm_inventarios v
                      JOIN inventarios_cabecera ic ON ic.id = v.id_inventario
                      JOIN inventarios_detalle d ON d.id_inventario = v.id_inventario
                      JOIN ubicaciones u ON u.id = d.id_ubicacion
                      WHERE v.id_vlm_inventario = %s
                      ORDER BY u.orden_picking, u.codigo, d.id""", (id_documento,))
    return cursor.fetchall()


def _validar_inventario(cursor, conn, cabecera, renglon, ahora):
    """Validar = lo que hay coincide con el sistema."""
    cursor.execute("""UPDATE inventarios_detalle d
                      JOIN inventarios_cabecera ic ON ic.id = d.id_inventario
                      SET d.stock_contado = d.stock_sistema, d.fecha_conteo = %s, d.usuario_conteo = %s
                      WHERE d.id = %s AND d.stock_contado IS NULL AND ic.estado = 'Abierto'""",
                   (ahora, cabecera['usuario_plc'] or f"VLM {cabecera['equipo']}", renglon['id']))
    if not cursor.rowcount:
        raise DatoInvalido('La línea ya se contó o el inventario ya no está Abierto.')


def _terminar_inventario(cursor, id_documento):
    cursor.execute("""UPDATE vlm_inventarios SET estado = 'Terminado', boca = NULL, id_detalle_en_curso = NULL,
                          estacion_en_curso = NULL WHERE id_vlm_inventario = %s""", (id_documento,))


# tipo -> (tabla, clave, nombre, renglones, validar, terminar: al no quedar renglones ni bandejas en la boca)
DOCUMENTOS = {
    'guardado': ('vlm_guardados', 'id_guardado', 'guardado', _renglones_guardado, _validar_guardado, None),
    'picking': ('vlm_pickings', 'id_picking', 'picking', _renglones_picking, _validar_picking, None),
    'inventario': ('vlm_inventarios', 'id_vlm_inventario', 'inventario', _renglones_inventario, _validar_inventario,
                   _terminar_inventario),
}


def equipo_conectable(cursor, tenant_id, codigo):
    """La configuración del equipo si recibe órdenes (activo y Modbus TCP); si no, None."""
    cursor.execute("""SELECT * FROM vlm_equipos WHERE codigo = %s AND activo = 1 AND protocolo = 'modbus_tcp'
                        AND (%s IS NULL OR tenant_id = %s)""", (codigo, tenant_id, tenant_id))
    return cursor.fetchone()


def _documento_bloqueado(cursor, tipo, id_documento, tenant_id):
    tabla, clave, nombre = DOCUMENTOS[tipo][:3]
    cursor.execute(f"""SELECT * FROM {tabla} WHERE {clave} = %s AND (%s IS NULL OR tenant_id = %s)
                       FOR UPDATE""", (id_documento, tenant_id, tenant_id))
    documento = cursor.fetchone()
    if not documento:
        raise DatoInvalido(f'El {nombre} no existe.')
    if documento['estado'] != 'Pendiente':
        raise DatoInvalido(f"El {nombre} {documento['numero']} ya está {documento['estado']}.")
    return documento


def iniciar(cursor, tipo, id_documento, tenant_id, boca, modo, usuario):
    """El controlador pasa a manejar el documento por la boca elegida. También cambia la boca o el modo."""
    tabla, clave = DOCUMENTOS[tipo][:2]
    documento = _documento_bloqueado(cursor, tipo, id_documento, tenant_id)
    equipo = equipo_conectable(cursor, tenant_id, documento['equipo'])
    if not equipo:
        raise DatoInvalido(f"El equipo {documento['equipo']} no está conectado a su PLC (VLM / Carruseles): "
                           f"confirmá cada renglón con sus botones.")
    try:
        boca = int(boca or 1)
    except (TypeError, ValueError):
        boca = 0
    if not 1 <= boca <= int(equipo['bocas'] or 1):
        raise DatoInvalido(f"El equipo {equipo['codigo']} no tiene la boca {boca}.")
    if tipo == 'guardado' and modo not in vlm.MODOS_GUARDADO:
        raise DatoInvalido('Elegí qué hace Validar: vaciar en el compartimento o guardar la caja entera.')
    for otro_tipo, (otra_tabla, otra_clave, otro_nombre, *_) in DOCUMENTOS.items():
        cursor.execute(f"""SELECT numero FROM {otra_tabla}
                           WHERE equipo = %s AND boca = %s AND estado = 'Pendiente' AND {otra_clave} <> %s
                             AND (%s IS NULL OR tenant_id = %s)""",
                       (documento['equipo'], boca, id_documento if otro_tipo == tipo else 0, tenant_id, tenant_id))
        otro = cursor.fetchone()
        if otro:
            raise DatoInvalido(f"La boca {boca} del {documento['equipo']} la está usando el {otro_nombre} {otro['numero']}: "
                               f"terminalo o dejá el equipo desde ese {otro_nombre}.")
    misma_boca = documento['boca'] == boca
    sets = ["boca = %s", "usuario_plc = %s", "aviso = NULL", "id_detalle_en_curso = %s", "estacion_en_curso = %s"]
    params = [boca, usuario, documento['id_detalle_en_curso'] if misma_boca else None,
              documento['estacion_en_curso'] if misma_boca else None]
    if tipo == 'guardado':
        sets.append("modo_validar = %s")
        params.append(modo)
    cursor.execute(f"UPDATE {tabla} SET {', '.join(sets)} WHERE {clave} = %s", (*params, id_documento))
    return equipo


def dejar(cursor, tipo, id_documento, tenant_id):
    """Vuelve al modo manual: el controlador deja de pedir bandejas y apaga los LED."""
    tabla, clave = DOCUMENTOS[tipo][:2]
    _documento_bloqueado(cursor, tipo, id_documento, tenant_id)
    cursor.execute(f"""UPDATE {tabla} SET boca = NULL, id_detalle_en_curso = NULL, estacion_en_curso = NULL,
                           aviso = NULL WHERE {clave} = %s""", (id_documento,))


def _encolar(cursor, equipo, tipo, boca, valor, usuario, ahora):
    cursor.execute("""INSERT INTO vlm_comandos (id_equipo, tipo, boca, valor, estado, usuario, fecha_creacion, tenant_id)
                      VALUES (%s, %s, %s, %s, 'pendiente', %s, %s, %s)""",
                   (equipo['id'], tipo, boca, valor, usuario, ahora, equipo['tenant_id']))


def _validar(cursor, conn, tipo, cabecera, renglon, ahora):
    """Confirma el renglón en curso. Devuelve None si se confirmó; si no, el motivo."""
    cursor.execute("SAVEPOINT vlm_validar")
    try:
        DOCUMENTOS[tipo][4](cursor, conn, cabecera, renglon, ahora)
    except DatoInvalido as e:
        cursor.execute("ROLLBACK TO SAVEPOINT vlm_validar")
        return str(e)
    except Exception:
        cursor.execute("ROLLBACK TO SAVEPOINT vlm_validar")
        logger.exception('VLM %s: no se pudo confirmar el renglón %s del %s con Validar', cabecera['equipo'],
                         renglon['id'], tipo)
        return 'No se pudo confirmar el renglón con Validar: confirmalo con los botones de la pantalla.'
    cursor.execute("RELEASE SAVEPOINT vlm_validar")
    return None


def coordinar(cursor, conn, equipo, estado, bandejas, validaciones, ahora):
    """Un paso de los documentos del equipo que usan el PLC (lo llama el controlador en cada ciclo).

    `estado`: lectura del PLC (vlm_plc.leer_estado); `bandejas`: {estación: N° de bandeja};
    `validaciones`: bocas en las que se apretó Validar en este ciclo. Encola las órdenes de traer y
    guardar bandejas. Devuelve {registro del PLC: valor} de los LED que tienen que quedar encendidos.
    """
    documentos = []
    for tipo, (tabla, clave, *_) in DOCUMENTOS.items():
        cursor.execute(f"""SELECT *, {clave} AS id_documento FROM {tabla}
                           WHERE equipo = %s AND boca IS NOT NULL AND estado = 'Pendiente'
                             AND (%s IS NULL OR tenant_id = %s) ORDER BY {clave} FOR UPDATE""",
                       (equipo['codigo'], equipo['tenant_id'], equipo['tenant_id']))
        documentos += [(tipo, d) for d in cursor.fetchall()]
    leds = {}
    if not documentos:
        return leds
    cursor.execute("""SELECT tipo, boca, valor FROM vlm_comandos WHERE id_equipo = %s AND estado IN ('pendiente', 'enviado')""",
                   (equipo['id'],))
    en_cola = list(cursor.fetchall())
    con_indicador = equipo.get('indicador') != 'ninguno'
    for tipo, d in documentos:
        tabla, clave, _, renglones_de, _, terminar = DOCUMENTOS[tipo]
        boca = d['boca']
        datos = estado['bocas'].get(boca)
        if datos is None:
            continue
        en_boca = {e: bandejas.get(e) for e, ocupada in sorted(datos['estaciones'].items()) if ocupada and bandejas.get(e)}
        renglones = renglones_de(cursor, d['id_documento'])
        pendientes = [r for r in renglones if r['estado'] == 'Pendiente']
        aviso = d['aviso']

        actual = next((r for r in pendientes if r['id'] == d['id_detalle_en_curso']), None)
        estacion = d['estacion_en_curso']
        if actual and en_boca.get(estacion) != vlm.numero_bandeja(actual['bandeja']):
            actual = None                                       # la bandeja ya no está en la estación
        if actual and boca in validaciones:
            motivo = _validar(cursor, conn, tipo, d, actual, ahora)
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
        if actual and con_indicador:
            if actual['indicador']:
                leds[plc.LED_ORIGEN[estacion]] = actual['indicador']
            if actual['cajon']:
                leds[plc.LED_DESTINO[estacion]] = actual['cajon']

        # Bandejas: devolver las terminadas y pedir las que faltan, sin pasarse de las estaciones de la boca
        del_documento = {vlm.numero_bandeja(r['bandeja']) for r in renglones}
        por_hacer = []
        for r in pendientes:
            numero = vlm.numero_bandeja(r['bandeja'])
            if numero and numero not in por_hacer:
                por_hacer.append(numero)
        cola_boca = [c for c in en_cola if c['boca'] == boca]
        terminadas = [b for b in en_boca.values() if b in del_documento and b not in por_hacer]
        if terminadas and not any(c['tipo'] == 'guardar' for c in cola_boca):
            _encolar(cursor, equipo, 'guardar', boca, None, d['usuario_plc'], ahora)
            en_cola.append({'tipo': 'guardar', 'boca': boca, 'valor': None})
        pedidas = {c['valor'] for c in cola_boca if c['tipo'] == 'traer'}
        lugar = len(datos['estaciones']) - sum(1 for o in datos['estaciones'].values() if o) - len(pedidas)
        for numero in por_hacer:
            if lugar <= 0:
                break
            if numero in en_boca.values() or numero in pedidas:
                continue
            _encolar(cursor, equipo, 'traer', boca, numero, d['usuario_plc'], ahora)
            en_cola.append({'tipo': 'traer', 'boca': boca, 'valor': numero})
            lugar -= 1

        if terminar and not pendientes and not any(b in del_documento for b in en_boca.values()):
            terminar(cursor, d['id_documento'])
            continue
        nuevo = (actual['id'] if actual else None, estacion if actual else None, aviso)
        if nuevo != (d['id_detalle_en_curso'], d['estacion_en_curso'], d['aviso']):
            cursor.execute(f"""UPDATE {tabla} SET id_detalle_en_curso = %s, estacion_en_curso = %s, aviso = %s
                               WHERE {clave} = %s""", (*nuevo, d['id_documento']))
    return leds


def estado_pantalla(cursor, tipo, cabecera, equipo, conexion):
    """Lo que muestra la pantalla del documento mientras lo maneja el equipo."""
    renglones = DOCUMENTOS[tipo][3](cursor, cabecera[DOCUMENTOS[tipo][1]])
    resultado = {
        'estado': cabecera['estado'], 'boca': cabecera['boca'], 'modo': cabecera.get('modo_validar'),
        'en_curso': cabecera['id_detalle_en_curso'], 'estacion': cabecera['estacion_en_curso'],
        'aviso': cabecera['aviso'], 'conexion': conexion,
        'hechos': sorted(r['id'] for r in renglones if r['estado'] != 'Pendiente'), 'bandejas': {},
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


def conexion(cursor, equipo):
    """{'vivo', 'conectado', 'texto'} del controlador del equipo."""
    from modules import vlm_equipos
    return vlm_equipos.resumen_conexion(equipo, vlm_equipos.fila_estado(cursor, equipo['id']))
