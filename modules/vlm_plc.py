"""Perfil del VLM de DH Systems con PLC Fatek por Modbus TCP (docs/vlm/Registros Modbus.pdf).

Todos los registros son holding registers (base 0; 400001 = dirección 0):

    0 / 2    N° de bandeja a traer a la boca 1 / 2                (escribe Taurus)
    1 / 3    Orden de la boca 1 / 2: 1 = ir a buscarla             (Taurus pone 1, el PLC vuelve a 0)
    4..7     LED de origen de las estaciones 1..4 (pick-to-light)  (0 apaga, 1..N enciende)
    8..11    LED de destino de las estaciones 1..4 (put-to-light)
    12       Estado del almacén: 0 reposo, 1 en movimiento, 2 alarma, 3 elevador ocupado
    13..16   Estado de las estaciones 1..4: 0 libre, 1 ocupada
    17 / 18  Validación de la boca 1 / 2: el PLC pone 1 cuando el operario aprieta Validar
             en el equipo; Taurus la vuelve a 0 al leerla
    19 / 20  Guardar la bandeja de la boca 1 / 2: Taurus pone 1, el PLC vuelve a 0
    21 / 22  Modo de la boca 1 / 2: 1 = modo PC (acepta órdenes de Taurus), 0 = modo PLC

Una boca tiene una o más estaciones (dónde se apoya la bandeja): el equipo tiene hasta 4, todas en
una boca o repartidas entre las dos (Manual VICS, "Configuración de las estaciones de trabajo"). Con
más de una, el equipo puede traer la siguiente bandeja mientras el operario trabaja la anterior; la
trae a la primera estación libre. Las órdenes de LED de la consola usan los de la primera estación de
la boca; el guardado con el PLC enciende el de la estación donde está la bandeja.

Reglas (docs/vlm/Diagrama secuencia de bandejas, Documento Conceptual Control Ciclo VLM):
  - traer: boca en modo PC, almacén en reposo, una estación de la boca libre y sin orden pendiente;
  - guardar: boca en modo PC, almacén en reposo o con el elevador ocupado, una estación de la boca
    ocupada y sin guardado pendiente.
"""

CANTIDAD_REGISTROS = 23
BANDEJA = {1: 0, 2: 2}
ORDEN = {1: 1, 2: 3}
LED_ORIGEN = {1: 4, 2: 5, 3: 6, 4: 7}
LED_DESTINO = {1: 8, 2: 9, 3: 10, 4: 11}
ESTADO_ALMACEN = 12
ESTADO_ESTACION = {1: 13, 2: 14, 3: 15, 4: 16}
VALIDACION = {1: 17, 2: 18}
GUARDAR = {1: 19, 2: 20}
MODO_PC = {1: 21, 2: 22}

REPOSO, EN_MOVIMIENTO, EN_ALARMA, ELEVADOR_OCUPADO = 0, 1, 2, 3
ESTADOS_ALMACEN = {
    REPOSO: 'En reposo',
    EN_MOVIMIENTO: 'En movimiento',
    EN_ALARMA: 'En alarma',
    ELEVADOR_OCUPADO: 'Elevador ocupado',
}
PAUSA_ESCRITURA = 0.5      # segundos entre escribir el N° de bandeja y la orden (como VICS)


def estaciones_de(equipo):
    """{boca: [estaciones]} según la configuración del equipo ('1', '1,2' ... '1,2,3,4' por boca)."""
    resultado = {}
    for boca in range(1, int(equipo.get('bocas') or 1) + 1):
        texto = str(equipo.get(f'estaciones_boca{boca}') or '').strip()
        lista = [int(x) for x in texto.split(',') if x.strip().isdigit()]
        resultado[boca] = lista or [boca]
    return resultado


def leer_estado(registros, equipo):
    """El estado legible a partir de los 23 registros leídos."""
    r = list(registros) + [0] * (CANTIDAD_REGISTROS - len(registros))
    bocas = {}
    for boca, estaciones in estaciones_de(equipo).items():
        bocas[boca] = {
            'modo_pc': r[MODO_PC[boca]] == 1,
            'orden_pendiente': r[ORDEN[boca]] == 1,
            'guardado_pendiente': r[GUARDAR[boca]] == 1,
            'validacion': r[VALIDACION[boca]] == 1,
            'bandeja_pedida': r[BANDEJA[boca]],
            'estaciones': {e: r[ESTADO_ESTACION[e]] == 1 for e in estaciones},   # True = ocupada
            'led_origen': r[LED_ORIGEN[estaciones[0]]],
            'led_destino': r[LED_DESTINO[estaciones[0]]],
        }
    almacen = r[ESTADO_ALMACEN]
    return {'almacen': almacen, 'almacen_texto': ESTADOS_ALMACEN.get(almacen, f'Desconocido ({almacen})'),
            'bocas': bocas}


def motivo_no_traer(estado, boca):
    """None si se puede pedir una bandeja a la boca; si no, el motivo."""
    b = estado['bocas'].get(boca)
    if b is None:
        return f'El equipo no tiene la boca {boca}.'
    if not b['modo_pc']:
        return f'La boca {boca} está en modo PLC: pasala a modo PC en la consola del equipo.'
    if b['orden_pendiente']:
        return f'La boca {boca} todavía tiene una orden en curso.'
    if estado['almacen'] != REPOSO:
        return f'El equipo está {estado["almacen_texto"].lower()}.'
    if all(b['estaciones'].values()):
        return f'No hay estación libre en la boca {boca}: guardá una bandeja primero.'
    return None


def motivo_no_guardar(estado, boca):
    """None si se puede guardar la bandeja de la boca; si no, el motivo."""
    b = estado['bocas'].get(boca)
    if b is None:
        return f'El equipo no tiene la boca {boca}.'
    if not b['modo_pc']:
        return f'La boca {boca} está en modo PLC: pasala a modo PC en la consola del equipo.'
    if b['guardado_pendiente']:
        return f'La boca {boca} ya tiene un guardado en curso.'
    if estado['almacen'] not in (REPOSO, ELEVADOR_OCUPADO):
        return f'El equipo está {estado["almacen_texto"].lower()}.'
    if not any(b['estaciones'].values()):
        return f'No hay bandeja en la boca {boca}.'
    return None


def registro_led(equipo, boca, destino=False):
    """Dirección del LED (origen o destino) de la boca: el de su primera estación."""
    estacion = estaciones_de(equipo)[boca][0]
    return (LED_DESTINO if destino else LED_ORIGEN)[estacion]
