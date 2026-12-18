"""Reportes por tenant (Fase 5.3) y auditoria de stock (Fase 5.4).

Pagina /reportes con secciones: stock actual, movimientos (auditoria sobre
stock_movimientos), recepciones y pedidos. Todas las tablas llevan filtro de
tenancy (%s IS NULL OR tenant_id = %s). Exportaciones CSV, XLSX (y JSON para
stock) reutilizando modules/batch_utils. La sección Reposición sugiere qué materiales
reponer según su stock mínimo, punto de reposición y máximo (sugerencia_reposicion).
"""

import datetime
from decimal import Decimal

from flask import Blueprint, render_template, request

from modules import vencimientos
from modules.batch_utils import export_csv, export_json, export_xlsx
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.sql_dialect import limit_sql

reportes_bp = Blueprint('reportes', __name__)


def _parse_fecha(valor):
    if not valor:
        return None
    try:
        return datetime.datetime.strptime(valor, '%Y-%m-%d').strftime('%Y-%m-%d')
    except (ValueError, TypeError):
        return None


def _stock_posiciones(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT sc.ID, sc.Ubicacion, sc.Material, sc.IDContenedor, sc.Lote,
                   sc.TipoStock, sc.FechaVencimiento, sc.StockTotal,
                   sc.StockDisponible, sc.StockEntrando, sc.StockSaliendo,
                   sc.UltimaEntrada, sc.UltimoMovimiento, sc.UsuarioUltimoMov,
                   u.codigo AS ubicacion_codigo,
                   m.codigo AS material_codigo, m.nombre AS material_nombre
            FROM stockcontable sc
            LEFT JOIN ubicaciones u ON sc.Ubicacion = u.id
            LEFT JOIN materiales m ON sc.Material = m.id
            WHERE (sc.StockTotal <> 0 OR sc.StockDisponible <> 0
                   OR sc.StockEntrando <> 0 OR sc.StockSaliendo <> 0)
              AND (%s IS NULL OR sc.tenant_id = %s)
            ORDER BY u.codigo, sc.IDContenedor, sc.TipoStock, sc.Lote
        """, (tenant_id, tenant_id))
        return cursor.fetchall()





def calcular_reposicion(material):
    """Sugerencia de reposición de un material, o None si no hace falta reponer.

    Cuenta el stock Libre Venta: disponible + entrando (recibido sin confirmar) + por recibir
    (lo que falta llegar de recepciones abiertas). Hay que reponer cuando ese proyectado llega
    al punto de reposición (o al mínimo, si no hay punto); se sugiere completar hasta el
    máximo (o hasta el punto, si no hay máximo). Un material sin mínimo ni punto no se controla.
    """
    def dec(clave):
        return Decimal(str(material.get(clave) or 0))
    minimo, punto, maximo = dec('stock_minimo'), dec('stock_reposicion'), dec('stock_maximo')
    punto = punto or minimo
    if punto <= 0:
        return None
    disponible = dec('disponible')
    proyectado = disponible + dec('entrando') + dec('por_recibir')
    bajo_minimo = minimo > 0 and disponible < minimo
    if proyectado > punto and not bajo_minimo:
        return None
    objetivo = maximo if maximo > punto else punto
    sugerido = max(objetivo - proyectado, Decimal(0))
    if not sugerido and not bajo_minimo:
        return None
    return {**material, 'punto': punto, 'objetivo': objetivo, 'proyectado': proyectado,
            'sugerido': sugerido, 'bajo_minimo': bajo_minimo,
            'situacion': 'Bajo mínimo' if bajo_minimo else 'En punto de reposición'}


def sugerencia_reposicion(conn, tenant_id):
    """Materiales activos a reponer (ver calcular_reposicion): primero los que están bajo el mínimo."""
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT m.id, m.codigo, m.nombre, m.stock_minimo, m.stock_reposicion, m.stock_maximo,
                   COALESCE(um.simbolo, um.codigo) AS unidad,
                   COALESCE(s.disponible, 0) AS disponible, COALESCE(s.entrando, 0) AS entrando,
                   COALESCE(r.por_recibir, 0) AS por_recibir,
                   (SELECT MIN(p.razonsocial) FROM material_proveedor mp
                      JOIN proveedores p ON p.id = mp.id_proveedor
                     WHERE mp.id_material = m.id AND mp.es_habitual = %s) AS proveedor_habitual
            FROM materiales m
            LEFT JOIN unidades_medida um ON um.id_unidad = m.unidad_medida_id
            LEFT JOIN (
                SELECT Material,
                       SUM(StockDisponible) AS disponible, SUM(StockEntrando) AS entrando
                FROM stockcontable
                WHERE TipoStock = 'Libre Venta' AND (%s IS NULL OR tenant_id = %s)
                GROUP BY Material
            ) s ON s.Material = m.id
            LEFT JOIN (
                SELECT d.id_material,
                       SUM(CASE WHEN d.cantidad_esperada > d.cantidad_recibida
                                THEN d.cantidad_esperada - d.cantidad_recibida ELSE 0 END) AS por_recibir
                FROM recepciones_detalle d
                JOIN recepciones_cabecera c ON c.id_recepcion = d.id_recepcion
                WHERE c.estado = 'Abierta' AND d.tipo_stock = 'Libre Venta'
                  AND (%s IS NULL OR c.tenant_id = %s)
                GROUP BY d.id_material
            ) r ON r.id_material = m.id
            WHERE m.activo = %s AND (m.stock_reposicion > 0 OR m.stock_minimo > 0)
              AND (%s IS NULL OR m.tenant_id = %s)
        """, (True, tenant_id, tenant_id, tenant_id, tenant_id, True, tenant_id, tenant_id))
        filas = [calcular_reposicion(dict(f)) for f in cursor.fetchall()]
    filas = [f for f in filas if f]
    # Lo más urgente primero: bajo mínimo, después lo que tiene menos cobertura del punto
    filas.sort(key=lambda f: (not f['bajo_minimo'], f['proyectado'] / f['punto'], f['codigo']))
    return filas


DIAS_PRODUCTIVIDAD = 30

COLUMNAS_PRODUCTIVIDAD = ['usuario', 'omc', 'contenedores', 'recepciones', 'inventario_lineas', 'despachos',
                          'movimientos', 'dias', 'tareas']


def rango_productividad(args, hoy=None):
    """Desde/hasta (date) del reporte de productividad: los de la URL o los últimos 30 días."""
    hoy = hoy or datetime.date.today()
    hasta = _parse_fecha(args.get('p_hasta'))
    desde = _parse_fecha(args.get('p_desde'))
    hasta = datetime.date.fromisoformat(hasta) if hasta else hoy
    desde = datetime.date.fromisoformat(desde) if desde else hasta - datetime.timedelta(days=DIAS_PRODUCTIVIDAD - 1)
    if desde > hasta:
        desde, hasta = hasta, desde
    return desde, hasta


def productividad(conn, tenant_id, desde, hasta):
    """Tareas por operario entre `desde` y `hasta` (inclusive), según quién las hizo.

    OMC confirmadas y sus contenedores, recepciones cerradas, líneas de inventario contadas,
    pedidos despachados y movimientos de stock registrados, más los días con actividad.
    `tareas` suma OMC, recepciones, líneas contadas y despachos. El usuario es el nombre que
    guarda cada operación (el de la sesión).
    """
    inicio = datetime.datetime.combine(desde, datetime.time.min)
    fin = datetime.datetime.combine(hasta + datetime.timedelta(days=1), datetime.time.min)
    consultas = {
        'omc': ("""SELECT usuario_confirmacion AS usuario, COUNT(*) AS n FROM omc
                   WHERE estado = 'Confirmada' AND fecha_confirmacion >= %s AND fecha_confirmacion < %s
                     AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario_confirmacion"""),
        'contenedores': ("""SELECT o.usuario_confirmacion AS usuario, COUNT(oc.id) AS n
                            FROM omc o JOIN omc_contenedores oc ON oc.id_omc = o.id_omc
                            WHERE o.estado = 'Confirmada' AND o.fecha_confirmacion >= %s AND o.fecha_confirmacion < %s
                              AND (%s IS NULL OR o.tenant_id = %s) GROUP BY o.usuario_confirmacion"""),
        'recepciones': ("""SELECT usuario_cierre AS usuario, COUNT(*) AS n FROM recepciones_cabecera
                           WHERE estado IN ('Cerrada', 'Confirmada') AND fecha_cierre >= %s AND fecha_cierre < %s
                             AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario_cierre"""),
        'inventario_lineas': ("""SELECT usuario_conteo AS usuario, COUNT(*) AS n FROM inventarios_detalle
                                 WHERE stock_contado IS NOT NULL AND fecha_conteo >= %s AND fecha_conteo < %s
                                   AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario_conteo"""),
        'despachos': ("""SELECT usuario_despacho AS usuario, COUNT(*) AS n FROM pedidos_cabecera
                         WHERE estado = 'Despachado' AND fecha_despacho >= %s AND fecha_despacho < %s
                           AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario_despacho"""),
        'movimientos': ("""SELECT usuario, COUNT(*) AS n FROM stock_movimientos
                           WHERE fecha >= %s AND fecha < %s AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario"""),
        'dias': ("""SELECT usuario, COUNT(DISTINCT DATE(fecha)) AS n FROM stock_movimientos
                    WHERE fecha >= %s AND fecha < %s AND (%s IS NULL OR tenant_id = %s) GROUP BY usuario"""),
    }
    por_usuario = {}
    with conn.cursor() as cursor:
        for clave, sql in consultas.items():
            cursor.execute(sql, (inicio, fin, tenant_id, tenant_id))
            for fila in cursor.fetchall():
                nombre = (fila['usuario'] or '').strip()
                if not nombre or nombre in ('scheduler', 'sistema', 'api'):
                    continue      # procesos automáticos, no operarios
                datos = por_usuario.setdefault(nombre, dict.fromkeys(COLUMNAS_PRODUCTIVIDAD[1:], 0))
                datos[clave] += int(fila['n'] or 0)
    filas = []
    for nombre, datos in por_usuario.items():
        datos['tareas'] = datos['omc'] + datos['recepciones'] + datos['inventario_lineas'] + datos['despachos']
        filas.append({'usuario': nombre, **datos})
    filas.sort(key=lambda f: (-f['tareas'], -f['movimientos'], f['usuario'].lower()))
    return filas


def _movimientos(conn, tenant_id, accion=None, id_ubicacion=None, id_material=None,
                 desde=None, hasta=None, limite=300):
    cond = []
    params = []
    if accion:
        cond.append('sm.accion = %s')
        params.append(accion)
    if id_ubicacion:
        cond.append('sm.id_ubicacion = %s')
        params.append(id_ubicacion)
    if id_material:
        cond.append('sm.id_material = %s')
        params.append(id_material)
    if desde:
        cond.append('sm.fecha >= %s')
        params.append(desde + ' 00:00:00')
    if hasta:
        cond.append('sm.fecha <= %s')
        params.append(hasta + ' 23:59:59')
    where = ' AND ' + ' AND '.join(cond) if cond else ''
    sql = f"""
        SELECT sm.*, u.codigo AS ubicacion_codigo,
               m.codigo AS material_codigo, m.nombre AS material_nombre
        FROM stock_movimientos sm
        LEFT JOIN ubicaciones u ON sm.id_ubicacion = u.id
        LEFT JOIN materiales m ON sm.id_material = m.id
        WHERE (%s IS NULL OR sm.tenant_id = %s){where}
        ORDER BY sm.fecha DESC, sm.id DESC
        {limit_sql(limite)}
    """
    with conn.cursor() as cursor:
        cursor.execute(sql, [tenant_id, tenant_id, *params])
        return cursor.fetchall()


def _recepciones(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT r.id_recepcion, r.numero, r.referencia_externa, r.estado, r.fecha_recepcion,
                   r.id_contenedor, r.observaciones,
                   p.razonsocial AS proveedor,
                   u.codigo AS ubicacion_recep,
                   (SELECT COUNT(*) FROM recepciones_detalle d
                     WHERE d.id_recepcion = r.id_recepcion) AS total_items,
                   (SELECT COALESCE(SUM(d.cantidad_recibida), 0) FROM recepciones_detalle d
                     WHERE d.id_recepcion = r.id_recepcion) AS total_unidades
            FROM recepciones_cabecera r
            LEFT JOIN proveedores p ON r.id_proveedor = p.id
            LEFT JOIN ubicaciones u ON r.id_ubicacion_recep = u.id
            WHERE (%s IS NULL OR r.tenant_id = %s)
            ORDER BY r.fecha_recepcion DESC
        """, (tenant_id, tenant_id))
        return cursor.fetchall()


def _pedidos(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT p.id_pedido, p.nro_pedido, p.estado, p.fecha_pedido,
                   p.observaciones,
                   c.razonsocial AS cliente,
                   (SELECT COUNT(*) FROM pedidos_detalle d
                     WHERE d.id_pedido = p.id_pedido) AS total_items,
                   (SELECT COALESCE(SUM(d.cantidad), 0) FROM pedidos_detalle d
                     WHERE d.id_pedido = p.id_pedido) AS total_unidades
            FROM pedidos_cabecera p
            LEFT JOIN clientes c ON p.id_cliente = c.id_cliente
            WHERE (%s IS NULL OR p.tenant_id = %s)
            ORDER BY p.fecha_pedido DESC
        """, (tenant_id, tenant_id))
        return cursor.fetchall()


def _kpis(conn, tenant_id):
    kpis = {}
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT COUNT(*) AS total, estado FROM pedidos_cabecera
            WHERE (%s IS NULL OR tenant_id = %s)
            GROUP BY estado
        """, (tenant_id, tenant_id))
        kpis['pedidos_por_estado'] = {r['estado']: r['total'] for r in cursor.fetchall()}

        cursor.execute("""
            SELECT COUNT(*) AS total FROM pedidos_cabecera
            WHERE estado = 'Despachado' AND (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        kpis['pedidos_despachados'] = cursor.fetchone()['total']

        cursor.execute("""
            SELECT ROUND(COALESCE(SUM(StockDisponible), 0), 2) AS total
            FROM stockcontable WHERE (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        kpis['stock_total'] = cursor.fetchone()['total']

        cursor.execute("""
            SELECT TipoStock, ROUND(SUM(StockDisponible), 2) AS cantidad
            FROM stockcontable
            WHERE (%s IS NULL OR tenant_id = %s)
            GROUP BY TipoStock
        """, (tenant_id, tenant_id))
        kpis['stock_por_tipo'] = {r['TipoStock']: r['cantidad'] for r in cursor.fetchall()}

        cursor.execute("""
            SELECT COUNT(*) AS total FROM recepciones_cabecera
            WHERE estado = 'Abierta' AND (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        kpis['recepciones_abiertas'] = cursor.fetchone()['total']

        cursor.execute("""
            SELECT COUNT(*) AS total FROM omc
            WHERE estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)
        """, (tenant_id, tenant_id))
        kpis['omc_pendientes'] = cursor.fetchone()['total']

        cursor.execute("""
            SELECT accion, COUNT(*) AS total
            FROM stock_movimientos
            WHERE (%s IS NULL OR tenant_id = %s)
            GROUP BY accion
        """, (tenant_id, tenant_id))
        kpis['movimientos_por_accion'] = {r['accion']: r['total'] for r in cursor.fetchall()}
        kpis['movimientos_total'] = sum(int(v) for v in kpis['movimientos_por_accion'].values())
    return kpis


def _acciones_disponibles(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT accion FROM stock_movimientos
            WHERE (%s IS NULL OR tenant_id = %s)
            ORDER BY accion
        """, (tenant_id, tenant_id))
        return [r['accion'] for r in cursor.fetchall()]


def _ubicaciones_catalog(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT u.id, u.codigo
            FROM ubicaciones u
            WHERE (%s IS NULL OR u.tenant_id = %s)
            ORDER BY u.codigo
        """, (tenant_id, tenant_id))
        return cursor.fetchall()


def _materiales_catalog(conn, tenant_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT m.id, m.codigo, m.nombre
            FROM materiales m
            WHERE (%s IS NULL OR m.tenant_id = %s)
            ORDER BY m.codigo
        """, (tenant_id, tenant_id))
        return cursor.fetchall()


@reportes_bp.route('/reportes')
def listar():
    tenant_id = get_tenant_filter()
    accion = request.args.get('accion') or None
    id_ubicacion = request.args.get('id_ubicacion') or None
    id_material = request.args.get('id_material') or None
    desde = _parse_fecha(request.args.get('desde'))
    hasta = _parse_fecha(request.args.get('hasta'))

    dias_vencimiento = vencimientos.parametros(tenant_id)['dias'] if tenant_id else vencimientos.DIAS_AVISO_DEFECTO
    prod_desde, prod_hasta = rango_productividad(request.args)
    conn = get_db_connection()
    try:
        filtros = {'accion': accion, 'id_ubicacion': id_ubicacion, 'id_material': id_material,
                   'desde': desde, 'hasta': hasta}
        movimientos = _movimientos(conn, tenant_id, accion=accion, id_ubicacion=id_ubicacion,
                                   id_material=id_material, desde=desde, hasta=hasta, limite=300)
        return render_template(
            'reportes.html',
            kpis=_kpis(conn, tenant_id),
            stock=_stock_posiciones(conn, tenant_id),
            movimientos=movimientos,
            recepciones=_recepciones(conn, tenant_id),
            pedidos=_pedidos(conn, tenant_id),
            reposicion=sugerencia_reposicion(conn, tenant_id),
            vencimientos=vencimientos.listar(conn, tenant_id, dias_vencimiento),
            dias_vencimiento=dias_vencimiento,
            productividad=productividad(conn, tenant_id, prod_desde, prod_hasta),
            prod_desde=prod_desde, prod_hasta=prod_hasta,
            filtros=filtros,
            acciones=_acciones_disponibles(conn, tenant_id),
            ubicaciones=_ubicaciones_catalog(conn, tenant_id),
            materiales=_materiales_catalog(conn, tenant_id),
        )
    finally:
        conn.close()


# PDF: (clave, rótulo, ancho relativo, numérica) por reporte, y su título
PDF_REPORTES = {
    'stock': ('Stock actual', [
        ('ubicacion_codigo', 'Ubicación', 9, False), ('IDContenedor', 'Contenedor', 8, False),
        ('material_codigo', 'Material', 9, False), ('material_nombre', 'Descripción', 20, False),
        ('Lote', 'Lote', 9, False), ('TipoStock', 'Tipo', 8, False), ('FechaVencimiento', 'Vence', 7, False),
        ('StockTotal', 'Total', 6, True), ('StockDisponible', 'Disponible', 7, True),
        ('StockEntrando', 'Entrando', 6, True), ('StockSaliendo', 'Saliendo', 6, True)]),
    'movimientos': ('Auditoría de movimientos', [
        ('fecha', 'Fecha', 9, False), ('accion', 'Acción', 10, False), ('usuario', 'Usuario', 9, False),
        ('ubicacion_codigo', 'Ubicación', 8, False), ('material_codigo', 'Material', 9, False),
        ('id_contenedor', 'Contenedor', 7, False), ('lote', 'Lote', 7, False), ('tipo_stock', 'Tipo', 7, False),
        ('cantidad', 'Cantidad', 6, True), ('detalle', 'Detalle', 22, False)]),
    'recepciones': ('Recepciones', [
        ('numero', 'Número', 9, False), ('referencia_externa', 'Referencia', 10, False), ('estado', 'Estado', 7, False),
        ('fecha_recepcion', 'Fecha', 9, False), ('proveedor', 'Proveedor', 18, False),
        ('id_contenedor', 'Contenedor', 8, False), ('ubicacion_recep', 'Ubicación', 8, False),
        ('total_items', 'Ítems', 5, True), ('total_unidades', 'Unidades', 7, True)]),
    'pedidos': ('Pedidos', [
        ('nro_pedido', 'Nro. pedido', 10, False), ('estado', 'Estado', 8, False), ('fecha_pedido', 'Fecha', 8, False),
        ('cliente', 'Cliente', 24, False), ('total_items', 'Ítems', 5, True), ('total_unidades', 'Unidades', 7, True)]),
    'vencimientos': ('Vencimientos', [
        ('material_codigo', 'Material', 9, False), ('material_nombre', 'Descripción', 18, False),
        ('ubicacion_codigo', 'Ubicación', 8, False), ('IDContenedor', 'Contenedor', 8, False), ('Lote', 'Lote', 9, False),
        ('TipoStock', 'Tipo', 8, False), ('FechaVencimiento', 'Vence', 7, False), ('situacion', 'Situación', 10, False),
        ('StockTotal', 'Total', 6, True)]),
    'productividad': ('Productividad por operario', [
        ('usuario', 'Usuario', 16, False), ('tareas', 'Tareas', 6, True), ('omc', 'OMC confirmadas', 8, True),
        ('contenedores', 'Contenedores movidos', 9, True), ('recepciones', 'Recepciones cerradas', 9, True),
        ('inventario_lineas', 'Líneas de inventario', 9, True), ('despachos', 'Pedidos despachados', 9, True),
        ('movimientos', 'Movimientos', 7, True), ('dias', 'Días', 5, True)]),
    'reposicion': ('Sugerencia de reposición', [
        ('codigo', 'Material', 9, False), ('nombre', 'Descripción', 18, False), ('situacion', 'Situación', 11, False),
        ('disponible', 'Disponible', 7, True), ('en_camino', 'En camino', 7, True), ('stock_minimo', 'Mínimo', 6, True),
        ('punto', 'Punto', 6, True), ('stock_maximo', 'Máximo', 6, True), ('sugerido', 'Sugerido', 7, True),
        ('unidad', 'Unidad', 5, False), ('proveedor_habitual', 'Proveedor habitual', 14, False)]),
}


def _criterios_pdf(tipo, filtros, args):
    """Texto con los filtros aplicados, para el encabezado del PDF."""
    if tipo == 'productividad':
        desde, hasta = rango_productividad(args)
        return f'Del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}'
    partes = []
    if filtros.get('accion'):
        partes.append(f"Acción {filtros['accion']}")
    if filtros.get('desde') or filtros.get('hasta'):
        partes.append(f"Fechas {filtros.get('desde') or '…'} a {filtros.get('hasta') or '…'}")
    if filtros.get('id_ubicacion') or filtros.get('id_material'):
        partes.append('Filtrado por ubicación o material')
    return ' · '.join(partes)


@reportes_bp.route('/reportes/exportar/<tipo>/<formato>')
def exportar(tipo, formato):
    tenant_id = get_tenant_filter()
    if tipo == 'movimientos':
        accion = request.args.get('accion') or None
        id_ubicacion = request.args.get('id_ubicacion') or None
        id_material = request.args.get('id_material') or None
        desde = _parse_fecha(request.args.get('desde'))
        hasta = _parse_fecha(request.args.get('hasta'))
        filtros = {'accion': accion, 'id_ubicacion': id_ubicacion, 'id_material': id_material,
                   'desde': desde, 'hasta': hasta}
    else:
        filtros = {}

    conn = get_db_connection()
    try:
        if tipo == 'stock':
            columnas = ['IDContenedor', 'Ubicacion', 'Material', 'Lote', 'TipoStock',
                        'FechaVencimiento', 'StockTotal', 'StockDisponible', 'StockEntrando',
                        'StockSaliendo', 'UltimoMovimiento']
            filas = _stock_posiciones(conn, tenant_id)
            nombre_archivo = 'stock_actual'
        elif tipo == 'movimientos':
            columnas = ['fecha', 'accion', 'usuario', 'modulo', 'ubicacion_codigo',
                        'material_codigo', 'id_contenedor', 'lote', 'tipo_stock', 'cantidad', 'detalle']
            filas = _movimientos(conn, tenant_id, limite=5000, **filtros)
            nombre_archivo = 'movimientos_stock'
        elif tipo == 'recepciones':
            columnas = ['numero', 'referencia_externa', 'estado', 'fecha_recepcion', 'proveedor', 'id_contenedor',
                        'ubicacion_recep', 'total_items', 'total_unidades']
            filas = _recepciones(conn, tenant_id)
            nombre_archivo = 'recepciones'
        elif tipo == 'pedidos':
            columnas = ['nro_pedido', 'estado', 'fecha_pedido', 'cliente',
                        'total_items', 'total_unidades']
            filas = _pedidos(conn, tenant_id)
            nombre_archivo = 'pedidos'
        elif tipo == 'productividad':
            desde, hasta = rango_productividad(request.args)
            columnas = COLUMNAS_PRODUCTIVIDAD
            filas = productividad(conn, tenant_id, desde, hasta)
            nombre_archivo = f'productividad_{desde:%Y%m%d}_{hasta:%Y%m%d}'
        elif tipo == 'vencimientos':
            columnas = ['material_codigo', 'material_nombre', 'ubicacion_codigo', 'IDContenedor', 'Lote', 'TipoStock',
                        'FechaVencimiento', 'situacion', 'StockTotal', 'StockDisponible', 'StockSaliendo']
            dias = vencimientos.parametros(tenant_id)['dias'] if tenant_id else vencimientos.DIAS_AVISO_DEFECTO
            filas = vencimientos.listar(conn, tenant_id, dias)
            nombre_archivo = 'vencimientos'
        elif tipo == 'reposicion':
            columnas = ['codigo', 'nombre', 'unidad', 'situacion', 'disponible', 'entrando', 'por_recibir',
                        'proyectado', 'stock_minimo', 'stock_reposicion', 'stock_maximo', 'sugerido',
                        'proveedor_habitual']
            filas = sugerencia_reposicion(conn, tenant_id)
            nombre_archivo = 'sugerencia_reposicion'
        else:
            from flask import flash, redirect, url_for
            flash('Tipo de reporte no valido.', 'error')
            return redirect(url_for('reportes.listar'))

        if formato == 'csv':
            return export_csv(filas, columnas, nombre_archivo + '.csv')
        if formato == 'xlsx':
            return export_xlsx(filas, columnas, nombre_archivo + '.xlsx')
        if formato == 'json':
            return export_json(filas, columnas, nombre_archivo + '.json')
        if formato == 'pdf' and tipo in PDF_REPORTES:
            from io import BytesIO

            from flask import send_file, session

            from modules.reportes_pdf import generar_tabla_pdf
            if tipo == 'reposicion':
                filas = [{**f, 'en_camino': (f.get('entrando') or 0) + (f.get('por_recibir') or 0)} for f in filas]
            titulo, columnas_pdf = PDF_REPORTES[tipo]
            pdf = generar_tabla_pdf(titulo, columnas_pdf, filas, empresa=session.get('tenant_nombre') or '',
                                    criterios=_criterios_pdf(tipo, filtros, request.args))
            return send_file(BytesIO(pdf), mimetype='application/pdf', as_attachment=False,
                             download_name=nombre_archivo + '.pdf')
        from flask import flash, redirect, url_for
        flash('Formato no valido.', 'error')
        return redirect(url_for('reportes.listar'))
    finally:
        conn.close()
