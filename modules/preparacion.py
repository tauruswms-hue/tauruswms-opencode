"""Preparación de un pedido en Trabajo: registrar el picking hecho con el documento de picking.

"Preparar" (consola de pedidos) deja el pedido en Trabajo y genera el documento con el stock
candidato, sin mover nada. Acá se registra lo que se tomó: por cada fila de stock de una
ubicación de picking, la cantidad tomada y el contenedor de salida al que fue, en el muelle del
transporte del pedido. Al guardar:

- el stock sale del contenedor de origen y queda Disponible en el contenedor de salida del
  muelle (con el mismo lote, tipo de stock y vencimiento), con el historial PICKING de los dos
  lados y el número de pedido como documento;
- se suma lo preparado a los renglones del pedido y queda el registro en `pedidos_picking`,
  que el despacho usa para saber qué contenedores sacar del muelle;
- el pedido pasa a Preparado cuando todos los renglones están completos, o antes si se elige
  terminar la preparación con faltantes.

Se puede registrar en varias veces mientras el pedido siga en Trabajo.
"""

import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from modules.auditoria import registrar_movimiento
from modules.batch_utils import DatoInvalido
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_interno
from modules.omc import _borrar_filas_en_cero
from modules.pedidos import priorizar_picking
from modules.sql_dialect import in_clause_sql

preparacion_bp = Blueprint('preparacion', __name__)

CONTENEDOR_MAX = 10                        # largo de stockcontable.IDContenedor
_CONTENEDOR_VALIDO = re.compile(r'^[A-Z0-9][A-Z0-9_.\-]*$')


def _clave(id_material, tipo_stock):
    return (int(id_material), str(tipo_stock or 'Libre Venta').strip().lower())


def _cantidad(valor):
    texto = str(valor or '').strip().replace(' ', '')
    if not texto:
        return Decimal(0)
    if ',' in texto:                       # 1.234,5 o 2,5
        texto = texto.replace('.', '').replace(',', '.')
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        raise DatoInvalido(f'Cantidad inválida: "{valor}".') from None
    if numero < 0 or not numero.is_finite():
        raise DatoInvalido(f'Cantidad inválida: "{valor}".')
    return numero


def _contenedor(valor):
    codigo = str(valor or '').strip().upper()
    if not codigo:
        raise DatoInvalido('Falta el contenedor de salida.')
    if len(codigo) > CONTENEDOR_MAX:
        raise DatoInvalido(f'El contenedor de salida {codigo} tiene más de {CONTENEDOR_MAX} caracteres.')
    if not _CONTENEDOR_VALIDO.match(codigo):
        raise DatoInvalido(f'El contenedor de salida {codigo} solo puede tener letras, números, guión, punto o guión bajo.')
    return codigo


def _texto_cantidad(valor):
    numero = Decimal(str(valor or 0)).normalize()
    return format(numero, 'f').replace('.', ',')


# ── Lecturas ──────────────────────────────────────────────────────────────

def _pedido(cursor, id_pedido, tenant_id, bloquear=False):
    cursor.execute(f"""
        SELECT p.id_pedido, p.nro_pedido, p.estado, p.id_transporte, p.fecha_pedido,
               c.razonsocial AS cliente_nombre, c.codigo AS cliente_codigo,
               t.razonsocial AS transporte_nombre
        FROM pedidos_cabecera p
        JOIN clientes c ON p.id_cliente = c.id_cliente
        LEFT JOIN transportes t ON p.id_transporte = t.id_transporte
        WHERE p.id_pedido = %s AND (%s IS NULL OR p.tenant_id = %s)
        {'FOR UPDATE' if bloquear else ''}
    """, (id_pedido, tenant_id, tenant_id))
    return cursor.fetchone()


def muelle_del_pedido(cursor, pedido, tenant_id):
    """Muelle de salida del transporte del pedido (ubicación activa de un tipo de salida), o None."""
    if not pedido.get('id_transporte'):
        return None
    cursor.execute("""
        SELECT u.id, u.codigo FROM transportes t
        JOIN ubicaciones u    ON u.id = t.id_muelle_salida
        JOIN tipoubicacion tu ON tu.id = u.tipoubicacion
        WHERE t.id_transporte = %s AND u.activo = 1 AND tu.operacion = 'S'
          AND (%s IS NULL OR t.tenant_id = %s)
    """, (pedido['id_transporte'], tenant_id, tenant_id))
    return cursor.fetchone()


def _renglones(cursor, id_pedido, tenant_id, bloquear=False):
    cursor.execute(f"""
        SELECT d.id_detalle, d.id_material, d.cantidad, d.Cantidad_preparada AS preparada, d.tipo_stock,
               m.codigo AS material_codigo, m.nombre AS material_nombre, un.nombre AS unidad_nombre,
               (SELECT COALESCE(SUM(v.cantidad), 0) FROM vlm_pickings_detalle v
                WHERE v.id_detalle_pedido = d.id_detalle AND v.estado = 'Pendiente') AS reservado_vlm
        FROM pedidos_detalle d
        JOIN materiales m ON d.id_material = m.id
        LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
        WHERE d.id_pedido = %s AND (%s IS NULL OR d.tenant_id = %s)
        ORDER BY m.codigo, d.id_detalle
        {'FOR UPDATE' if bloquear else ''}
    """, (id_pedido, tenant_id, tenant_id))
    renglones = []
    for r in cursor.fetchall():
        r = dict(r)
        r['tipo_stock'] = r['tipo_stock'] or 'Libre Venta'
        r['cantidad'] = Decimal(str(r['cantidad'] or 0))
        r['preparada'] = Decimal(str(r['preparada'] or 0))
        r['reservado_vlm'] = Decimal(str(r['reservado_vlm'] or 0))     # por tomar en un picking del VLM
        r['pendiente'] = max(r['cantidad'] - r['preparada'] - r['reservado_vlm'], Decimal(0))
        renglones.append(r)
    return renglones


def _candidatas(cursor, renglones, id_muelle, tenant_id):
    """Stock que se puede tomar para los renglones pendientes, en el orden del método de picking.

    Las mismas reglas que el documento de picking: ubicaciones activas de un tipo que admite
    picking, stock disponible del tipo pedido y sin vencer. Cada fila trae `sugerida`: lo que
    conviene tomar de ella, repartiendo lo pendiente por prioridad.
    """
    pendientes = {}
    for r in renglones:
        if r['pendiente'] > 0:
            clave = _clave(r['id_material'], r['tipo_stock'])
            pendientes[clave] = pendientes.get(clave, Decimal(0)) + r['pendiente']
    if not pendientes:
        return [], []
    materiales = sorted({c[0] for c in pendientes})
    cursor.execute(f"""
        SELECT sc.ID AS id_stock, sc.Ubicacion AS id_ubicacion, u.codigo AS ubicacion_codigo,
               sc.Material AS id_material, m.codigo AS material_codigo, sc.IDContenedor AS id_contenedor,
               sc.Lote AS lote, sc.TipoStock AS tipo_stock, sc.StockDisponible AS stock_disponible,
               sc.FechaVencimiento AS fecha_vencimiento, sc.UltimaEntrada AS ultima_entrada,
               m.metodo_picking
        FROM stockcontable sc
        JOIN ubicaciones u    ON sc.Ubicacion = u.id
        JOIN tipoubicacion tu ON u.tipoubicacion = tu.id
        JOIN materiales m     ON sc.Material = m.id
        WHERE sc.Material IN ({in_clause_sql(materiales)})
          AND sc.StockDisponible > 0 AND tu.soporte_picking = 1 AND u.activo = 1 AND u.id <> %s
          AND (%s IS NULL OR sc.tenant_id = %s)
        ORDER BY u.orden_picking, u.codigo, sc.IDContenedor
    """, (*materiales, id_muelle or 0, tenant_id, tenant_id))
    filas = [dict(f) for f in cursor.fetchall()
             if _clave(f['id_material'], f['tipo_stock']) in pendientes]
    filas, vencidas = priorizar_picking(filas, date.today())
    restante = dict(pendientes)
    for f in sorted(filas, key=lambda f: (f['id_material'], str(f['tipo_stock']), f['prioridad'])):
        clave = _clave(f['id_material'], f['tipo_stock'])
        disponible = Decimal(str(f['stock_disponible']))
        f['stock_disponible'] = disponible
        f['sugerida'] = min(disponible, restante.get(clave, Decimal(0)))
        restante[clave] = restante.get(clave, Decimal(0)) - f['sugerida']
    return filas, vencidas


def _registrado(cursor, id_pedido, tenant_id):
    cursor.execute("""
        SELECT pp.fecha, pp.usuario, pp.cantidad, pp.lote, pp.tipo_stock, pp.contenedor_origen,
               pp.contenedor_destino, m.codigo AS material_codigo, m.nombre AS material_nombre,
               uo.codigo AS ubicacion_origen, ud.codigo AS ubicacion_destino
        FROM pedidos_picking pp
        JOIN materiales m   ON pp.id_material = m.id
        JOIN ubicaciones uo ON pp.id_ubicacion_origen = uo.id
        JOIN ubicaciones ud ON pp.id_ubicacion_destino = ud.id
        WHERE pp.id_pedido = %s AND (%s IS NULL OR pp.tenant_id = %s)
        ORDER BY pp.id
    """, (id_pedido, tenant_id, tenant_id))
    return cursor.fetchall()


def _contenedor_sugerido(cursor, pedido, registrado, tenant_id):
    """El último contenedor de salida usado en el pedido, o uno nuevo con su número (P + id)."""
    if registrado:
        return registrado[-1]['contenedor_destino']
    base = f"P{pedido['id_pedido']:07d}"[:CONTENEDOR_MAX - 1]
    for sufijo in ('', *'ABCDEFGHJKLMNPQRSTUVWXYZ'):
        codigo = base + sufijo
        cursor.execute("SELECT 1 AS hay FROM stockcontable WHERE IDContenedor = %s "
                       "AND (%s IS NULL OR tenant_id = %s) LIMIT 1", (codigo, tenant_id, tenant_id))
        if not cursor.fetchone():
            return codigo
    return ''


def _destinos_sugeridos(cursor, candidatas, sugerido, id_muelle, tenant_id):
    """Pone `destino` en las filas propuestas que no pueden ir al contenedor de salida sugerido.

    Un contenedor lleva un solo lote de cada material: si el sugerido ya tiene (en el muelle o en
    otra fila propuesta) otro lote del mismo material, la fila va a un contenedor nuevo (sugerido
    + letra). Vacío = el contenedor de salida general.
    """
    if not sugerido:
        return
    ocupado = {}                                        # (contenedor, material) -> (lote, tipo)
    cursor.execute("""SELECT Material, Lote, TipoStock FROM stockcontable
                      WHERE IDContenedor = %s AND Ubicacion = %s AND (%s IS NULL OR tenant_id = %s)""",
                   (sugerido, id_muelle, tenant_id, tenant_id))
    for f in cursor.fetchall():
        ocupado[(sugerido, f['Material'])] = (f['Lote'], f['TipoStock'])
    base = sugerido[:CONTENEDOR_MAX - 1]
    extras = (base + letra for letra in 'ABCDEFGHJKLMNPQRSTUVWXYZ')
    alternativos = []
    for f in sorted((f for f in candidatas if f['sugerida'] > 0), key=lambda f: f['prioridad']):
        lote = (f['lote'], f['tipo_stock'])
        f['destino'] = ''
        for contenedor in [sugerido, *alternativos]:
            if ocupado.get((contenedor, f['id_material']), lote) == lote:
                break
        else:
            contenedor = None
            for codigo in extras:
                cursor.execute("SELECT 1 AS hay FROM stockcontable WHERE IDContenedor = %s "
                               "AND (%s IS NULL OR tenant_id = %s) LIMIT 1", (codigo, tenant_id, tenant_id))
                if not cursor.fetchone():
                    contenedor = codigo
                    alternativos.append(codigo)
                    break
            if contenedor is None:
                continue
        ocupado[(contenedor, f['id_material'])] = lote
        if contenedor != sugerido:
            f['destino'] = contenedor


# ── Registro ──────────────────────────────────────────────────────────────

def _validar_contenedor_salida(cursor, codigo, id_muelle, id_pedido, tenant_id):
    """El contenedor de salida es nuevo, o ya está en el muelle con mercadería de este mismo pedido."""
    cursor.execute("""
        SELECT DISTINCT Ubicacion FROM stockcontable
        WHERE IDContenedor = %s AND (%s IS NULL OR tenant_id = %s)
        FOR UPDATE
    """, (codigo, tenant_id, tenant_id))
    ubicaciones = {f['Ubicacion'] for f in cursor.fetchall()}
    if not ubicaciones:
        return
    if ubicaciones != {id_muelle}:
        raise DatoInvalido(f'El contenedor {codigo} ya tiene stock en otra ubicación: elegí otro contenedor de salida.')
    cursor.execute("""
        SELECT 1 AS propio FROM pedidos_picking
        WHERE contenedor_destino = %s AND id_pedido = %s AND id_ubicacion_destino = %s
          AND (%s IS NULL OR tenant_id = %s)
        LIMIT 1
    """, (codigo, id_pedido, id_muelle, tenant_id, tenant_id))
    if not cursor.fetchone():
        raise DatoInvalido(f'El contenedor {codigo} ya está en el muelle con otra mercadería: elegí otro contenedor de salida.')


def picking_vlm_pendiente(cursor, id_pedido):
    """Número del picking de VLM con renglones del pedido por tomar, o None."""
    cursor.execute("""SELECT p.numero FROM vlm_pickings_detalle d JOIN vlm_pickings p ON p.id_picking = d.id_picking
                      WHERE d.id_pedido = %s AND d.estado = 'Pendiente' LIMIT 1""", (id_pedido,))
    fila = cursor.fetchone()
    return fila['numero'] if fila else None


def entrar_al_muelle(conn, cursor, pedido, muelle, fila, cantidad, destino, usuario, ahora, tenant_id):
    """Lo tomado de `fila` (stockcontable del origen, ya descontado) entra al contenedor de salida del muelle.

    Un lote por material y contenedor: si el contenedor ya tiene otro lote del material, DatoInvalido.
    Deja el registro en `pedidos_picking` y el historial PICKING de los dos lados.
    """
    cursor.execute("""
        SELECT ID, Lote, TipoStock FROM stockcontable
        WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s AND (%s IS NULL OR tenant_id = %s)
        FOR UPDATE
    """, (muelle['id'], fila['Material'], destino, tenant_id, tenant_id))
    en_muelle = cursor.fetchone()
    if en_muelle:
        if (en_muelle['Lote'], en_muelle['TipoStock']) != (fila['Lote'], fila['TipoStock']):
            raise DatoInvalido(f"El contenedor {destino} ya tiene {fila['material_codigo']} del lote {en_muelle['Lote']} "
                               f"({en_muelle['TipoStock']}): el lote {fila['Lote']} va en otro contenedor de salida.")
        cursor.execute("""
            UPDATE stockcontable
            SET StockTotal = StockTotal + %s, StockDisponible = StockDisponible + %s,
                UltimaEntrada = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s
            WHERE ID = %s
        """, (cantidad, cantidad, ahora, ahora, usuario, en_muelle['ID']))
    else:
        cursor.execute("""
            INSERT INTO stockcontable
                (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal, StockDisponible,
                 StockEntrando, StockSaliendo, UltimaEntrada, UltimoMovimiento, FechaVencimiento,
                 UsuarioUltimoMov, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, %s, %s, %s, %s, %s)
        """, (muelle['id'], fila['Material'], fila['Lote'], fila['TipoStock'], destino, cantidad, cantidad,
              ahora, ahora, fila['FechaVencimiento'], usuario, tenant_id))

    cursor.execute("""
        INSERT INTO pedidos_picking
            (id_pedido, id_material, lote, tipo_stock, cantidad, id_ubicacion_origen, contenedor_origen,
             id_ubicacion_destino, contenedor_destino, usuario, fecha, tenant_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (pedido['id_pedido'], fila['Material'], fila['Lote'], fila['TipoStock'], cantidad, fila['Ubicacion'],
          fila['IDContenedor'], muelle['id'], destino, usuario, ahora, tenant_id))
    for id_ubicacion, contenedor, signo, detalle in (
            (fila['Ubicacion'], fila['IDContenedor'], -1, f"Picking del pedido {pedido['nro_pedido']} hacia {destino}"),
            (muelle['id'], destino, 1, f"Picking del pedido {pedido['nro_pedido']} desde {fila['IDContenedor']}")):
        registrar_movimiento(conn, tenant_id=tenant_id, accion='PICKING', usuario=usuario, modulo='pedidos',
                             id_ubicacion=id_ubicacion, id_material=fila['Material'], id_contenedor=contenedor,
                             lote=fila['Lote'], tipo_stock=fila['TipoStock'], cantidad=signo * cantidad,
                             fecha=ahora, detalle=detalle, documento=pedido['nro_pedido'])


def registrar_picking(conn, cursor, id_pedido, tomas, terminar, tenant_id, usuario, ahora=None):
    """Registra lo tomado para el pedido. Devuelve (mensaje, quedó Preparado). No hace commit.

    `tomas` es una lista de (id fila de stockcontable, cantidad, contenedor de salida). Lanza
    DatoInvalido si algo no se puede tomar: en ese caso no se debe confirmar nada.
    """
    ahora = ahora or datetime.now()
    # Orden de bloqueo: el pedido primero (como confirmar una OMC), después el stock por ID
    pedido = _pedido(cursor, id_pedido, tenant_id, bloquear=True)
    if not pedido:
        raise DatoInvalido('El pedido no existe.')
    if pedido['estado'] != 'Trabajo':
        raise DatoInvalido(f"El pedido {pedido['nro_pedido']} está {pedido['estado']}: solo se registra el picking "
                           f"de un pedido en Trabajo.")
    muelle = muelle_del_pedido(cursor, pedido, tenant_id)
    if not muelle:
        raise DatoInvalido('El transporte del pedido no tiene un muelle de salida activo: definilo en Transportes.')
    renglones = _renglones(cursor, id_pedido, tenant_id, bloquear=True)
    pendientes = defaultdict(Decimal)
    for r in renglones:
        pendientes[_clave(r['id_material'], r['tipo_stock'])] += r['pendiente']

    tomas = [(int(i), q, c) for i, q, c in tomas if q > 0]
    if not tomas and not terminar:
        raise DatoInvalido('No se indicó ninguna cantidad tomada.')

    hoy = ahora.date()
    contenedores_validados = set()
    preparado = defaultdict(Decimal)
    for id_stock, cantidad, destino in sorted(tomas, key=lambda t: t[0]):
        cursor.execute("""
            SELECT sc.*, u.codigo AS ubicacion_codigo, u.activo AS ubicacion_activa, tu.soporte_picking,
                   m.codigo AS material_codigo
            FROM stockcontable sc
            JOIN ubicaciones u    ON sc.Ubicacion = u.id
            JOIN tipoubicacion tu ON u.tipoubicacion = tu.id
            JOIN materiales m     ON sc.Material = m.id
            WHERE sc.ID = %s AND (%s IS NULL OR sc.tenant_id = %s)
            FOR UPDATE
        """, (id_stock, tenant_id, tenant_id))
        fila = cursor.fetchone()
        if not fila:
            raise DatoInvalido('Una de las posiciones de stock ya no existe: otro usuario la movió. Volvé a cargar la pantalla.')
        donde = f"{fila['material_codigo']} del contenedor {fila['IDContenedor']} en {fila['ubicacion_codigo']}"
        if not fila['soporte_picking'] or not fila['ubicacion_activa'] or fila['Ubicacion'] == muelle['id']:
            raise DatoInvalido(f'No se puede tomar {donde}: no es una ubicación de picking activa.')
        venc = fila['FechaVencimiento']
        if venc and (venc.date() if isinstance(venc, datetime) else venc) < hoy:
            raise DatoInvalido(f'No se puede tomar {donde}: está vencido.')
        clave = _clave(fila['Material'], fila['TipoStock'])
        if cantidad > pendientes.get(clave, Decimal(0)):
            raise DatoInvalido(f"Se toma más {fila['material_codigo']} ({fila['TipoStock']}) que lo que falta preparar "
                               f"({_texto_cantidad(pendientes.get(clave, 0))}).")
        disponible = Decimal(str(fila['StockDisponible'] or 0))
        if cantidad > disponible:
            raise DatoInvalido(f'No se puede tomar {_texto_cantidad(cantidad)} de {donde}: hay '
                               f'{_texto_cantidad(disponible)} disponible.')
        if destino not in contenedores_validados:
            _validar_contenedor_salida(cursor, destino, muelle['id'], id_pedido, tenant_id)
            contenedores_validados.add(destino)

        # Sale del origen
        cursor.execute("""
            UPDATE stockcontable
            SET StockTotal = StockTotal - %s, StockDisponible = StockDisponible - %s,
                UltimaSalida = %s, UltimoMovimiento = %s, UsuarioUltimoMov = %s
            WHERE ID = %s
        """, (cantidad, cantidad, ahora, ahora, usuario, id_stock))
        _borrar_filas_en_cero(cursor, fila['IDContenedor'], fila['Ubicacion'], tenant_id)

        entrar_al_muelle(conn, cursor, pedido, muelle, fila, cantidad, destino, usuario, ahora, tenant_id)
        pendientes[clave] -= cantidad
        preparado[clave] += cantidad

    # Lo preparado se reparte entre los renglones del material y tipo de stock, en orden
    for r in renglones:
        clave = _clave(r['id_material'], r['tipo_stock'])
        suma = min(preparado.get(clave, Decimal(0)), r['pendiente'])
        if suma > 0:
            cursor.execute("UPDATE pedidos_detalle SET Cantidad_preparada = Cantidad_preparada + %s WHERE id_detalle = %s",
                           (suma, r['id_detalle']))
            preparado[clave] -= suma
            r['pendiente'] -= suma

    completo = all(r['pendiente'] <= 0 for r in renglones)
    if (completo or terminar) and picking_vlm_pendiente(cursor, id_pedido):
        if terminar and not completo:
            raise DatoInvalido(f"El pedido {pedido['nro_pedido']} tiene renglones por tomar en el picking del VLM "
                               f"{picking_vlm_pendiente(cursor, id_pedido)}: tomalos o anulá ese picking primero.")
        completo = terminar = False
    if terminar and not completo:
        cursor.execute("SELECT COUNT(*) AS n FROM pedidos_picking WHERE id_pedido = %s", (id_pedido,))
        if not cursor.fetchone()['n']:
            raise DatoInvalido('No hay nada preparado: para no despacharlo, anulá el pedido.')
    tomado = f"Se registró el picking de {len(tomas)} posición(es)." if tomas else ''
    if completo or terminar:
        cursor.execute("UPDATE pedidos_cabecera SET estado = 'Preparado' WHERE id_pedido = %s AND estado = 'Trabajo'",
                       (id_pedido,))
        faltan = '' if completo else ' con faltantes'
        return f"{tomado} Pedido {pedido['nro_pedido']} Preparado{faltan}: listo para despachar.".strip(), True
    return f"{tomado} El pedido {pedido['nro_pedido']} sigue en Trabajo: falta preparar parte.", False


# ── Rutas ─────────────────────────────────────────────────────────────────

@preparacion_bp.route('/pedidos/preparacion/<int:id_pedido>')
def ver(id_pedido):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            pedido = _pedido(cursor, id_pedido, tenant_id)
            if not pedido:
                flash('El pedido no existe.', 'warning')
                return redirect(url_for('pedidos.listar'))
            muelle = muelle_del_pedido(cursor, pedido, tenant_id)
            renglones = _renglones(cursor, id_pedido, tenant_id)
            candidatas, vencidas = (_candidatas(cursor, renglones, muelle['id'] if muelle else None, tenant_id)
                                    if pedido['estado'] == 'Trabajo' else ([], []))
            registrado = _registrado(cursor, id_pedido, tenant_id)
            sugerido = _contenedor_sugerido(cursor, pedido, registrado, tenant_id) if pedido['estado'] == 'Trabajo' else ''
            if muelle:
                _destinos_sugeridos(cursor, candidatas, sugerido, muelle['id'], tenant_id)
        por_renglon = defaultdict(list)
        for f in candidatas:
            por_renglon[_clave(f['id_material'], f['tipo_stock'])].append(f)
        for r in renglones:
            r['candidatas'] = por_renglon.pop(_clave(r['id_material'], r['tipo_stock']), []) if r['pendiente'] > 0 else []
        return render_template('pedidos_preparacion.html', pedido=pedido, muelle=muelle, renglones=renglones,
                               vencidas=vencidas, registrado=registrado, contenedor_sugerido=sugerido,
                               texto_cantidad=_texto_cantidad, contenedor_max=CONTENEDOR_MAX)
    finally:
        conn.close()


@preparacion_bp.route('/pedidos/preparacion/<int:id_pedido>/registrar', methods=['POST'])
def registrar(id_pedido):
    tenant_id = get_tenant_filter()
    usuario = session.get('nombre', 'sistema')
    conn = get_db_connection()
    try:
        ids = request.form.getlist('stock_id[]')
        cantidades = request.form.getlist('cantidad[]')
        destinos = request.form.getlist('destino[]')
        defecto = request.form.get('contenedor_salida', '')
        tomas = []
        for i, id_stock in enumerate(ids):
            cantidad = _cantidad(cantidades[i] if i < len(cantidades) else '')
            if cantidad <= 0:
                continue
            destino = (destinos[i] if i < len(destinos) else '') or defecto
            tomas.append((int(id_stock), cantidad, _contenedor(destino)))
        terminar = request.form.get('terminar') == '1'
        with conn.cursor() as cursor:
            mensaje, preparado = registrar_picking(conn, cursor, id_pedido, tomas, terminar, tenant_id, usuario)
        conn.commit()
        flash(mensaje, 'success')
        if preparado:
            return redirect(url_for('pedidos.ver_detalle', id_pedido=id_pedido))
    except (DatoInvalido, ValueError) as e:
        conn.rollback()
        flash(str(e) if isinstance(e, DatoInvalido) else 'Datos inválidos en el formulario.', 'danger')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo registrar el picking', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('preparacion.ver', id_pedido=id_pedido))

