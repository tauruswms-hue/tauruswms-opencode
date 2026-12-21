"""VLM y carrusel: ubicaciones por bandeja y compartimento, y guardado al cerrar una recepción.

Modelo:
  - El equipo se configura en `vlm_equipos` (pantalla VLM / Carruseles, modules/vlm_equipos.py): nombre,
    marca, conexión con el PLC y mapa de registros. Un equipo con compartimentos y sin configurar se
    usa igual; uno configurado como inactivo no se ofrece al cerrar ni recibe guardados.
  - Un compartimento es una ubicación de almacenamiento cuyo tipo de almacenamiento está marcado como
    automatizado (`tipos_almacenamiento.automatizado`). El equipo va en `pasillo`, la bandeja en
    `estante` y el compartimento en `posicion`; el código es <equipo>-B<nn>-C<nn> (`generar`).
  - Cerrar una recepción "en el VLM" (`cerrar_en_vlm`) asigna cada renglón (material de un contenedor)
    a un compartimento del equipo elegido (`asignar`), deja el stock Saliendo en la ubicación de
    recepción y Entrando en el compartimento (con el contenedor original), y crea un guardado
    (`vlm_guardados` + `vlm_guardados_detalle`) con los renglones agrupados por bandeja.
  - El operario llama cada bandeja y confirma cada renglón (`guardar_renglon`) eligiendo si la caja
    entra entera (`caja`: conserva su contenedor) o si la vacía en el compartimento (`vaciar`: el stock
    pasa al contenedor del compartimento, VC + id de la ubicación). Con el último renglón el guardado
    queda Confirmado y la recepción Confirmada.

Etapa siguiente: mandar los guardados al software del equipo y recibir de él la confirmación.
"""

import re
from collections import OrderedDict
from decimal import Decimal

from modules.auditoria import registrar_movimiento
from modules.batch_utils import DatoInvalido
from modules.capacidad import LITROS_POR_M3, _dec, ocupacion
from modules.estados import exigir_estado
from modules.numeracion import insertar_numerado
from modules.sql_dialect import upsert_incremental_sql

MODOS_GUARDADO = ('caja', 'vaciar')
MAX_BANDEJAS = 999
MAX_COMPARTIMENTOS = 99
_EQUIPO = re.compile(r'^[A-Z0-9][A-Z0-9_]{0,11}$')
_MEDIDAS = (('unidades', 'capacidad_maxima'), ('peso', 'peso_maximo'), ('volumen', 'volumen_maximo'))
_COLS_STOCK = ['Ubicacion', 'Material', 'Lote', 'TipoStock', 'IDContenedor',
               'StockTotal', 'StockDisponible', 'StockEntrando', 'StockSaliendo',
               'UltimaEntrada', 'UltimoMovimiento', 'FechaVencimiento', 'UsuarioUltimoMov', 'tenant_id']
_ES_COMPARTIMENTO = """u.activo = 1 AND ta.automatizado = 1 AND u.pasillo IS NOT NULL AND u.pasillo <> ''
                       AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S')"""
_JOIN_COMPARTIMENTO = """JOIN tipos_almacenamiento ta ON ta.id = u.id_tipo_almacenamiento
                         JOIN tipoubicacion t ON t.id = u.tipoubicacion"""


def numero_bandeja(estante):
    """El número de bandeja que entiende el PLC a partir del estante del compartimento ('B07' -> 7)."""
    digitos = re.sub(r'\D', '', str(estante or ''))
    return int(digitos) if digitos else None


def contenedor_compartimento(id_ubicacion):
    """Contenedor del stock que se vacía en un compartimento (10 caracteres, como IDContenedor)."""
    return f'VC{int(id_ubicacion):08d}'


# ── Equipos y generación de compartimentos ────────────────────────────────

def compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=True):
    """{equipo: {tipo, bandejas, compartimentos, libres}} de los compartimentos activos de cada equipo."""
    entrada = 'AND COALESCE(u.disponible_entrada, 1) <> 0' if solo_con_entrada else ''
    cursor.execute(f"""
        SELECT u.pasillo AS equipo, MIN(ta.nombre) AS tipo, COUNT(DISTINCT u.estante) AS bandejas,
               COUNT(*) AS compartimentos,
               SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM stockcontable sc WHERE sc.Ubicacion = u.id
                                         AND (sc.StockTotal + sc.StockEntrando) > 0) THEN 1 ELSE 0 END) AS libres
        FROM ubicaciones u {_JOIN_COMPARTIMENTO}
        WHERE {_ES_COMPARTIMENTO} {entrada}
          AND (%s IS NULL OR u.tenant_id = %s)
        GROUP BY u.pasillo ORDER BY u.pasillo
    """, (tenant_id, tenant_id))
    return {str(f['equipo']).upper(): {**f, 'libres': int(f['libres'] or 0)} for f in cursor.fetchall()}


def configuraciones(cursor, tenant_id):
    """{codigo: fila de vlm_equipos} del tenant."""
    cursor.execute("SELECT * FROM vlm_equipos WHERE (%s IS NULL OR tenant_id = %s) ORDER BY codigo",
                   (tenant_id, tenant_id))
    return {str(f['codigo']).upper(): f for f in cursor.fetchall()}


def equipos(cursor, tenant_id):
    """[{equipo, nombre, tipo, bandejas, compartimentos, libres}] de los VLM / carruseles que pueden recibir.

    Los que tienen compartimentos que admiten entradas, salvo los configurados como inactivos.
    """
    config = configuraciones(cursor, tenant_id)
    resultado = []
    for codigo, f in compartimentos_por_equipo(cursor, tenant_id).items():
        equipo = config.get(codigo)
        if equipo and not equipo['activo']:
            continue
        resultado.append({**f, 'nombre': equipo['nombre'] if equipo else '',
                          'tipo': equipo['tipo'] if equipo else f['tipo']})
    return resultado


def exigir_equipo_activo(cursor, tenant_id, equipo):
    """DatoInvalido si el equipo está configurado como inactivo."""
    cursor.execute("""SELECT activo FROM vlm_equipos WHERE codigo = %s AND (%s IS NULL OR tenant_id = %s)""",
                   (equipo, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if fila and not fila['activo']:
        raise DatoInvalido(f'El equipo {equipo} está inactivo (VLM / Carruseles): no recibe guardados.')


def _entero(valor, rotulo, minimo, maximo):
    try:
        n = int(str(valor or '').strip())
    except ValueError:
        raise DatoInvalido(f'{rotulo}: tiene que ser un número entero.') from None
    if not minimo <= n <= maximo:
        raise DatoInvalido(f'{rotulo}: entre {minimo} y {maximo}.')
    return n


def _limite(valor, rotulo):
    texto = str(valor if valor is not None else '').strip().replace(',', '.')
    if not texto:
        return Decimal(0)
    try:
        n = Decimal(texto)
    except Exception:
        raise DatoInvalido(f'{rotulo}: "{valor}" no es un número válido.') from None
    if n < 0:
        raise DatoInvalido(f'{rotulo}: no puede ser negativo.')
    return n


def generar(cursor, tenant_id, datos):
    """Crea los compartimentos de un equipo: <equipo>-B<nn>-C<nn>, bandeja por bandeja.

    `datos`: equipo, bandejas, compartimentos (por bandeja), id_tipoubicacion (de almacenamiento),
    id_tipo_almacenamiento (automatizado), id_zona (opcional), capacidad_maxima / peso_maximo /
    volumen_maximo por compartimento (opcionales, 0 = sin límite) y nombre (opcional).
    Los códigos que ya existen se saltean (sirve para agregar bandejas). Devuelve (creados, existentes).
    """
    equipo = str(datos.get('equipo') or '').strip().upper()
    if not _EQUIPO.match(equipo):
        raise DatoInvalido('Equipo: hasta 12 letras, números o guion bajo, sin espacios (por ejemplo VLM1).')
    bandejas = _entero(datos.get('bandejas'), 'Bandejas', 1, MAX_BANDEJAS)
    compartimentos = _entero(datos.get('compartimentos'), 'Compartimentos por bandeja', 1, MAX_COMPARTIMENTOS)
    capacidad = _limite(datos.get('capacidad_maxima'), 'Capacidad máxima')
    peso = _limite(datos.get('peso_maximo'), 'Peso máximo')
    volumen = _limite(datos.get('volumen_maximo'), 'Volumen máximo')

    cursor.execute("""SELECT id, operacion FROM tipoubicacion WHERE id = %s AND (%s IS NULL OR tenant_id = %s)""",
                   (datos.get('id_tipoubicacion'), tenant_id, tenant_id))
    tipo = cursor.fetchone()
    if not tipo or (tipo['operacion'] or '').strip().upper() in ('R', 'S'):
        raise DatoInvalido('Tipo de ubicación: elegí uno de almacenamiento (ni de recepción ni de salida).')
    cursor.execute("""SELECT id FROM tipos_almacenamiento
                      WHERE id = %s AND automatizado = 1 AND activo = 1 AND (%s IS NULL OR tenant_id = %s)""",
                   (datos.get('id_tipo_almacenamiento'), tenant_id, tenant_id))
    almacenamiento = cursor.fetchone()
    if not almacenamiento:
        raise DatoInvalido('Tipo de almacenamiento: elegí uno activo marcado como automatizado (VLM, Carrusel...).')
    id_zona = datos.get('id_zona') or None
    if id_zona:
        cursor.execute("SELECT id FROM zonas WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                       (id_zona, tenant_id, tenant_id))
        if not cursor.fetchone():
            raise DatoInvalido('La zona elegida no existe.')

    ancho_b = max(2, len(str(bandejas)))
    ancho_c = 2
    codigos = [(b, c, f'{equipo}-B{b:0{ancho_b}d}-C{c:0{ancho_c}d}')
               for b in range(1, bandejas + 1) for c in range(1, compartimentos + 1)]
    cursor.execute("SELECT codigo FROM ubicaciones WHERE codigo LIKE %s AND (%s IS NULL OR tenant_id = %s)",
                   (equipo + '-B%', tenant_id, tenant_id))
    existentes = {f['codigo'].upper() for f in cursor.fetchall()}
    cursor.execute("SELECT COALESCE(MAX(orden_picking), 0) AS orden FROM ubicaciones WHERE (%s IS NULL OR tenant_id = %s)",
                   (tenant_id, tenant_id))
    orden = int(cursor.fetchone()['orden'] or 0)
    nombre = str(datos.get('nombre') or '').strip()[:60] or equipo
    creados = 0
    for b, c, codigo in codigos:
        if codigo.upper() in existentes:
            continue
        orden += 1
        cursor.execute("""
            INSERT INTO ubicaciones (codigo, nombre, descipcion, tipoubicacion, id_tipo_almacenamiento, id_zona,
                                     pasillo, estante, posicion, capacidad_maxima, peso_maximo, volumen_maximo,
                                     ocupado, disponible_entrada, disponible_salida, orden_picking, activo, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, 1, 1, %s, 1, %s)
        """, (codigo, f'{nombre} B{b:0{ancho_b}d} C{c:0{ancho_c}d}',
              f'{nombre} · bandeja {b}, compartimento {c}', tipo['id'], almacenamiento['id'], id_zona,
              equipo, f'B{b:0{ancho_b}d}', f'C{c:0{ancho_c}d}', capacidad, peso, volumen, orden, tenant_id))
        creados += 1
    return creados, len(codigos) - creados


# ── Asignación a compartimentos ───────────────────────────────────────────

def _carga_items(cursor, items):
    """{id_material: (kg, m³) por unidad}."""
    ids = sorted({i['id_material'] for i in items})
    if not ids:
        return {}
    cursor.execute(f"""
        SELECT m.id, COALESCE(m.peso_bruto, 0) AS peso,
               COALESCE(m.volumen, 0) * COALESCE(um.conversion_a_base, 1) AS litros
        FROM materiales m LEFT JOIN unidades_medida um ON um.id_unidad = m.volumen_unidad_id
        WHERE m.id IN ({', '.join(['%s'] * len(ids))})
    """, ids)
    return {f['id']: (_dec(f['peso']), _dec(f['litros']) / LITROS_POR_M3) for f in cursor.fetchall()}


def asignar(cursor, tenant_id, equipo, items, contenedor_de):
    """Compartimento para cada renglón: [(item, compartimento)] en orden de bandeja.

    Un renglón va entero a un compartimento que tenga lugar (los mismos máximos que la capacidad de
    una ubicación) y que esté vacío o tenga solo ese material con el mismo lote y tipo de stock (así,
    vaciarlo no mezcla lotes). Preferencia: donde ya está ese material y lote; después un compartimento
    vacío de una bandeja que ya se va a llamar; después el primero vacío por orden. Bloquea los
    compartimentos del equipo (dos cierres al mismo equipo no se asignan lo mismo).
    """
    cursor.execute(f"""
        SELECT u.id, u.codigo, u.estante AS bandeja, u.capacidad_maxima, u.peso_maximo, u.volumen_maximo
        FROM ubicaciones u {_JOIN_COMPARTIMENTO}
        WHERE {_ES_COMPARTIMENTO} AND COALESCE(u.disponible_entrada, 1) <> 0 AND u.pasillo = %s
          AND (%s IS NULL OR u.tenant_id = %s)
        ORDER BY u.orden_picking, u.codigo
        FOR UPDATE
    """, (equipo, tenant_id, tenant_id))
    compartimentos = cursor.fetchall()
    if not compartimentos:
        raise DatoInvalido(f'El equipo {equipo} no tiene compartimentos activos que admitan entradas.')
    ids = [c['id'] for c in compartimentos]
    usados = ocupacion(cursor, tenant_id, ids)
    cursor.execute(f"""
        SELECT Ubicacion, Material, Lote, TipoStock FROM stockcontable
        WHERE Ubicacion IN ({', '.join(['%s'] * len(ids))}) AND (StockTotal + StockEntrando) > 0
          AND (%s IS NULL OR tenant_id = %s)
    """, (*ids, tenant_id, tenant_id))
    contenido = {}                                   # id -> {(material, lote, tipo)}
    for f in cursor.fetchall():
        contenido.setdefault(f['Ubicacion'], set()).add((f['Material'], str(f['Lote']).upper(), f['TipoStock']))

    por_unidad = _carga_items(cursor, items)
    asignado = {c['id']: {'unidades': _dec(usados.get(c['id'], {}).get('unidades')),
                          'peso': _dec(usados.get(c['id'], {}).get('peso')),
                          'volumen': _dec(usados.get(c['id'], {}).get('volumen'))} for c in compartimentos}
    bandejas_usadas = []
    resultado = []
    for item in sorted(items, key=lambda i: (i['id_material'], str(i['lote']))):
        cantidad = _dec(item['cantidad_recibida'])
        kg, m3 = por_unidad.get(item['id_material'], (Decimal(0), Decimal(0)))
        carga = {'unidades': cantidad, 'peso': cantidad * kg, 'volumen': cantidad * m3}
        clave = (item['id_material'], str(item['lote']).upper(), item['tipo_stock'])

        def entra(c, carga=carga):
            return all(_dec(c[limite]) <= 0 or asignado[c['id']][medida] + carga[medida] <= _dec(c[limite])
                       for medida, limite in _MEDIDAS)

        posibles = [c for c in compartimentos if contenido.get(c['id'], set()) <= {clave} and entra(c)]
        if not posibles:
            raise DatoInvalido(
                f'El equipo {equipo} no tiene un compartimento libre con lugar para el material del renglón '
                f'(contenedor {contenedor_de(item)}, {cantidad.normalize():f} u.). Elegí otro equipo u otra forma de cerrar.')

        def preferencia(c, clave=clave):
            if clave in contenido.get(c['id'], set()):
                return (0, 0)
            if c['bandeja'] in bandejas_usadas:
                return (1, bandejas_usadas.index(c['bandeja']))
            return (2, 0)
        elegido = min(posibles, key=lambda c: (preferencia(c), compartimentos.index(c)))
        for medida in asignado[elegido['id']]:
            asignado[elegido['id']][medida] += carga[medida]
        contenido.setdefault(elegido['id'], set()).add(clave)
        if elegido['bandeja'] not in bandejas_usadas:
            bandejas_usadas.append(elegido['bandeja'])
        resultado.append((item, elegido))
    orden_bandeja = {b: i for i, b in enumerate(bandejas_usadas)}
    resultado.sort(key=lambda r: (orden_bandeja[r[1]['bandeja']], r[1]['codigo']))
    return resultado


# ── Cierre de la recepción ────────────────────────────────────────────────

def cerrar_en_vlm(cursor, conn, recepcion, items, equipo, tenant_id, ahora, usuario, contenedor_de):
    """Cierra la recepción guardando en el equipo. Devuelve (numero, id_guardado). No hace commit."""
    exigir_estado(cursor, 'recepciones_cabecera', 'id_recepcion', recepcion['id_recepcion'], 'Abierta',
                  'Cerrada', tenant_id, mensaje=f"La recepción {recepcion['numero']} ya no está Abierta.",
                  fecha_cierre=ahora, usuario_cierre=usuario)
    exigir_equipo_activo(cursor, tenant_id, equipo)
    asignaciones = asignar(cursor, tenant_id, equipo, items, contenedor_de)
    sql_saliendo = upsert_incremental_sql('stockcontable', _COLS_STOCK, ['Ubicacion', 'Material', 'IDContenedor'],
                                          ['StockSaliendo'], ['UltimoMovimiento', 'UsuarioUltimoMov'])
    sql_entrando = upsert_incremental_sql('stockcontable', _COLS_STOCK, ['Ubicacion', 'Material', 'IDContenedor'],
                                          ['StockEntrando'], ['UltimoMovimiento', 'UsuarioUltimoMov'])
    numero, id_guardado = insertar_numerado(cursor, 'guardado_vlm', tenant_id, """
        INSERT INTO vlm_guardados (numero, equipo, id_recepcion, estado, usuario_creacion, fecha_creacion, tenant_id)
        VALUES (%s, %s, %s, 'Pendiente', %s, %s, %s)
    """, (equipo, recepcion['id_recepcion'], usuario, ahora, tenant_id), anio=ahora.year)
    for item, comp in asignaciones:
        contenedor = contenedor_de(item)
        cantidad = item['cantidad_recibida']
        cursor.execute(sql_saliendo, (recepcion['id_ubicacion_recep'], item['id_material'], item['lote'],
                                      item['tipo_stock'], contenedor, 0, 0, 0, cantidad,
                                      None, ahora, item['fecha_vencimiento'], usuario, tenant_id))
        registrar_movimiento(conn, tenant_id=tenant_id, accion='RECEPCION', usuario=usuario, modulo='recepciones',
                             id_ubicacion=recepcion['id_ubicacion_recep'], id_material=item['id_material'],
                             id_contenedor=contenedor, lote=item['lote'], tipo_stock=item['tipo_stock'],
                             cantidad=-cantidad, documento=numero,
                             detalle=f"Stock saliendo al cerrar recepción {recepcion['numero']} hacia {equipo}")
        cursor.execute(sql_entrando, (comp['id'], item['id_material'], item['lote'], item['tipo_stock'], contenedor,
                                      0, 0, cantidad, 0, None, ahora, item['fecha_vencimiento'], usuario, tenant_id))
        registrar_movimiento(conn, tenant_id=tenant_id, accion='RECEPCION', usuario=usuario, modulo='recepciones',
                             id_ubicacion=comp['id'], id_material=item['id_material'], id_contenedor=contenedor,
                             lote=item['lote'], tipo_stock=item['tipo_stock'], cantidad=cantidad, documento=numero,
                             detalle=f"Stock entrando al compartimento {comp['codigo']} (guardado {numero})")
        cursor.execute("""
            INSERT INTO vlm_guardados_detalle
                (id_guardado, bandeja, id_ubicacion, id_material, lote, tipo_stock, fecha_vencimiento, cantidad,
                 id_contenedor_origen, estado, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pendiente', %s)
        """, (id_guardado, comp['bandeja'], comp['id'], item['id_material'], item['lote'], item['tipo_stock'],
              item['fecha_vencimiento'], cantidad, contenedor, tenant_id))
    return numero, id_guardado


# ── Lectura y confirmación del guardado ───────────────────────────────────

def guardado(cursor, id_guardado, tenant_id):
    """Cabecera y renglones agrupados por bandeja: (cabecera, OrderedDict bandeja -> [renglones])."""
    cursor.execute("""
        SELECT g.*, r.numero AS recepcion_numero, r.id_ubicacion_recep
        FROM vlm_guardados g LEFT JOIN recepciones_cabecera r ON r.id_recepcion = g.id_recepcion
        WHERE g.id_guardado = %s AND (%s IS NULL OR g.tenant_id = %s)
    """, (id_guardado, tenant_id, tenant_id))
    cabecera = cursor.fetchone()
    if not cabecera:
        return None, None
    cursor.execute("""
        SELECT d.*, u.codigo AS ubicacion_codigo, u.posicion AS compartimento,
               m.codigo AS material_codigo, m.nombre AS material_nombre, un.nombre AS unidad_nombre
        FROM vlm_guardados_detalle d
        JOIN ubicaciones u ON u.id = d.id_ubicacion
        JOIN materiales m ON m.id = d.id_material
        LEFT JOIN unidades_medida un ON un.id_unidad = m.unidad_medida_id
        WHERE d.id_guardado = %s AND (%s IS NULL OR d.tenant_id = %s)
        ORDER BY d.id
    """, (id_guardado, tenant_id, tenant_id))
    bandejas = OrderedDict()
    for fila in cursor.fetchall():
        bandejas.setdefault(fila['bandeja'] or '—', []).append(fila)
    return cabecera, bandejas


def guardados_de_recepcion(cursor, id_recepcion, tenant_id):
    cursor.execute("""SELECT id_guardado, numero, equipo, estado FROM vlm_guardados
                      WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s) ORDER BY id_guardado""",
                   (id_recepcion, tenant_id, tenant_id))
    return cursor.fetchall()


def guardar_renglon(cursor, conn, id_detalle, modo, tenant_id, usuario, ahora):
    """Confirma que el renglón quedó en su compartimento. Devuelve el estado del guardado. No hace commit.

    `modo`: 'caja' (el contenedor entra entero) o 'vaciar' (el stock pasa al contenedor del compartimento;
    no puede mezclarse con otro lote o tipo de stock del mismo material que ya esté ahí).
    """
    if modo not in MODOS_GUARDADO:
        raise DatoInvalido('Elegí si la caja entra entera o se vacía en el compartimento.')
    cursor.execute("""
        SELECT d.*, g.numero, g.id_recepcion, g.estado AS estado_guardado, r.id_ubicacion_recep,
               u.codigo AS ubicacion_codigo
        FROM vlm_guardados_detalle d
        JOIN vlm_guardados g ON g.id_guardado = d.id_guardado
        LEFT JOIN recepciones_cabecera r ON r.id_recepcion = g.id_recepcion
        JOIN ubicaciones u ON u.id = d.id_ubicacion
        WHERE d.id = %s AND (%s IS NULL OR d.tenant_id = %s)
        FOR UPDATE
    """, (id_detalle, tenant_id, tenant_id))
    renglon = cursor.fetchone()
    if not renglon:
        raise DatoInvalido('El renglón del guardado no existe.')
    if renglon['estado'] != 'Pendiente':
        raise DatoInvalido('Ese renglón ya se guardó (lo confirmó otro usuario).')
    material, comp, origen = renglon['id_material'], renglon['id_ubicacion'], renglon['id_contenedor_origen']
    cantidad = renglon['cantidad']
    destino = origen if modo == 'caja' else contenedor_compartimento(comp)

    if modo == 'vaciar':
        cursor.execute("""SELECT Lote, TipoStock, StockTotal + StockEntrando AS cantidad FROM stockcontable
                          WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s FOR UPDATE""",
                       (comp, material, destino))
        previo = cursor.fetchone()
        if previo and _dec(previo['cantidad']) > 0 and (
                str(previo['Lote']).upper() != str(renglon['lote']).upper() or previo['TipoStock'] != renglon['tipo_stock']):
            raise DatoInvalido(f"El compartimento {renglon['ubicacion_codigo']} ya tiene este material con el lote "
                               f"{previo['Lote']} ({previo['TipoStock']}): guardá la caja entera o usá otro compartimento.")

    # Sale de la ubicación de recepción (lo reservado como Saliendo al cerrar)
    cursor.execute("""DELETE FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                        AND (%s IS NULL OR tenant_id = %s)""",
                   (renglon['id_ubicacion_recep'], material, origen, tenant_id, tenant_id))
    registrar_movimiento(conn, tenant_id=tenant_id, accion='GUARDADO_VLM', usuario=usuario, modulo='recepciones',
                         id_ubicacion=renglon['id_ubicacion_recep'], id_material=material, id_contenedor=origen,
                         lote=renglon['lote'], tipo_stock=renglon['tipo_stock'], cantidad=-cantidad,
                         documento=renglon['numero'], detalle=f"Sale de recepción (guardado {renglon['numero']})")
    if modo == 'caja':
        cursor.execute("""
            UPDATE stockcontable
            SET StockTotal = StockTotal + StockEntrando, StockDisponible = StockDisponible + StockEntrando,
                StockEntrando = 0, UltimaEntrada = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s
            WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s AND (%s IS NULL OR tenant_id = %s)
        """, (ahora, ahora, usuario, comp, material, origen, tenant_id, tenant_id))
    else:
        cursor.execute("""DELETE FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                            AND (%s IS NULL OR tenant_id = %s)""", (comp, material, origen, tenant_id, tenant_id))
        sql = upsert_incremental_sql('stockcontable', _COLS_STOCK, ['Ubicacion', 'Material', 'IDContenedor'],
                                     ['StockTotal', 'StockDisponible'],
                                     ['Lote', 'TipoStock', 'UltimaEntrada', 'UltimoMovimiento', 'FechaVencimiento',
                                      'UsuarioUltimoMov'])
        cursor.execute(sql, (comp, material, renglon['lote'], renglon['tipo_stock'], destino, cantidad, cantidad, 0, 0,
                             ahora, ahora, renglon['fecha_vencimiento'], usuario, tenant_id))
    registrar_movimiento(conn, tenant_id=tenant_id, accion='GUARDADO_VLM', usuario=usuario, modulo='recepciones',
                         id_ubicacion=comp, id_material=material, id_contenedor=destino, lote=renglon['lote'],
                         tipo_stock=renglon['tipo_stock'], cantidad=cantidad, documento=renglon['numero'],
                         detalle=f"Guardado en {renglon['ubicacion_codigo']} "
                                 f"({'caja entera' if modo == 'caja' else 'vaciado en el compartimento'})")
    cursor.execute("""UPDATE vlm_guardados_detalle
                      SET estado = 'Guardado', modo = %s, id_contenedor_destino = %s, usuario_guardado = %s,
                          fecha_guardado = %s
                      WHERE id = %s""", (modo, destino, usuario, ahora, id_detalle))

    cursor.execute("SELECT COUNT(*) AS n FROM vlm_guardados_detalle WHERE id_guardado = %s AND estado = 'Pendiente'",
                   (renglon['id_guardado'],))
    pendientes = cursor.fetchone()['n']
    if not pendientes:
        cursor.execute("""UPDATE vlm_guardados SET estado = 'Confirmado', fecha_confirmacion = %s,
                          usuario_confirmacion = %s WHERE id_guardado = %s AND estado = 'Pendiente'""",
                       (ahora, usuario, renglon['id_guardado']))
        if renglon['id_recepcion']:
            cursor.execute("""
                UPDATE recepciones_cabecera SET estado = 'Confirmada'
                WHERE id_recepcion = %s AND estado = 'Cerrada' AND (%s IS NULL OR tenant_id = %s)
                  AND NOT EXISTS (SELECT 1 FROM omc o WHERE o.id_recepcion = recepciones_cabecera.id_recepcion
                                  AND o.estado = 'Pendiente')
                  AND NOT EXISTS (SELECT 1 FROM vlm_guardados g WHERE g.id_recepcion = recepciones_cabecera.id_recepcion
                                  AND g.estado = 'Pendiente')
            """, (renglon['id_recepcion'], tenant_id, tenant_id))
    return {'pendientes': pendientes, 'destino': destino, 'numero': renglon['numero']}
