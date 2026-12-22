"""VLM fase 3: picking de pedidos desde un VLM o carrusel (menú Operaciones > Picking en VLM).

Se eligen el equipo y uno o más pedidos en Trabajo (multipedido): cada pedido va a un cajón (1..N, el
número de LED de destino de la estación) con su contenedor de salida, en el muelle del transporte del
pedido. Al crear el picking (`crear`), lo que falta preparar de cada renglón se busca en los
compartimentos del equipo con el método de picking del material (`pedidos.priorizar_picking`: FEFO,
FIFO, LIFO o libre; sin vencidos) y queda reservado (StockSaliendo). Los renglones del picking van en
orden de bandeja y compartimento, como en VICS: la unidad de avance es el renglón y la de movimiento,
la bandeja.

Tomar un renglón (`tomar`, a mano o con Validar en el equipo) saca lo tomado del compartimento y lo
lleva al contenedor de salida del pedido en el muelle (`preparacion.entrar_al_muelle`: pedidos_picking
e historial PICKING, como la preparación común); lo que no se tomó vuelve a estar disponible. Cuando un
pedido no tiene más renglones por tomar y está completo, queda Preparado; si quedó incompleto, sigue
en Trabajo y se termina desde su preparación (otras ubicaciones o "terminar con faltantes"). Anular
el picking libera lo reservado que no se tomó.

Con el equipo conectado a su PLC, el controlador trae las bandejas, enciende el LED del compartimento
y el del cajón y toma el renglón en curso con Validar (modules/vlm_operaciones.py).
"""

from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from modules import vlm, vlm_operaciones
from modules.batch_utils import DatoInvalido
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_interno
from modules.numeracion import insertar_numerado
from modules.omc import _borrar_filas_en_cero
from modules.pedidos import priorizar_picking
from modules.preparacion import (
    CONTENEDOR_MAX,
    _cantidad,
    _contenedor_sugerido,
    _pedido,
    _registrado,
    _renglones,
    _texto_cantidad,
    entrar_al_muelle,
    muelle_del_pedido,
)
from modules.sql_dialect import in_clause_sql

vlm_picking_bp = Blueprint('vlm_picking', __name__)

MAX_PEDIDOS = 32            # cajones por picking


def _clave(id_material, tipo_stock):
    return (int(id_material), str(tipo_stock or 'Libre Venta').strip().lower())


# ── Crear ─────────────────────────────────────────────────────────────────

def equipos(cursor, tenant_id):
    """[{equipo, nombre, ...}] de los VLM / carruseles con compartimentos, salvo los configurados como inactivos."""
    config = vlm.configuraciones(cursor, tenant_id)
    resultado = []
    for codigo, f in vlm.compartimentos_por_equipo(cursor, tenant_id, solo_con_entrada=False).items():
        equipo = config.get(codigo)
        if equipo and not equipo['activo']:
            continue
        resultado.append({**f, 'equipo': codigo, 'nombre': equipo['nombre'] if equipo else ''})
    return resultado


def pedidos_disponibles(cursor, tenant_id):
    """Pedidos en Trabajo que se pueden sumar a un picking: sin renglones por tomar en otro."""
    cursor.execute("""
        SELECT p.id_pedido, p.nro_pedido, p.fecha_pedido, c.razonsocial AS cliente_nombre,
               t.razonsocial AS transporte_nombre,
               (SELECT COUNT(*) FROM pedidos_detalle d WHERE d.id_pedido = p.id_pedido
                  AND d.cantidad > COALESCE(d.Cantidad_preparada, 0)) AS renglones_pendientes
        FROM pedidos_cabecera p
        JOIN clientes c ON c.id_cliente = p.id_cliente
        LEFT JOIN transportes t ON t.id_transporte = p.id_transporte
        WHERE p.estado = 'Trabajo' AND (%s IS NULL OR p.tenant_id = %s)
          AND NOT EXISTS (SELECT 1 FROM vlm_pickings_detalle v WHERE v.id_pedido = p.id_pedido AND v.estado = 'Pendiente')
        ORDER BY p.fecha_pedido, p.id_pedido
    """, (tenant_id, tenant_id))
    return [p for p in cursor.fetchall() if p['renglones_pendientes']]


def _stock_del_equipo(cursor, tenant_id, equipo, materiales):
    """Stock disponible en los compartimentos del equipo, bloqueado, con su prioridad de picking."""
    cursor.execute(f"""
        SELECT sc.ID AS id_stock, sc.Ubicacion AS id_ubicacion, u.codigo AS ubicacion_codigo, u.estante AS bandeja,
               u.orden_picking, sc.Material AS id_material, sc.IDContenedor AS id_contenedor, sc.Lote AS lote,
               sc.TipoStock AS tipo_stock, sc.StockDisponible AS stock_disponible,
               sc.FechaVencimiento AS fecha_vencimiento, sc.UltimaEntrada AS ultima_entrada, m.metodo_picking
        FROM stockcontable sc
        JOIN ubicaciones u ON u.id = sc.Ubicacion {vlm._JOIN_COMPARTIMENTO}
        JOIN materiales m  ON m.id = sc.Material
        WHERE {vlm._ES_COMPARTIMENTO} AND u.pasillo = %s AND sc.Material IN ({in_clause_sql(materiales)})
          AND sc.StockDisponible > 0 AND (%s IS NULL OR sc.tenant_id = %s)
        ORDER BY sc.ID
        FOR UPDATE
    """, (equipo, *materiales, tenant_id, tenant_id))
    filas = sorted((dict(f) for f in cursor.fetchall()),
                   key=lambda f: (f['orden_picking'] or 0, f['ubicacion_codigo'], f['id_contenedor']))
    filas, _ = priorizar_picking(filas, date.today())
    for f in filas:
        f['stock_disponible'] = Decimal(str(f['stock_disponible']))
    return filas


def crear(cursor, tenant_id, equipo, ids_pedidos, usuario, ahora):
    """Crea el picking y reserva el stock. Devuelve (numero, id_picking, pedidos sin stock en el equipo).

    No hace commit. Los pedidos van a los cajones en el orden en que se eligieron.
    """
    if equipo not in {e['equipo'] for e in equipos(cursor, tenant_id)}:
        raise DatoInvalido(f'El equipo {equipo} no existe, está inactivo o no tiene compartimentos.')
    orden = []
    for i in ids_pedidos:
        if i not in orden:
            orden.append(i)
    if not orden:
        raise DatoInvalido('Elegí al menos un pedido.')
    if len(orden) > MAX_PEDIDOS:
        raise DatoInvalido(f'Un picking lleva hasta {MAX_PEDIDOS} pedidos (uno por cajón).')

    # Orden de bloqueo: los pedidos por id, después el stock por ID
    pedidos = {}
    for id_pedido in sorted(orden):
        pedido = _pedido(cursor, id_pedido, tenant_id, bloquear=True)
        if not pedido:
            raise DatoInvalido('Uno de los pedidos ya no existe.')
        if pedido['estado'] != 'Trabajo':
            raise DatoInvalido(f"El pedido {pedido['nro_pedido']} está {pedido['estado']}: solo se preparan pedidos en Trabajo.")
        cursor.execute("""SELECT p.numero FROM vlm_pickings_detalle d JOIN vlm_pickings p ON p.id_picking = d.id_picking
                          WHERE d.id_pedido = %s AND d.estado = 'Pendiente' LIMIT 1""", (id_pedido,))
        otro = cursor.fetchone()
        if otro:
            raise DatoInvalido(f"El pedido {pedido['nro_pedido']} ya está en el picking {otro['numero']}.")
        muelle = muelle_del_pedido(cursor, pedido, tenant_id)
        if not muelle:
            raise DatoInvalido(f"El transporte del pedido {pedido['nro_pedido']} no tiene un muelle de salida activo: "
                               f"definilo en Transportes.")
        pedidos[id_pedido] = {'pedido': pedido, 'muelle': muelle,
                              'renglones': _renglones(cursor, id_pedido, tenant_id, bloquear=True)}
    materiales = sorted({r['id_material'] for p in pedidos.values() for r in p['renglones'] if r['pendiente'] > 0})
    stock = _stock_del_equipo(cursor, tenant_id, equipo, materiales) if materiales else []
    por_clave = {}
    for f in stock:
        por_clave.setdefault(_clave(f['id_material'], f['tipo_stock']), []).append(f)
    for lista in por_clave.values():
        lista.sort(key=lambda f: f['prioridad'])

    asignaciones = []                                     # (id_pedido, renglón, fila de stock, cantidad)
    for id_pedido in orden:
        for r in pedidos[id_pedido]['renglones']:
            falta = r['pendiente']
            for f in por_clave.get(_clave(r['id_material'], r['tipo_stock']), []):
                if falta <= 0:
                    break
                cantidad = min(falta, f['stock_disponible'])
                if cantidad <= 0:
                    continue
                f['stock_disponible'] -= cantidad
                falta -= cantidad
                asignaciones.append((id_pedido, r, f, cantidad))
    con_stock = [i for i in orden if any(a[0] == i for a in asignaciones)]
    sin_stock = [pedidos[i]['pedido']['nro_pedido'] for i in orden if i not in con_stock]
    if not con_stock:
        raise DatoInvalido(f'Ninguno de los pedidos tiene lo que le falta preparar en el equipo {equipo}.')

    numero, id_picking = insertar_numerado(cursor, 'picking_vlm', tenant_id, """
        INSERT INTO vlm_pickings (numero, equipo, estado, usuario_creacion, fecha_creacion, tenant_id)
        VALUES (%s, %s, 'Pendiente', %s, %s, %s)
    """, (equipo, usuario, ahora, tenant_id), anio=ahora.year)
    cajones, contenedores = {}, {}
    for cajon, id_pedido in enumerate(con_stock, start=1):
        datos = pedidos[id_pedido]
        contenedor = _contenedor_sugerido(cursor, datos['pedido'], _registrado(cursor, id_pedido, tenant_id), tenant_id)
        if not contenedor:
            raise DatoInvalido(f"No se encontró un contenedor de salida libre para el pedido {datos['pedido']['nro_pedido']}.")
        cajones[id_pedido], contenedores[id_pedido] = cajon, contenedor
        cursor.execute("""INSERT INTO vlm_pickings_pedidos (id_picking, id_pedido, cajon, contenedor, tenant_id)
                          VALUES (%s, %s, %s, %s, %s)""", (id_picking, id_pedido, cajon, contenedor, tenant_id))

    # Un contenedor de salida lleva un lote de cada material: otro lote va a uno nuevo (contenedor + letra)
    lote_en = {}                                          # (contenedor, material) -> (lote, tipo)
    usados = set(contenedores.values())

    def destino_para(id_pedido, f):
        base = contenedores[id_pedido]
        candidatos = [base] + [base[:CONTENEDOR_MAX - 1] + letra for letra in 'ABCDEFGHJKLMNPQRSTUVWXYZ']
        for codigo in candidatos:
            ocupado = lote_en.get((codigo, f['id_material']))
            if ocupado == (f['lote'], f['tipo_stock']):
                return codigo
            if ocupado is None and (codigo == base or codigo in usados or not _contenedor_ocupado(cursor, codigo, tenant_id)):
                lote_en[(codigo, f['id_material'])] = (f['lote'], f['tipo_stock'])
                usados.add(codigo)
                return codigo
        raise DatoInvalido('No quedan contenedores de salida libres para separar los lotes.')

    asignaciones.sort(key=lambda a: (a[2]['orden_picking'] or 0, a[2]['ubicacion_codigo'], cajones[a[0]]))
    for id_pedido, r, f, cantidad in asignaciones:
        cursor.execute("""UPDATE stockcontable SET StockDisponible = StockDisponible - %s, StockSaliendo = StockSaliendo + %s,
                              UltimoMovimiento = %s, UsuarioUltimoMov = %s WHERE ID = %s""",
                       (cantidad, cantidad, ahora, usuario, f['id_stock']))
        cursor.execute("""
            INSERT INTO vlm_pickings_detalle
                (id_picking, id_pedido, id_detalle_pedido, cajon, bandeja, id_ubicacion, id_material, lote, tipo_stock,
                 id_contenedor, contenedor_destino, cantidad, estado, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pendiente', %s)
        """, (id_picking, id_pedido, r['id_detalle'], cajones[id_pedido], f['bandeja'], f['id_ubicacion'],
              f['id_material'], f['lote'], f['tipo_stock'], f['id_contenedor'], destino_para(id_pedido, f),
              cantidad, tenant_id))
    return numero, id_picking, sin_stock


def _contenedor_ocupado(cursor, codigo, tenant_id):
    cursor.execute("SELECT 1 AS hay FROM stockcontable WHERE IDContenedor = %s AND (%s IS NULL OR tenant_id = %s) LIMIT 1",
                   (codigo, tenant_id, tenant_id))
    return cursor.fetchone() is not None


# ── Tomar ─────────────────────────────────────────────────────────────────

def tomar(cursor, conn, id_detalle, cantidad, tenant_id, usuario, ahora):
    """Registra lo tomado de un renglón (None = todo lo reservado). Devuelve el estado. No hace commit."""
    cursor.execute("""SELECT d.id_pedido FROM vlm_pickings_detalle d WHERE d.id = %s AND (%s IS NULL OR d.tenant_id = %s)""",
                   (id_detalle, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if not fila:
        raise DatoInvalido('El renglón del picking no existe.')
    # Orden de bloqueo: el pedido primero (como la preparación), después el renglón y el stock
    pedido = _pedido(cursor, fila['id_pedido'], tenant_id, bloquear=True)
    cursor.execute("""
        SELECT d.*, p.numero, p.estado AS estado_picking, m.codigo AS material_codigo
        FROM vlm_pickings_detalle d
        JOIN vlm_pickings p ON p.id_picking = d.id_picking
        JOIN materiales m ON m.id = d.id_material
        WHERE d.id = %s FOR UPDATE
    """, (id_detalle,))
    renglon = cursor.fetchone()
    if renglon['estado'] != 'Pendiente' or renglon['estado_picking'] != 'Pendiente':
        raise DatoInvalido('Ese renglón ya se tomó (lo confirmó otro usuario) o el picking se anuló.')
    if pedido['estado'] != 'Trabajo':
        raise DatoInvalido(f"El pedido {pedido['nro_pedido']} está {pedido['estado']}: no se puede tomar para él.")
    reservado = Decimal(str(renglon['cantidad']))
    cantidad = reservado if cantidad is None else _cantidad(cantidad)
    if cantidad > reservado:
        raise DatoInvalido(f'Se reservaron {_texto_cantidad(reservado)}: no se puede tomar más.')
    cursor.execute("""
        SELECT sc.*, %s AS material_codigo FROM stockcontable sc
        WHERE sc.Ubicacion = %s AND sc.Material = %s AND sc.IDContenedor = %s AND (%s IS NULL OR sc.tenant_id = %s)
        FOR UPDATE
    """, (renglon['material_codigo'], renglon['id_ubicacion'], renglon['id_material'], renglon['id_contenedor'],
          tenant_id, tenant_id))
    stock = cursor.fetchone()
    if not stock or Decimal(str(stock['StockSaliendo'] or 0)) < reservado:
        raise DatoInvalido(f"El contenedor {renglon['id_contenedor']} ya no tiene reservado lo del picking: "
                           f"anulá el picking y volvé a armarlo.")

    cursor.execute("""
        UPDATE stockcontable
        SET StockTotal = StockTotal - %s, StockSaliendo = StockSaliendo - %s, StockDisponible = StockDisponible + %s,
            UltimaSalida = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s
        WHERE ID = %s
    """, (cantidad, reservado, reservado - cantidad, ahora if cantidad else stock['UltimaSalida'], ahora, usuario,
          stock['ID']))
    _borrar_filas_en_cero(cursor, stock['IDContenedor'], stock['Ubicacion'], tenant_id)
    if cantidad > 0:
        muelle = muelle_del_pedido(cursor, pedido, tenant_id)
        if not muelle:
            raise DatoInvalido('El transporte del pedido no tiene un muelle de salida activo: definilo en Transportes.')
        entrar_al_muelle(conn, cursor, pedido, muelle, stock, cantidad, renglon['contenedor_destino'], usuario, ahora,
                         tenant_id)
        cursor.execute("UPDATE pedidos_detalle SET Cantidad_preparada = Cantidad_preparada + %s WHERE id_detalle = %s",
                       (cantidad, renglon['id_detalle_pedido']))
    cursor.execute("""UPDATE vlm_pickings_detalle SET estado = 'Tomado', cantidad_tomada = %s, usuario = %s, fecha = %s
                      WHERE id = %s""", (cantidad, usuario, ahora, id_detalle))

    # El pedido sin más renglones por tomar y completo queda Preparado
    preparado = False
    cursor.execute("SELECT COUNT(*) AS n FROM vlm_pickings_detalle WHERE id_pedido = %s AND estado = 'Pendiente'",
                   (pedido['id_pedido'],))
    if not cursor.fetchone()['n']:
        cursor.execute("""SELECT COUNT(*) AS n FROM pedidos_detalle
                          WHERE id_pedido = %s AND cantidad > COALESCE(Cantidad_preparada, 0)""", (pedido['id_pedido'],))
        if not cursor.fetchone()['n']:
            cursor.execute("UPDATE pedidos_cabecera SET estado = 'Preparado' WHERE id_pedido = %s AND estado = 'Trabajo'",
                           (pedido['id_pedido'],))
            preparado = True
    cursor.execute("SELECT COUNT(*) AS n FROM vlm_pickings_detalle WHERE id_picking = %s AND estado = 'Pendiente'",
                   (renglon['id_picking'],))
    pendientes = cursor.fetchone()['n']
    if not pendientes:
        cursor.execute("""UPDATE vlm_pickings SET estado = 'Terminado', usuario_fin = %s, fecha_fin = %s,
                              id_detalle_en_curso = NULL, estacion_en_curso = NULL
                          WHERE id_picking = %s AND estado = 'Pendiente'""", (usuario, ahora, renglon['id_picking']))
    return {'pendientes': pendientes, 'numero': renglon['numero'], 'pedido': pedido['nro_pedido'],
            'preparado': preparado, 'tomado': float(cantidad)}


def anular(cursor, id_picking, tenant_id, usuario, ahora):
    """Libera lo reservado de los renglones sin tomar y deja el picking Anulado. No hace commit."""
    cursor.execute("""SELECT * FROM vlm_pickings WHERE id_picking = %s AND (%s IS NULL OR tenant_id = %s) FOR UPDATE""",
                   (id_picking, tenant_id, tenant_id))
    picking = cursor.fetchone()
    if not picking:
        raise DatoInvalido('El picking no existe.')
    if picking['estado'] != 'Pendiente':
        raise DatoInvalido(f"El picking {picking['numero']} ya está {picking['estado']}.")
    cursor.execute("""SELECT * FROM vlm_pickings_detalle WHERE id_picking = %s AND estado = 'Pendiente'
                      ORDER BY id_ubicacion, id_material, id_contenedor FOR UPDATE""", (id_picking,))
    for r in cursor.fetchall():
        # MySQL aplica el SET en orden: StockDisponible se calcula con el StockSaliendo de antes
        cursor.execute("""UPDATE stockcontable SET StockDisponible = StockDisponible + LEAST(%s, StockSaliendo),
                              StockSaliendo = GREATEST(StockSaliendo - %s, 0), UltimoMovimiento = %s, UsuarioUltimoMov = %s
                          WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s""",
                       (r['cantidad'], r['cantidad'], ahora, usuario, r['id_ubicacion'], r['id_material'], r['id_contenedor']))
    cursor.execute("UPDATE vlm_pickings_detalle SET estado = 'Anulado' WHERE id_picking = %s AND estado = 'Pendiente'",
                   (id_picking,))
    cursor.execute("""UPDATE vlm_pickings SET estado = 'Anulado', usuario_fin = %s, fecha_fin = %s, boca = NULL,
                          id_detalle_en_curso = NULL, estacion_en_curso = NULL, aviso = NULL
                      WHERE id_picking = %s""", (usuario, ahora, id_picking))
    return picking['numero']


# ── Lectura ───────────────────────────────────────────────────────────────

def picking(cursor, id_picking, tenant_id):
    """(cabecera, pedidos por cajón, OrderedDict bandeja -> renglones) o (None, None, None)."""
    cursor.execute("SELECT * FROM vlm_pickings WHERE id_picking = %s AND (%s IS NULL OR tenant_id = %s)",
                   (id_picking, tenant_id, tenant_id))
    cabecera = cursor.fetchone()
    if not cabecera:
        return None, None, None
    cursor.execute("""
        SELECT pp.cajon, pp.contenedor, p.id_pedido, p.nro_pedido, p.estado, c.razonsocial AS cliente_nombre,
               (SELECT COUNT(*) FROM vlm_pickings_detalle d WHERE d.id_picking = pp.id_picking
                  AND d.id_pedido = pp.id_pedido AND d.estado <> 'Anulado') AS renglones,
               (SELECT COUNT(*) FROM vlm_pickings_detalle d WHERE d.id_picking = pp.id_picking
                  AND d.id_pedido = pp.id_pedido AND d.estado = 'Tomado') AS tomados
        FROM vlm_pickings_pedidos pp
        JOIN pedidos_cabecera p ON p.id_pedido = pp.id_pedido
        JOIN clientes c ON c.id_cliente = p.id_cliente
        WHERE pp.id_picking = %s ORDER BY pp.cajon
    """, (id_picking,))
    pedidos = cursor.fetchall()
    cursor.execute("""
        SELECT d.*, u.codigo AS ubicacion_codigo, u.posicion AS compartimento, m.codigo AS material_codigo,
               m.nombre AS material_nombre, un.nombre AS unidad_nombre, p.nro_pedido
        FROM vlm_pickings_detalle d
        JOIN ubicaciones u ON u.id = d.id_ubicacion
        JOIN materiales m ON m.id = d.id_material
        LEFT JOIN unidades_medida un ON un.id_unidad = m.unidad_medida_id
        JOIN pedidos_cabecera p ON p.id_pedido = d.id_pedido
        WHERE d.id_picking = %s ORDER BY d.id
    """, (id_picking,))
    bandejas = OrderedDict()
    for fila in cursor.fetchall():
        bandejas.setdefault(fila['bandeja'] or '—', []).append(fila)
    return cabecera, pedidos, bandejas


def listado(cursor, tenant_id):
    cursor.execute("""
        SELECT p.id_picking, p.numero, p.equipo, p.estado, p.usuario_creacion, p.fecha_creacion, p.boca,
               (SELECT COUNT(*) FROM vlm_pickings_pedidos pp WHERE pp.id_picking = p.id_picking) AS pedidos,
               (SELECT COUNT(*) FROM vlm_pickings_detalle d WHERE d.id_picking = p.id_picking AND d.estado <> 'Anulado') AS renglones,
               (SELECT COUNT(*) FROM vlm_pickings_detalle d WHERE d.id_picking = p.id_picking AND d.estado = 'Tomado') AS tomados
        FROM vlm_pickings p
        WHERE (%s IS NULL OR p.tenant_id = %s)
          AND (p.estado = 'Pendiente' OR p.fecha_creacion >= DATE_SUB(NOW(), INTERVAL 30 DAY))
        ORDER BY p.estado = 'Pendiente' DESC, p.id_picking DESC
        LIMIT 200
    """, (tenant_id, tenant_id))
    return cursor.fetchall()


# ── Rutas ─────────────────────────────────────────────────────────────────

@vlm_picking_bp.route('/vlm/picking')
def listar():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            return render_template('vlm_picking.html', pickings=listado(cursor, tenant_id),
                                   pedidos=pedidos_disponibles(cursor, tenant_id),
                                   equipos=equipos(cursor, tenant_id), max_pedidos=MAX_PEDIDOS)
    finally:
        conn.close()


@vlm_picking_bp.route('/vlm/picking/crear', methods=['POST'])
def crear_ruta():
    tenant_id = get_tenant_filter()
    try:
        ids = [int(x) for x in request.form.getlist('pedidos') if str(x).strip()]
    except ValueError:
        ids = []
    equipo = str(request.form.get('equipo') or '').strip().upper()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            numero, id_picking, sin_stock = crear(cursor, tenant_id, equipo, ids, session.get('nombre', 'sistema'),
                                                  datetime.now())
        conn.commit()
        flash(f'Picking {numero} creado en el {equipo}.', 'success')
        if sin_stock:
            flash(f"Sin stock en el {equipo} para lo que les falta: {', '.join(sin_stock)} (no se incluyeron).", 'warning')
        return redirect(url_for('vlm_picking.ver', id_picking=id_picking))
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo crear el picking', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_picking.listar'))


@vlm_picking_bp.route('/vlm/picking/ver/<int:id_picking>')
def ver(id_picking):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cabecera, pedidos, bandejas = picking(cursor, id_picking, tenant_id)
            if not cabecera:
                flash('El picking no existe.', 'warning')
                return redirect(url_for('vlm_picking.listar'))
            equipo = vlm_operaciones.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            con_plc = (vlm_operaciones.estado_pantalla(cursor, 'picking', cabecera, equipo,
                                                       vlm_operaciones.conexion(cursor, equipo)) if equipo else None)
        return render_template('vlm_picking_ver.html', picking=cabecera, pedidos=pedidos, bandejas=bandejas,
                               equipo=equipo, con_plc=con_plc)
    finally:
        conn.close()


@vlm_picking_bp.route('/vlm/picking/ver/<int:id_picking>/estado')
def estado(id_picking):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM vlm_pickings WHERE id_picking = %s AND (%s IS NULL OR tenant_id = %s)",
                           (id_picking, tenant_id, tenant_id))
            cabecera = cursor.fetchone()
            if not cabecera:
                return jsonify({'ok': False, 'msg': 'El picking no existe.'}), 404
            equipo = vlm_operaciones.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            conexion = vlm_operaciones.conexion(cursor, equipo) if equipo else None
            return jsonify({'ok': True, **vlm_operaciones.estado_pantalla(cursor, 'picking', cabecera, equipo, conexion)})
    finally:
        conn.close()


def _detalle_del_picking(cursor, id_detalle, id_picking, tenant_id):
    cursor.execute("""SELECT 1 AS ok FROM vlm_pickings_detalle WHERE id = %s AND id_picking = %s
                        AND (%s IS NULL OR tenant_id = %s)""", (id_detalle, id_picking, tenant_id, tenant_id))
    if not cursor.fetchone():
        raise DatoInvalido('El renglón no es de este picking.')


@vlm_picking_bp.route('/vlm/picking/tomar/<int:id_picking>', methods=['POST'])
def tomar_ruta(id_picking):
    """{id_detalle, cantidad (vacía = lo reservado)}."""
    d = request.get_json(silent=True) or {}
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        try:
            id_detalle = int(d.get('id_detalle') or 0)
        except (TypeError, ValueError):
            id_detalle = 0
        cantidad = d.get('cantidad')
        cantidad = None if cantidad is None or str(cantidad).strip() == '' else str(cantidad)
        with conn.cursor() as cursor:
            _detalle_del_picking(cursor, id_detalle, id_picking, tenant_id)
            resultado = tomar(cursor, conn, id_detalle, cantidad, tenant_id, session.get('nombre', 'sistema'),
                              datetime.now())
        conn.commit()
        return jsonify({'ok': True, **resultado})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': str(e)})
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': error_interno('No se pudo registrar lo tomado', e)})
    finally:
        conn.close()


@vlm_picking_bp.route('/vlm/picking/equipo/<int:id_picking>', methods=['POST'])
def equipo_ruta(id_picking):
    """Usar el equipo ({accion: 'iniciar', boca}) o volver al modo manual ({accion: 'dejar'})."""
    d = request.get_json(silent=True) or {}
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            if d.get('accion') == 'dejar':
                vlm_operaciones.dejar(cursor, 'picking', id_picking, tenant_id)
            else:
                vlm_operaciones.iniciar(cursor, 'picking', id_picking, tenant_id, d.get('boca'), None,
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


@vlm_picking_bp.route('/vlm/picking/anular/<int:id_picking>', methods=['POST'])
def anular_ruta(id_picking):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            numero = anular(cursor, id_picking, tenant_id, session.get('nombre', 'sistema'), datetime.now())
        conn.commit()
        flash(f'Picking {numero} anulado: lo que no se tomó volvió a estar disponible.', 'success')
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo anular el picking', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('vlm_picking.ver', id_picking=id_picking))
