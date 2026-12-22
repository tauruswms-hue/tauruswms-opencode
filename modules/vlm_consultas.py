"""VLM fases 4 y 5: consultas, mover, inventario, migración desde VICS y puesta en marcha de un equipo.

Todo se hace por el código del equipo (también sirve para un equipo con compartimentos y sin configurar):

  - Consultas (/vlm/consultas/<codigo>): ocupación por bandeja, contenido de cada compartimento (con
    "Mover"), movimientos de stock por bandeja y rotación de los materiales (salidas por picking en los
    últimos días, clase ABC y cobertura).
  - Mover (`mover`, POST /vlm/mover/<codigo>): dentro del mismo equipo, la caja entera (el contenedor
    con todo lo que tiene, conserva su número) o unidades de un material al contenedor del compartimento
    destino (VC + id); controla la capacidad del destino y que no se mezclen lotes. Historial
    MOVIMIENTO_VLM en los dos lados.
  - Inventario (`crear_inventario_vlm`, /vlm/inventario): un inventario común (modules/inventario.py) de
    los compartimentos del equipo, por rango de bandejas y/o por material, con su vínculo en
    `vlm_inventarios`. Se cuenta en su pantalla, línea por línea; con el PLC el equipo trae las bandejas,
    enciende el compartimento y Validar registra que el conteo coincide (modules/vlm_operaciones.py).
    El cierre y el ajuste son los del inventario común.
  - Migración desde VICS (`migrar`, /vlm/migracion/<codigo>): carga el stock inicial y el LED de cada
    compartimento desde un archivo (CSV / XLSX / JSON) exportado de VICS: bandeja, compartimento,
    material, lote, vencimiento, tipo_stock, cantidad, indicador. Primero se revisa y después se importa,
    todo o nada, solo en compartimentos vacíos. El stock queda en el contenedor del compartimento con
    historial MIGRACION_VLM (no se publica a Intercambio: no es un movimiento real).
  - Puesta en marcha (`puesta_en_marcha`): la lista de lo que falta para operar el equipo.
"""

import datetime
from collections import OrderedDict
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from modules import vlm, vlm_operaciones
from modules.auditoria import registrar_movimiento
from modules.batch_utils import DatoInvalido, parse_file
from modules.capacidad import ocupacion, verificar
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_archivo, error_interno
from modules.filtro_fechas import rango_listado
from modules.inventario import crear_inventario
from modules.omc import _borrar_filas_en_cero
from modules.sql_dialect import in_clause_sql

vlm_consultas_bp = Blueprint('vlm_consultas', __name__)

ACCION_MOVER = 'MOVIMIENTO_VLM'
ACCION_MIGRACION = 'MIGRACION_VLM'
MODOS_MOVER = ('caja', 'unidades')
MAX_MOVIMIENTOS = 500
COLUMNAS_MIGRACION = ('bandeja', 'compartimento', 'material', 'lote', 'vencimiento', 'tipo_stock', 'cantidad', 'indicador')
TIPOS_STOCK = ('Libre Venta', 'Calidad', 'Bloqueado')


def _dec(valor):
    try:
        return Decimal(str(valor if valor is not None else 0))
    except InvalidOperation:
        return Decimal(0)


def _texto(valor):
    return f'{_dec(valor).normalize():f}'


# ── Equipo y compartimentos ───────────────────────────────────────────────

def equipo(cursor, tenant_id, codigo):
    """{codigo, nombre, config (fila de vlm_equipos o None)} o DatoInvalido si no existe."""
    codigo = str(codigo or '').strip().upper()
    config = vlm.configuraciones(cursor, tenant_id).get(codigo)
    if not config and codigo not in vlm.compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=False):
        raise DatoInvalido(f'El equipo {codigo} no existe.')
    return {'codigo': codigo, 'nombre': (config or {}).get('nombre') or '', 'config': config}


def compartimentos(cursor, tenant_id, codigo, bandeja=None):
    """Compartimentos activos del equipo (opcional: de una bandeja), en orden de bandeja y compartimento."""
    cursor.execute(f"""
        SELECT u.id, u.codigo, u.estante, u.posicion, u.indicador, u.orden_picking,
               u.capacidad_maxima, u.peso_maximo, u.volumen_maximo
        FROM ubicaciones u {vlm._JOIN_COMPARTIMENTO}
        WHERE {vlm._ES_COMPARTIMENTO} AND u.pasillo = %s AND (%s IS NULL OR u.tenant_id = %s)
        ORDER BY u.orden_picking, u.codigo
    """, (codigo, tenant_id, tenant_id))
    filas = []
    for f in cursor.fetchall():
        numero = vlm.numero_bandeja(f['estante'])
        if bandeja and numero != bandeja:
            continue
        filas.append({**f, 'bandeja': numero, 'numero_compartimento': vlm.numero_bandeja(f['posicion'])})
    return filas


def _ids(comps):
    return [c['id'] for c in comps]


# ── Consultas ─────────────────────────────────────────────────────────────

def ocupacion_por_bandeja(cursor, tenant_id, comps):
    """[{bandeja, compartimentos, ocupados, libres, unidades, capacidad, porcentaje}] por bandeja."""
    usados = ocupacion(cursor, tenant_id, _ids(comps)) if comps else {}
    bandejas = OrderedDict()
    for c in sorted(comps, key=lambda c: (c['bandeja'] or 0, c['codigo'])):
        b = bandejas.setdefault(c['bandeja'], {'bandeja': c['bandeja'], 'compartimentos': 0, 'ocupados': 0,
                                               'unidades': Decimal(0), 'capacidad': Decimal(0)})
        unidades = _dec(usados.get(c['id'], {}).get('unidades'))
        b['compartimentos'] += 1
        b['ocupados'] += 1 if unidades > 0 else 0
        b['unidades'] += unidades
        b['capacidad'] += _dec(c['capacidad_maxima'])
    for b in bandejas.values():
        b['libres'] = b['compartimentos'] - b['ocupados']
        b['porcentaje'] = (int(b['unidades'] * 100 / b['capacidad']) if b['capacidad'] > 0
                           else int(b['ocupados'] * 100 / b['compartimentos']))
    return list(bandejas.values())


def contenido(cursor, tenant_id, comps):
    if not comps:
        return []
    cursor.execute(f"""
        SELECT sc.Ubicacion AS id_ubicacion, u.codigo AS ubicacion_codigo, u.estante, u.posicion, sc.Material AS id_material,
               m.codigo AS material_codigo, m.nombre AS material_nombre, sc.IDContenedor AS id_contenedor, sc.Lote AS lote,
               sc.TipoStock AS tipo_stock, sc.StockTotal AS total, sc.StockDisponible AS disponible,
               sc.StockSaliendo AS saliendo, sc.StockEntrando AS entrando, sc.FechaVencimiento AS vencimiento,
               sc.UltimoMovimiento AS ultimo_movimiento
        FROM stockcontable sc
        JOIN ubicaciones u ON u.id = sc.Ubicacion
        JOIN materiales m ON m.id = sc.Material
        WHERE sc.Ubicacion IN ({in_clause_sql(_ids(comps))}) AND (sc.StockTotal + sc.StockEntrando) > 0
          AND (%s IS NULL OR sc.tenant_id = %s)
        ORDER BY u.orden_picking, u.codigo, m.codigo, sc.IDContenedor
    """, (*_ids(comps), tenant_id, tenant_id))
    return cursor.fetchall()


def movimientos(cursor, tenant_id, comps, desde, hasta_exclusivo):
    if not comps:
        return []
    cursor.execute(f"""
        SELECT sm.fecha, sm.usuario, sm.accion, sm.documento, sm.detalle, sm.cantidad, sm.lote, sm.id_contenedor,
               u.codigo AS ubicacion_codigo, u.estante, m.codigo AS material_codigo, m.nombre AS material_nombre
        FROM stock_movimientos sm
        JOIN ubicaciones u ON u.id = sm.id_ubicacion
        LEFT JOIN materiales m ON m.id = sm.id_material
        WHERE sm.id_ubicacion IN ({in_clause_sql(_ids(comps))}) AND sm.fecha >= %s AND sm.fecha < %s
          AND (%s IS NULL OR sm.tenant_id = %s)
        ORDER BY sm.fecha DESC, sm.id DESC
        LIMIT {MAX_MOVIMIENTOS}
    """, (*_ids(comps), desde, hasta_exclusivo, tenant_id, tenant_id))
    return cursor.fetchall()


def rotacion(cursor, tenant_id, comps, dias, hoy=None):
    """Salidas por picking de cada material del equipo en los últimos `dias`, con clase ABC y cobertura.

    Devuelve (materiales, compartimentos con stock y sin movimiento en el período).
    """
    if not comps:
        return [], 0
    hoy = hoy or datetime.date.today()
    desde = hoy - datetime.timedelta(days=dias)
    ids = _ids(comps)
    cursor.execute(f"""
        SELECT m.id, m.codigo, m.nombre,
               COALESCE(SUM(CASE WHEN sm.accion = 'PICKING' AND sm.cantidad < 0 THEN 1 ELSE 0 END), 0) AS salidas,
               COALESCE(SUM(CASE WHEN sm.accion = 'PICKING' AND sm.cantidad < 0 THEN -sm.cantidad ELSE 0 END), 0) AS unidades,
               MAX(sm.fecha) AS ultimo
        FROM stock_movimientos sm JOIN materiales m ON m.id = sm.id_material
        WHERE sm.id_ubicacion IN ({in_clause_sql(ids)}) AND sm.fecha >= %s AND (%s IS NULL OR sm.tenant_id = %s)
        GROUP BY m.id, m.codigo, m.nombre
    """, (*ids, desde, tenant_id, tenant_id))
    por_material = {f['id']: dict(f) for f in cursor.fetchall()}
    cursor.execute(f"""
        SELECT sc.Material AS id, m.codigo, m.nombre, SUM(sc.StockTotal) AS stock, COUNT(DISTINCT sc.Ubicacion) AS compartimentos
        FROM stockcontable sc JOIN materiales m ON m.id = sc.Material
        WHERE sc.Ubicacion IN ({in_clause_sql(ids)}) AND sc.StockTotal > 0 AND (%s IS NULL OR sc.tenant_id = %s)
        GROUP BY sc.Material, m.codigo, m.nombre
    """, (*ids, tenant_id, tenant_id))
    for f in cursor.fetchall():
        fila = por_material.setdefault(f['id'], {'id': f['id'], 'codigo': f['codigo'], 'nombre': f['nombre'],
                                                 'salidas': 0, 'unidades': 0, 'ultimo': None})
        fila['stock'], fila['compartimentos'] = _dec(f['stock']), f['compartimentos']
    materiales = sorted(por_material.values(), key=lambda f: (-_dec(f['unidades']), f['codigo']))
    total = sum(_dec(f['unidades']) for f in materiales)
    acumulado = Decimal(0)
    for f in materiales:
        f['unidades'] = _dec(f['unidades'])
        f.setdefault('stock', Decimal(0))
        f.setdefault('compartimentos', 0)
        if f['unidades'] <= 0:
            f['clase'] = 'Sin salidas'
        else:
            # ABC por unidades: A hasta el 80 % acumulado, B hasta el 95 %, C el resto
            f['clase'] = 'A' if acumulado < total * Decimal('0.8') else ('B' if acumulado < total * Decimal('0.95') else 'C')
            acumulado += f['unidades']
        diario = f['unidades'] / dias if dias else 0
        f['cobertura'] = int(f['stock'] / diario) if diario else None
    cursor.execute(f"""
        SELECT COUNT(DISTINCT sc.Ubicacion) AS n FROM stockcontable sc
        WHERE sc.Ubicacion IN ({in_clause_sql(ids)}) AND sc.StockTotal > 0 AND (%s IS NULL OR sc.tenant_id = %s)
          AND NOT EXISTS (SELECT 1 FROM stock_movimientos sm WHERE sm.id_ubicacion = sc.Ubicacion AND sm.fecha >= %s)
    """, (*ids, tenant_id, tenant_id, desde))
    return materiales, cursor.fetchone()['n']


# ── Mover dentro del equipo ───────────────────────────────────────────────

def mover(cursor, conn, tenant_id, codigo, datos, usuario, ahora):
    """Mueve stock entre compartimentos del equipo. Devuelve el texto del resultado. No hace commit.

    `datos`: id_ubicacion (origen), id_contenedor, id_material (para `unidades`), id_destino, modo
    ('caja' | 'unidades'), cantidad (para `unidades`).
    """
    comps = {c['id']: c for c in compartimentos(cursor, tenant_id, codigo)}
    try:
        origen, destino = int(datos.get('id_ubicacion') or 0), int(datos.get('id_destino') or 0)
    except (TypeError, ValueError):
        origen = destino = 0
    if origen not in comps or destino not in comps:
        raise DatoInvalido(f'El origen y el destino tienen que ser compartimentos del {codigo}.')
    if origen == destino:
        raise DatoInvalido('Elegí un compartimento destino distinto del origen.')
    modo = str(datos.get('modo') or '')
    if modo not in MODOS_MOVER:
        raise DatoInvalido('Elegí si se mueve la caja entera o unidades.')
    contenedor = str(datos.get('id_contenedor') or '').strip()
    o, d = comps[origen]['codigo'], comps[destino]['codigo']

    if modo == 'caja':
        cursor.execute("""SELECT * FROM stockcontable WHERE Ubicacion = %s AND IDContenedor = %s
                            AND (%s IS NULL OR tenant_id = %s) ORDER BY ID FOR UPDATE""",
                       (origen, contenedor, tenant_id, tenant_id))
        filas = cursor.fetchall()
        if not filas:
            raise DatoInvalido(f'El contenedor {contenedor} ya no está en {o}.')
        if any(_dec(f['StockSaliendo']) or _dec(f['StockEntrando']) for f in filas):
            raise DatoInvalido(f'El contenedor {contenedor} tiene stock reservado o entrando: terminá esa operación primero.')
        if contenedor == vlm.contenedor_compartimento(origen):
            raise DatoInvalido(f'{contenedor} es el contenedor del compartimento: mové unidades.')
        verificar(cursor, destino, [{'Material': f['Material'], 'cantidad': f['StockTotal']} for f in filas], tenant_id)
        cursor.execute("""UPDATE stockcontable SET Ubicacion = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s
                          WHERE Ubicacion = %s AND IDContenedor = %s AND (%s IS NULL OR tenant_id = %s)""",
                       (destino, ahora, usuario, origen, contenedor, tenant_id, tenant_id))
        for f in filas:
            for id_ubicacion, signo, detalle in ((origen, -1, f'Caja {contenedor} a {d}'), (destino, 1, f'Caja {contenedor} desde {o}')):
                registrar_movimiento(conn, tenant_id=tenant_id, accion=ACCION_MOVER, usuario=usuario, modulo='vlm',
                                     id_ubicacion=id_ubicacion, id_material=f['Material'], id_contenedor=contenedor,
                                     lote=f['Lote'], tipo_stock=f['TipoStock'], cantidad=signo * _dec(f['StockTotal']),
                                     fecha=ahora, detalle=detalle)
        return f'Caja {contenedor} movida de {o} a {d}.'

    try:
        material = int(datos.get('id_material') or 0)
    except (TypeError, ValueError):
        material = 0
    cantidad = _dec(str(datos.get('cantidad') or '').replace(',', '.'))
    if cantidad <= 0:
        raise DatoInvalido('Indicá la cantidad a mover.')
    destino_cont = vlm.contenedor_compartimento(destino)
    # Bloqueo por (ubicación, material, contenedor) en orden de ubicación
    claves = sorted([(origen, contenedor), (destino, destino_cont)])
    filas = {}
    for ubicacion, cont in claves:
        cursor.execute("""SELECT * FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                            AND (%s IS NULL OR tenant_id = %s) FOR UPDATE""", (ubicacion, material, cont, tenant_id, tenant_id))
        filas[ubicacion] = cursor.fetchone()
    fila = filas[origen]
    if not fila:
        raise DatoInvalido(f'El contenedor {contenedor} ya no tiene ese material en {o}.')
    if cantidad > _dec(fila['StockDisponible']):
        raise DatoInvalido(f"Hay {_texto(fila['StockDisponible'])} disponible en {contenedor}: no se pueden mover {_texto(cantidad)}.")
    previo = filas[destino]
    if previo and _dec(previo['StockTotal']) + _dec(previo['StockEntrando']) > 0 and (
            str(previo['Lote']).upper() != str(fila['Lote']).upper() or previo['TipoStock'] != fila['TipoStock']):
        raise DatoInvalido(f"{d} ya tiene este material con el lote {previo['Lote']} ({previo['TipoStock']}): "
                           f"mové la caja entera o elegí otro compartimento.")
    verificar(cursor, destino, [{'Material': material, 'cantidad': cantidad}], tenant_id)
    cursor.execute("""UPDATE stockcontable SET StockTotal = StockTotal - %s, StockDisponible = StockDisponible - %s,
                          UltimaSalida = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s WHERE ID = %s""",
                   (cantidad, cantidad, ahora, ahora, usuario, fila['ID']))
    _borrar_filas_en_cero(cursor, contenedor, origen, tenant_id)
    if previo:
        cursor.execute("""UPDATE stockcontable SET StockTotal = StockTotal + %s, StockDisponible = StockDisponible + %s,
                              Lote = %s, TipoStock = %s, FechaVencimiento = %s, UltimaEntrada = %s, UltimoMovimiento = %s,
                              UsuarioUltimoMov = %s WHERE ID = %s""",
                       (cantidad, cantidad, fila['Lote'], fila['TipoStock'], fila['FechaVencimiento'], ahora, ahora, usuario,
                        previo['ID']))
    else:
        cursor.execute("""INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal,
                              StockDisponible, StockEntrando, StockSaliendo, UltimaEntrada, UltimoMovimiento,
                              FechaVencimiento, UsuarioUltimoMov, tenant_id)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, %s, %s, %s, %s, %s)""",
                       (destino, material, fila['Lote'], fila['TipoStock'], destino_cont, cantidad, cantidad, ahora, ahora,
                        fila['FechaVencimiento'], usuario, tenant_id))
    for id_ubicacion, cont, signo, detalle in ((origen, contenedor, -1, f'A {d} ({destino_cont})'),
                                               (destino, destino_cont, 1, f'Desde {o} ({contenedor})')):
        registrar_movimiento(conn, tenant_id=tenant_id, accion=ACCION_MOVER, usuario=usuario, modulo='vlm',
                             id_ubicacion=id_ubicacion, id_material=material, id_contenedor=cont, lote=fila['Lote'],
                             tipo_stock=fila['TipoStock'], cantidad=signo * cantidad, fecha=ahora, detalle=detalle)
    return f'{_texto(cantidad)} movido(s) de {o} a {d}.'


# ── Inventario del equipo ─────────────────────────────────────────────────

def crear_inventario_vlm(cursor, tenant_id, codigo, desde, hasta, id_material, usuario, ahora):
    """Inventario común de los compartimentos del equipo (bandejas desde-hasta, material). Devuelve (numero, id, posiciones)."""
    comps = compartimentos(cursor, tenant_id, codigo)
    if desde or hasta:
        desde, hasta = desde or 1, hasta or vlm.MAX_BANDEJAS
        if desde > hasta:
            raise DatoInvalido(f'La bandeja final ({hasta}) es menor que la inicial ({desde}).')
        comps = [c for c in comps if c['bandeja'] and desde <= c['bandeja'] <= hasta]
    if not comps:
        raise DatoInvalido('No hay compartimentos en ese rango de bandejas.')
    partes = [f'Equipo {codigo}']
    if desde:
        partes.append(f'bandejas {desde} a {hasta}')
    if id_material:
        cursor.execute("SELECT codigo FROM materiales WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                       (id_material, tenant_id, tenant_id))
        mat = cursor.fetchone()
        if not mat:
            raise DatoInvalido('El material no existe.')
        partes.append(f"material {mat['codigo']}")
    creado = crear_inventario(cursor, tenant_id, usuario, descripcion=' · '.join(partes), ubicaciones=_ids(comps),
                              material=id_material or None)
    if not creado:
        raise DatoInvalido('No hay stock para contar con ese alcance.')
    numero, id_inventario, posiciones = creado
    cursor.execute("""INSERT INTO vlm_inventarios (id_inventario, numero, equipo, estado, usuario_creacion, fecha_creacion, tenant_id)
                      VALUES (%s, %s, %s, 'Pendiente', %s, %s, %s)""", (id_inventario, numero, codigo, usuario, ahora, tenant_id))
    return numero, cursor.lastrowid, posiciones


def inventario_vlm(cursor, id_vlm_inventario, tenant_id):
    """(cabecera con el estado del inventario, OrderedDict bandeja -> líneas) o (None, None)."""
    cursor.execute("""SELECT v.*, ic.estado AS estado_inventario, ic.descripcion, ic.id AS id_inventario
                      FROM vlm_inventarios v JOIN inventarios_cabecera ic ON ic.id = v.id_inventario
                      WHERE v.id_vlm_inventario = %s AND (%s IS NULL OR v.tenant_id = %s)""",
                   (id_vlm_inventario, tenant_id, tenant_id))
    cabecera = cursor.fetchone()
    if not cabecera:
        return None, None
    cursor.execute("""
        SELECT d.*, u.codigo AS ubicacion_codigo, u.estante, u.posicion AS compartimento, m.codigo AS material_codigo,
               m.nombre AS material_nombre
        FROM inventarios_detalle d
        JOIN ubicaciones u ON u.id = d.id_ubicacion
        JOIN materiales m ON m.id = d.id_material
        WHERE d.id_inventario = %s
        ORDER BY u.orden_picking, u.codigo, d.id
    """, (cabecera['id_inventario'],))
    bandejas = OrderedDict()
    for f in cursor.fetchall():
        bandejas.setdefault(f['estante'] or '—', []).append(f)
    return cabecera, bandejas


# ── Migración desde VICS ──────────────────────────────────────────────────

def _fecha(valor):
    texto = str(valor or '').strip()
    if not texto:
        return None
    if isinstance(valor, (datetime.date, datetime.datetime)):
        return valor if isinstance(valor, datetime.date) and not isinstance(valor, datetime.datetime) else valor.date()
    for formato in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise DatoInvalido(f'vencimiento "{texto}" inválido (usá AAAA-MM-DD o DD/MM/AAAA)')


def _entero(valor, rotulo):
    texto = str(valor if valor is not None else '').strip()
    try:
        numero = int(Decimal(texto.replace(',', '.')))
    except (InvalidOperation, ValueError):
        raise DatoInvalido(f'{rotulo} "{texto}" inválido') from None
    return numero


def migrar(cursor, conn, tenant_id, codigo, filas, usuario, ahora, aplicar=False):
    """Revisa (y con `aplicar`, importa) el stock inicial y los LED del equipo. Todo o nada; no hace commit.

    Devuelve {'filas', 'stock', 'leds', 'unidades', 'errores': [(fila, motivo)]}. Si hay errores no aplica nada.
    """
    datos_equipo = equipo(cursor, tenant_id, codigo)
    indicador_max = int((datos_equipo['config'] or {}).get('indicador_max') or 999)
    por_posicion = {(c['bandeja'], c['numero_compartimento']): c for c in compartimentos(cursor, tenant_id, codigo)}
    cursor.execute("SELECT id, codigo FROM materiales WHERE (%s IS NULL OR tenant_id = %s)", (tenant_id, tenant_id))
    materiales = {str(f['codigo']).strip().upper(): f['id'] for f in cursor.fetchall()}
    errores, stock, leds = [], {}, {}
    for n, fila in enumerate(filas, start=2):                  # la fila 1 es el encabezado
        try:
            bandeja = _entero(fila.get('bandeja'), 'bandeja')
            numero = _entero(fila.get('compartimento'), 'compartimento')
            comp = por_posicion.get((bandeja, numero))
            if not comp:
                raise DatoInvalido(f'el {codigo} no tiene la bandeja {bandeja} compartimento {numero}')
            texto_led = str(fila.get('indicador') or '').strip()
            if texto_led:
                led = _entero(texto_led, 'indicador')
                if not 1 <= led <= indicador_max:
                    raise DatoInvalido(f'indicador {led} fuera de rango (1 a {indicador_max})')
                if leds.get(comp['id'], led) != led:
                    raise DatoInvalido(f"{comp['codigo']} tiene dos indicadores distintos")
                leds[comp['id']] = led
            texto_cant = str(fila.get('cantidad') or '').strip()
            cantidad = _dec(texto_cant.replace(',', '.')) if texto_cant else Decimal(0)
            if cantidad < 0:
                raise DatoInvalido('cantidad negativa')
            if cantidad == 0:
                continue                                       # solo el LED
            material = materiales.get(str(fila.get('material') or '').strip().upper())
            if not material:
                raise DatoInvalido(f"el material \"{fila.get('material') or ''}\" no existe")
            lote = str(fila.get('lote') or '').strip().upper() or 'UNICO'
            tipo = str(fila.get('tipo_stock') or '').strip() or 'Libre Venta'
            tipo = next((t for t in TIPOS_STOCK if t.lower() == tipo.lower()), None)
            if not tipo:
                raise DatoInvalido(f"tipo de stock \"{fila.get('tipo_stock')}\" inválido ({', '.join(TIPOS_STOCK)})")
            vencimiento = _fecha(fila.get('vencimiento'))
            clave = (comp['id'], material)
            anterior = stock.get(clave)
            if anterior and (anterior['lote'], anterior['tipo']) != (lote, tipo):
                raise DatoInvalido(f"{comp['codigo']} ya tiene ese material con otro lote o tipo de stock en el archivo")
            if anterior:
                anterior['cantidad'] += cantidad
            else:
                stock[clave] = {'comp': comp, 'material': material, 'lote': lote, 'tipo': tipo,
                                'vencimiento': vencimiento, 'cantidad': cantidad}
        except DatoInvalido as e:
            errores.append((n, str(e)))
    ids_con_stock = sorted({c['comp']['id'] for c in stock.values()})
    if ids_con_stock:
        cursor.execute(f"""SELECT DISTINCT u.codigo FROM stockcontable sc JOIN ubicaciones u ON u.id = sc.Ubicacion
                           WHERE sc.Ubicacion IN ({in_clause_sql(ids_con_stock)}) AND (sc.StockTotal + sc.StockEntrando) > 0
                           ORDER BY u.codigo {'FOR UPDATE' if aplicar else ''}""", ids_con_stock)
        for f in cursor.fetchall():
            errores.append((0, f"{f['codigo']} ya tiene stock: la migración se hace sobre compartimentos vacíos"))
    resultado = {'filas': len(filas), 'stock': len(stock), 'leds': len(leds),
                 'unidades': sum((s['cantidad'] for s in stock.values()), Decimal(0)), 'errores': errores}
    if errores or not aplicar:
        return resultado
    for id_ubicacion, led in leds.items():
        cursor.execute("UPDATE ubicaciones SET indicador = %s WHERE id = %s", (led, id_ubicacion))
    for s in stock.values():
        contenedor = vlm.contenedor_compartimento(s['comp']['id'])
        cursor.execute("""DELETE FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                            AND StockTotal = 0 AND StockEntrando = 0""", (s['comp']['id'], s['material'], contenedor))
        cursor.execute("""INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal,
                              StockDisponible, StockEntrando, StockSaliendo, UltimaEntrada, UltimoMovimiento,
                              FechaVencimiento, UsuarioUltimoMov, tenant_id)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, %s, %s, %s, %s, %s)""",
                       (s['comp']['id'], s['material'], s['lote'], s['tipo'], contenedor, s['cantidad'], s['cantidad'],
                        ahora, ahora, s['vencimiento'], usuario, tenant_id))
        registrar_movimiento(conn, tenant_id=tenant_id, accion=ACCION_MIGRACION, usuario=usuario, modulo='vlm',
                             id_ubicacion=s['comp']['id'], id_material=s['material'], id_contenedor=contenedor,
                             lote=s['lote'], tipo_stock=s['tipo'], cantidad=s['cantidad'], fecha=ahora,
                             detalle='Stock inicial migrado de VICS')
    return resultado


# ── Puesta en marcha ──────────────────────────────────────────────────────

def puesta_en_marcha(cursor, tenant_id, codigo):
    """[(estado 'ok' | 'aviso' | 'falta', título, detalle)] de lo necesario para operar el equipo."""
    datos = equipo(cursor, tenant_id, codigo)
    config = datos['config']
    comps = compartimentos(cursor, tenant_id, codigo)
    pasos = []
    if not config:
        pasos.append(('falta', 'Configurar el equipo', 'Cargalo en VLM / Carruseles (bocas, estaciones, indicador y conexión).'))
    elif not config['activo']:
        pasos.append(('falta', 'Equipo activo', 'Está inactivo: no recibe guardados ni pickings.'))
    else:
        pasos.append(('ok', 'Equipo configurado', f"{config['nombre']} · {config['bocas']} boca(s)."))
    pasos.append(('ok' if comps else 'falta', 'Compartimentos',
                  f"{len(comps)} compartimento(s) en {len({c['bandeja'] for c in comps})} bandeja(s)." if comps
                  else 'Generalos desde VLM / Carruseles.'))
    if config and config['protocolo'] == 'modbus_tcp':
        conexion = vlm_operaciones.conexion(cursor, config)
        pasos.append(('ok' if conexion['conectado'] else 'falta', 'Conexión con el PLC',
                      f"{config['host']}:{config['puerto'] or 502} · {conexion['texto']}."
                      + ('' if conexion['vivo'] else ' Instalá y arrancá el servicio TaurusVLM (instalar_servicios.bat) '
                                                      'y detené VICS: el PLC admite un solo cliente.')))
        cursor.execute("""SELECT COUNT(*) AS n FROM vlm_comandos WHERE id_equipo = %s AND estado = 'error'
                            AND fecha_creacion >= %s""", (config['id'], datetime.datetime.now() - datetime.timedelta(days=1)))
        errores = cursor.fetchone()['n']
        pasos.append(('aviso' if errores else 'ok', 'Órdenes al equipo (últimas 24 h)',
                      f'{errores} orden(es) en error: revisalas en la consola.' if errores else 'Sin órdenes en error.'))
    else:
        pasos.append(('aviso', 'Conexión con el PLC', 'Manual: el equipo se opera desde su propia consola.'))
    if config and config['indicador'] != 'ninguno' and comps:
        con_led = sum(1 for c in comps if c['indicador'])
        pasos.append(('ok' if con_led == len(comps) else 'aviso', 'LED de cada compartimento',
                      f'{con_led} de {len(comps)} compartimento(s) con LED: asignalos desde la consola o en la migración.'))
    if comps:
        cursor.execute(f"""SELECT COUNT(DISTINCT Ubicacion) AS n FROM stockcontable
                           WHERE Ubicacion IN ({in_clause_sql(_ids(comps))}) AND StockTotal > 0""", _ids(comps))
        con_stock = cursor.fetchone()['n']
        pasos.append(('ok' if con_stock else 'aviso', 'Stock inicial',
                      f'{con_stock} compartimento(s) con stock.' if con_stock
                      else 'Ningún compartimento tiene stock: cargalo con la migración desde VICS.'))
    abiertos = []
    for tabla, nombre in (('vlm_guardados', 'guardado(s)'), ('vlm_pickings', 'picking(s)'), ('vlm_inventarios', 'inventario(s)')):
        cursor.execute(f"SELECT COUNT(*) AS n FROM {tabla} WHERE equipo = %s AND estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)",
                       (codigo, tenant_id, tenant_id))
        n = cursor.fetchone()['n']
        if n:
            abiertos.append(f'{n} {nombre}')
    pasos.append(('aviso' if abiertos else 'ok', 'Operaciones abiertas',
                  ', '.join(abiertos) + ' pendiente(s).' if abiertos else 'Ninguna.'))
    return pasos


# ── Rutas ─────────────────────────────────────────────────────────────────

def _bandeja_arg(valor):
    try:
        numero = int(valor or 0)
    except (TypeError, ValueError):
        numero = 0
    return numero or None


@vlm_consultas_bp.route('/vlm/consultas/<codigo>')
def consultas(codigo):
    tenant_id = get_tenant_filter()
    pestana = request.args.get('tab') or 'ocupacion'
    bandeja = _bandeja_arg(request.args.get('bandeja'))
    try:
        dias = max(1, min(int(request.args.get('dias') or 90), 730))
    except ValueError:
        dias = 90
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            try:
                datos = equipo(cursor, tenant_id, codigo)
            except DatoInvalido as e:
                flash(str(e), 'warning')
                return redirect(url_for('vlm_equipos.listar'))
            todos = compartimentos(cursor, tenant_id, datos['codigo'])
            comps = [c for c in todos if not bandeja or c['bandeja'] == bandeja]
            contexto = {'equipo': datos, 'pestana': pestana, 'bandeja': bandeja, 'dias': dias,
                        'bandejas': sorted({c['bandeja'] for c in todos if c['bandeja']}), 'destinos': todos}
            if pestana == 'contenido':
                contexto['contenido'] = contenido(cursor, tenant_id, comps)
            elif pestana == 'movimientos':
                rango = rango_listado(request.args, tenant_id)
                contexto['rango'] = rango
                contexto['movimientos'] = movimientos(cursor, tenant_id, comps, rango['desde'], rango['hasta_exclusivo'])
                contexto['limite'] = MAX_MOVIMIENTOS
            elif pestana == 'rotacion':
                contexto['materiales'], contexto['quietos'] = rotacion(cursor, tenant_id, comps, dias)
            else:
                contexto['pestana'] = 'ocupacion'
                contexto['ocupacion'] = ocupacion_por_bandeja(cursor, tenant_id, comps)
        return render_template('vlm_consultas.html', **contexto)
    finally:
        conn.close()


@vlm_consultas_bp.route('/vlm/mover/<codigo>', methods=['POST'])
def mover_ruta(codigo):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            datos = equipo(cursor, tenant_id, codigo)
            mensaje = mover(cursor, conn, tenant_id, datos['codigo'], request.form, session.get('nombre', 'sistema'),
                            datetime.datetime.now())
        conn.commit()
        flash(mensaje, 'success')
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo mover', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_consultas.consultas', codigo=str(codigo).upper(), tab='contenido',
                            bandeja=request.form.get('volver_bandeja') or None))


@vlm_consultas_bp.route('/vlm/inventario')
def inventarios():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT v.id_vlm_inventario, v.numero, v.equipo, v.estado, v.boca, v.usuario_creacion, v.fecha_creacion,
                       ic.estado AS estado_inventario, ic.descripcion,
                       (SELECT COUNT(*) FROM inventarios_detalle d WHERE d.id_inventario = v.id_inventario) AS lineas,
                       (SELECT COUNT(*) FROM inventarios_detalle d WHERE d.id_inventario = v.id_inventario
                          AND d.stock_contado IS NOT NULL) AS contadas
                FROM vlm_inventarios v JOIN inventarios_cabecera ic ON ic.id = v.id_inventario
                WHERE (%s IS NULL OR v.tenant_id = %s)
                ORDER BY v.estado = 'Pendiente' DESC, v.id_vlm_inventario DESC LIMIT 200
            """, (tenant_id, tenant_id))
            lista = cursor.fetchall()
            from modules.vlm_picking import equipos as equipos_con_compartimentos
            equipos = equipos_con_compartimentos(cursor, tenant_id)
            cursor.execute("""SELECT DISTINCT m.id, m.codigo, m.nombre FROM stockcontable sc
                              JOIN materiales m ON m.id = sc.Material
                              JOIN ubicaciones u ON u.id = sc.Ubicacion
                              JOIN tipos_almacenamiento ta ON ta.id = u.id_tipo_almacenamiento
                              WHERE ta.automatizado = 1 AND sc.StockTotal > 0 AND (%s IS NULL OR sc.tenant_id = %s)
                              ORDER BY m.codigo LIMIT 2000""", (tenant_id, tenant_id))
            materiales = cursor.fetchall()
        return render_template('vlm_inventario.html', inventarios=lista, equipos=equipos, materiales=materiales,
                               equipo_elegido=str(request.args.get('equipo') or '').upper())
    finally:
        conn.close()


@vlm_consultas_bp.route('/vlm/inventario/crear', methods=['POST'])
def crear_inventario_ruta():
    tenant_id = get_tenant_filter()
    f = request.form
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            datos = equipo(cursor, tenant_id, f.get('equipo'))
            numero, id_vlm, posiciones = crear_inventario_vlm(
                cursor, tenant_id, datos['codigo'], _bandeja_arg(f.get('bandeja_desde')), _bandeja_arg(f.get('bandeja_hasta')),
                _bandeja_arg(f.get('id_material')), session.get('nombre', 'sistema'), datetime.datetime.now())
        conn.commit()
        flash(f'Inventario {numero} creado: {posiciones} posición(es) para contar.', 'success')
        return redirect(url_for('vlm_consultas.inventario_ver', id_vlm_inventario=id_vlm))
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo crear el inventario', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_consultas.inventarios'))


@vlm_consultas_bp.route('/vlm/inventario/ver/<int:id_vlm_inventario>')
def inventario_ver(id_vlm_inventario):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cabecera, bandejas = inventario_vlm(cursor, id_vlm_inventario, tenant_id)
            if not cabecera:
                flash('El inventario no existe.', 'warning')
                return redirect(url_for('vlm_consultas.inventarios'))
            config = vlm_operaciones.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            con_plc = (vlm_operaciones.estado_pantalla(cursor, 'inventario', cabecera, config,
                                                       vlm_operaciones.conexion(cursor, config)) if config else None)
        return render_template('vlm_inventario_ver.html', inv=cabecera, bandejas=bandejas, equipo=config, con_plc=con_plc)
    finally:
        conn.close()


@vlm_consultas_bp.route('/vlm/inventario/ver/<int:id_vlm_inventario>/estado')
def inventario_estado(id_vlm_inventario):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM vlm_inventarios WHERE id_vlm_inventario = %s AND (%s IS NULL OR tenant_id = %s)",
                           (id_vlm_inventario, tenant_id, tenant_id))
            cabecera = cursor.fetchone()
            if not cabecera:
                return jsonify({'ok': False, 'msg': 'El inventario no existe.'}), 404
            config = vlm_operaciones.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            conexion = vlm_operaciones.conexion(cursor, config) if config else None
            return jsonify({'ok': True, **vlm_operaciones.estado_pantalla(cursor, 'inventario', cabecera, config, conexion)})
    finally:
        conn.close()


@vlm_consultas_bp.route('/vlm/inventario/equipo/<int:id_vlm_inventario>', methods=['POST'])
def inventario_equipo(id_vlm_inventario):
    d = request.get_json(silent=True) or {}
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            if d.get('accion') == 'dejar':
                vlm_operaciones.dejar(cursor, 'inventario', id_vlm_inventario, tenant_id)
            else:
                vlm_operaciones.iniciar(cursor, 'inventario', id_vlm_inventario, tenant_id, d.get('boca'), None,
                                        session.get('nombre', 'sistema'))
        conn.commit()
        return jsonify({'ok': True})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': str(e)})
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': error_interno('No se pudo cambiar el uso del equipo', e)})
    finally:
        conn.close()


@vlm_consultas_bp.route('/vlm/migracion/<codigo>', methods=['GET', 'POST'])
def migracion(codigo):
    tenant_id = get_tenant_filter()
    resultado = None
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            try:
                datos = equipo(cursor, tenant_id, codigo)
            except DatoInvalido as e:
                flash(str(e), 'warning')
                return redirect(url_for('vlm_equipos.listar'))
            if request.method == 'POST':
                aplicar = request.form.get('accion') == 'importar'
                archivo = request.files.get('archivo')
                try:
                    if not archivo or not archivo.filename:
                        raise DatoInvalido('Elegí el archivo exportado de VICS.')
                    try:
                        filas = parse_file(archivo)
                    except Exception as e:
                        raise DatoInvalido(error_archivo(e)) from None
                    if not filas:
                        raise DatoInvalido('El archivo no tiene filas.')
                    faltan = [c for c in ('bandeja', 'compartimento') if c not in filas[0]]
                    if faltan:
                        raise DatoInvalido(f"Faltan columnas: {', '.join(faltan)}. Columnas: {', '.join(COLUMNAS_MIGRACION)}.")
                    resultado = migrar(cursor, conn, tenant_id, datos['codigo'], filas, session.get('nombre', 'sistema'),
                                       datetime.datetime.now(), aplicar=aplicar)
                    if aplicar and not resultado['errores']:
                        conn.commit()
                        flash(f"Migración aplicada: {resultado['stock']} posición(es) de stock "
                              f"({_texto(resultado['unidades'])} u.) y {resultado['leds']} LED.", 'success')
                        return redirect(url_for('vlm_consultas.migracion', codigo=datos['codigo']))
                    conn.rollback()
                    resultado['aplicar'] = aplicar
                except DatoInvalido as e:
                    conn.rollback()
                    flash(str(e), 'danger')
                except Exception as e:
                    conn.rollback()
                    flash(error_interno('No se pudo procesar la migración', e), 'danger')
            pasos = puesta_en_marcha(cursor, tenant_id, datos['codigo'])
        return render_template('vlm_migracion.html', equipo=datos, pasos=pasos, resultado=resultado,
                               columnas=COLUMNAS_MIGRACION)
    finally:
        conn.close()
