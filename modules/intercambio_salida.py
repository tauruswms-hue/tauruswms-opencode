"""modules/intercambio_salida.py — Intercambio de salida: del WMS al sistema de gestión.

El WMS copia a taurus_intercambio lo que el sistema de gestión necesita para facturar
y reponer; el sistema de gestión lee las filas con estado = 'pendiente' y las marca
'leido' (con fecha_leido).

- intercambio_salida_recepciones: una fila por recepción cerrada (Cerrada o
  Confirmada), con lo esperado y lo recibido por ítem en items_json.
- intercambio_salida_pedidos: una fila por evento del pedido (preparado, despachado,
  anulado), con lo pedido y lo preparado por ítem en items_json.
- intercambio_salida_stock: una fila por ajuste de stock (AJUSTE, AJUSTE_INVENTARIO,
  IMPORTACION), con la cantidad con signo.

Se publica desde el estado ya confirmado del WMS, no en el momento de la operación:
cada documento lleva una marca de lo publicado (recepciones_cabecera.salida_publicada,
pedidos_cabecera.salida_estado, stock_movimientos.salida_publicada). Así nada se
pierde si la base de intercambio no responde: se publica en la próxima corrida.
Primero se inserta en intercambio y después se marca en el WMS; si algo corta en el
medio, la próxima corrida vuelve a insertar y la clave única de cada tabla de salida
lo descarta, así que cada evento sale una sola vez.

`publicar_salida()` corre al final de cada proceso de Intercambio (botón del WMS,
panel admin y procesar_intercambio.py).
"""

import datetime
import decimal
import json
import logging

from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.recepciones import LOTE_UNICO, contenedor_item
from modules.sql_dialect import is_duplicate_key_error, limit_sql

logger = logging.getLogger(__name__)

AJUSTES_PUBLICADOS = ('AJUSTE', 'AJUSTE_INVENTARIO', 'IMPORTACION')
ESTADOS_RECEPCION_CERRADA = ('Cerrada', 'Confirmada')
# Estado del pedido -> eventos que implica, en orden (despachado incluye preparado)
EVENTOS_PEDIDO = {
    'Preparado': ['preparado'],
    'Despachado': ['preparado', 'despachado'],
    'Anulado': ['anulado'],
}
LOTE_POR_CORRIDA = 500   # documentos por tipo en cada corrida; el resto sale en la siguiente
MODULOS_SALIDA = ('salida_recepciones', 'salida_pedidos', 'salida_stock')


def _valor_json(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    return v


def _json(filas):
    return json.dumps([{k: _valor_json(v) for k, v in f.items()} for f in filas], ensure_ascii=False)


def _tenants(cursor_admin, tenant_id, omitir=None):
    """Empresas a publicar: las que tienen habilitado Intercambio (las otras quedan sin publicar).

    `omitir` ({tenant_id: codigo}): empresas a las que la corrida programada todavía no les toca.
    """
    if tenant_id is None:
        cursor_admin.execute("SELECT id, codigo FROM tenants")
    else:
        cursor_admin.execute("SELECT id, codigo FROM tenants WHERE id = %s", (tenant_id,))
    empresas = {f['id']: f['codigo'] for f in cursor_admin.fetchall()}
    cursor_admin.execute("SELECT tenant_id FROM tenant_modulos WHERE modulo = 'intercambio' AND habilitado = %s",
                         (False,))
    for fila in cursor_admin.fetchall():
        empresas.pop(fila['tenant_id'], None)
    for id_empresa in omitir or ():
        empresas.pop(id_empresa, None)
    return empresas


def _insertar(cursor_int, tabla, fila):
    """Inserta la fila de salida; si ya estaba (corrida anterior cortada), no hace nada."""
    columnas = ', '.join(fila)
    marcas = ', '.join(['%s'] * len(fila))
    try:
        cursor_int.execute(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})", tuple(fila.values()))
    except Exception as e:
        if not is_duplicate_key_error(e):
            raise


class _Resultado:
    """Publicados y errores por módulo y empresa, para el historial de Intercambio."""

    def __init__(self):
        self.por_modulo = {m: {} for m in MODULOS_SALIDA}

    def _empresa(self, modulo, tenant_codigo):
        return self.por_modulo[modulo].setdefault(tenant_codigo, {'procesados': 0, 'errores': 0, 'detalle': []})

    def ok(self, modulo, tenant_codigo):
        self._empresa(modulo, tenant_codigo)['procesados'] += 1

    def error(self, modulo, tenant_codigo, referencia, mensaje):
        empresa = self._empresa(modulo, tenant_codigo)
        empresa['errores'] += 1
        empresa['detalle'].append({'codigo': referencia, 'error': mensaje[:500]})

    @property
    def publicados(self):
        return sum(e['procesados'] for m in self.por_modulo.values() for e in m.values())

    @property
    def errores(self):
        return sum(e['errores'] for m in self.por_modulo.values() for e in m.values())


def _publicar_recepciones(cursor_wms, cursor_int, conn_int, conn_wms, tenants, tenant_id, res):
    cursor_wms.execute(f"""
        SELECT r.id_recepcion, r.numero, r.referencia_externa, r.id_contenedor, r.fecha_cierre,
               r.usuario_cierre, r.tenant_id, p.codigo AS proveedor_codigo
        FROM recepciones_cabecera r JOIN proveedores p ON p.id = r.id_proveedor
        WHERE r.estado IN ('Cerrada', 'Confirmada') AND r.salida_publicada = FALSE
          AND (%s IS NULL OR r.tenant_id = %s)
        ORDER BY r.id_recepcion {limit_sql(LOTE_POR_CORRIDA)}
    """, (tenant_id, tenant_id))
    publicadas = []
    for rec in cursor_wms.fetchall():
        codigo = tenants.get(rec['tenant_id'])
        try:
            if not codigo:
                raise ValueError('la recepción no tiene una empresa válida')
            cursor_wms.execute("""
                SELECT m.codigo AS material_codigo, d.id_contenedor, d.lote, d.fecha_vencimiento, d.tipo_stock,
                       d.cantidad_esperada, d.cantidad_recibida
                FROM recepciones_detalle d JOIN materiales m ON m.id = d.id_material
                WHERE d.id_recepcion = %s ORDER BY d.id_detalle
            """, (rec['id_recepcion'],))
            items = [{
                'material_codigo': d['material_codigo'],
                'contenedor': contenedor_item(d['id_contenedor'], rec),
                'lote': None if (d['lote'] or LOTE_UNICO) == LOTE_UNICO else d['lote'],
                'fecha_vencimiento': d['fecha_vencimiento'],
                'tipo_stock': d['tipo_stock'],
                'cantidad_esperada': d['cantidad_esperada'],
                'cantidad_recibida': d['cantidad_recibida'],
            } for d in cursor_wms.fetchall()]
            _insertar(cursor_int, 'intercambio_salida_recepciones', {
                'tenant_codigo': codigo, 'id_recepcion_wms': rec['id_recepcion'],
                'numero_recepcion': rec['numero'], 'proveedor_codigo': rec['proveedor_codigo'],
                'referencia_externa': rec['referencia_externa'], 'fecha_cierre': rec['fecha_cierre'],
                'usuario_cierre': rec['usuario_cierre'], 'items_json': _json(items),
            })
            publicadas.append(rec['id_recepcion'])
            res.ok('salida_recepciones', codigo)
        except Exception as e:
            logger.exception('No se pudo publicar la recepción %s', rec['numero'])
            res.error('salida_recepciones', codigo, rec['numero'], str(e))
    conn_int.commit()
    for id_recepcion in publicadas:
        cursor_wms.execute("UPDATE recepciones_cabecera SET salida_publicada = TRUE WHERE id_recepcion = %s",
                           (id_recepcion,))
    conn_wms.commit()


def _evento_pedido(cursor_wms, pedido, evento):
    """Fecha y usuario del evento: preparado = última OMC confirmada; despachado = el despacho."""
    if evento == 'preparado':
        cursor_wms.execute(f"""
            SELECT fecha_confirmacion, usuario_confirmacion FROM omc
            WHERE id_pedido = %s AND estado = 'Confirmada'
            ORDER BY fecha_confirmacion DESC {limit_sql(1)}
        """, (pedido['id_pedido'],))
        omc = cursor_wms.fetchone()
        if omc:
            return omc['fecha_confirmacion'], omc['usuario_confirmacion']
        return pedido['updated_at'], None
    if evento == 'despachado':
        return pedido['fecha_despacho'] or pedido['updated_at'], pedido['usuario_despacho']
    return pedido['updated_at'], None


def _con_partidas(cursor_wms, pedido, items):
    """Items del despacho con lo que salió de cada uno: [{contenedor, lote, ubicacion_codigo, cantidad}].

    Sale del historial DESPACHO del pedido (stock_movimientos.documento = nro de pedido).
    Cada partida va al item del mismo material y tipo de stock (al primero, si se repite).
    """
    cursor_wms.execute("""
        SELECT m.codigo AS material_codigo, s.tipo_stock, s.id_contenedor, s.lote, s.cantidad,
               u.codigo AS ubicacion_codigo
        FROM stock_movimientos s
        LEFT JOIN materiales m ON m.id = s.id_material
        LEFT JOIN ubicaciones u ON u.id = s.id_ubicacion
        WHERE s.accion = 'DESPACHO' AND s.documento = %s AND s.tenant_id = %s
        ORDER BY s.id
    """, (pedido['nro_pedido'], pedido['tenant_id']))
    lineas = [{**i, 'partidas': []} for i in items]
    for mov in cursor_wms.fetchall():
        destino = next((li for li in lineas if li['material_codigo'] == mov['material_codigo']
                        and li['tipo_stock'] == mov['tipo_stock']), None)
        if destino is None:
            destino = next((li for li in lineas if li['material_codigo'] == mov['material_codigo']), None)
        if destino is None:   # salió algo que el pedido no tenía: se informa igual, en su propia línea
            destino = {'material_codigo': mov['material_codigo'], 'tipo_stock': mov['tipo_stock'],
                       'cantidad_pedida': 0, 'cantidad_preparada': 0, 'partidas': []}
            lineas.append(destino)
        destino['partidas'].append({
            'contenedor': mov['id_contenedor'],
            'lote': None if (mov['lote'] or LOTE_UNICO) == LOTE_UNICO else mov['lote'],
            'ubicacion_codigo': mov['ubicacion_codigo'],
            'cantidad': _valor_json(-mov['cantidad']) if mov['cantidad'] is not None else None,
        })
    return lineas


def _publicar_pedidos(cursor_wms, cursor_int, conn_int, conn_wms, tenants, tenant_id, res):
    cursor_wms.execute(f"""
        SELECT p.id_pedido, p.nro_pedido, p.estado, p.salida_estado, p.fecha_despacho, p.usuario_despacho,
               p.updated_at, p.tenant_id, c.codigo AS cliente_codigo
        FROM pedidos_cabecera p JOIN clientes c ON c.id_cliente = p.id_cliente
        WHERE p.estado IN ('Preparado', 'Despachado', 'Anulado')
          AND (p.salida_estado IS NULL OR p.salida_estado <> p.estado)
          AND (%s IS NULL OR p.tenant_id = %s)
        ORDER BY p.id_pedido {limit_sql(LOTE_POR_CORRIDA)}
    """, (tenant_id, tenant_id))
    publicados = []
    for ped in cursor_wms.fetchall():
        codigo = tenants.get(ped['tenant_id'])
        try:
            if not codigo:
                raise ValueError('el pedido no tiene una empresa válida')
            ya = EVENTOS_PEDIDO.get(ped['salida_estado'], [])
            eventos = [e for e in EVENTOS_PEDIDO[ped['estado']] if e not in ya]
            cursor_wms.execute("""
                SELECT m.codigo AS material_codigo, d.tipo_stock, d.cantidad AS cantidad_pedida,
                       d.Cantidad_preparada AS cantidad_preparada
                FROM pedidos_detalle d JOIN materiales m ON m.id = d.id_material
                WHERE d.id_pedido = %s ORDER BY d.id_detalle
            """, (ped['id_pedido'],))
            items = [dict(i) for i in cursor_wms.fetchall()]
            for evento in eventos:
                fecha, usuario = _evento_pedido(cursor_wms, ped, evento)
                lineas = _con_partidas(cursor_wms, ped, items) if evento == 'despachado' else items
                _insertar(cursor_int, 'intercambio_salida_pedidos', {
                    'tenant_codigo': codigo, 'id_pedido_wms': ped['id_pedido'], 'nro_pedido': ped['nro_pedido'],
                    'cliente_codigo': ped['cliente_codigo'], 'evento': evento, 'fecha_evento': fecha,
                    'usuario': usuario, 'items_json': _json(lineas),
                })
                res.ok('salida_pedidos', codigo)
            publicados.append((ped['id_pedido'], ped['estado']))
        except Exception as e:
            logger.exception('No se pudo publicar el pedido %s', ped['nro_pedido'])
            res.error('salida_pedidos', codigo, ped['nro_pedido'], str(e))
    conn_int.commit()
    for id_pedido, estado in publicados:
        # Solo si no cambió de estado mientras tanto: si cambió, el nuevo sale en la próxima corrida
        cursor_wms.execute("UPDATE pedidos_cabecera SET salida_estado = %s WHERE id_pedido = %s AND estado = %s",
                           (estado, id_pedido, estado))
    conn_wms.commit()


def _publicar_stock(cursor_wms, cursor_int, conn_int, conn_wms, tenants, tenant_id, res):
    marcas = ', '.join(['%s'] * len(AJUSTES_PUBLICADOS))
    cursor_wms.execute(f"""
        SELECT s.id, s.accion, s.fecha, s.usuario, s.id_contenedor, s.lote, s.tipo_stock, s.cantidad,
               s.detalle, s.tenant_id, m.codigo AS material_codigo, u.codigo AS ubicacion_codigo
        FROM stock_movimientos s
        LEFT JOIN materiales m ON m.id = s.id_material
        LEFT JOIN ubicaciones u ON u.id = s.id_ubicacion
        WHERE s.accion IN ({marcas}) AND s.salida_publicada = FALSE
          AND (%s IS NULL OR s.tenant_id = %s)
        ORDER BY s.id {limit_sql(LOTE_POR_CORRIDA * 4)}
    """, (*AJUSTES_PUBLICADOS, tenant_id, tenant_id))
    marcados = []
    for mov in cursor_wms.fetchall():
        codigo = tenants.get(mov['tenant_id'])
        try:
            # Sin empresa o sin cantidad (el historial guarda NULL un ajuste de 0) no hay nada que informar
            if codigo and mov['cantidad'] is not None:
                _insertar(cursor_int, 'intercambio_salida_stock', {
                    'tenant_codigo': codigo, 'id_movimiento_wms': mov['id'], 'tipo': mov['accion'],
                    'fecha_movimiento': mov['fecha'], 'usuario': mov['usuario'],
                    'material_codigo': mov['material_codigo'], 'ubicacion_codigo': mov['ubicacion_codigo'],
                    'contenedor': mov['id_contenedor'],
                    'lote': None if (mov['lote'] or LOTE_UNICO) == LOTE_UNICO else mov['lote'],
                    'tipo_stock': mov['tipo_stock'], 'cantidad': mov['cantidad'], 'detalle': mov['detalle'],
                })
                res.ok('salida_stock', codigo)
            marcados.append(mov['id'])
        except Exception as e:
            logger.exception('No se pudo publicar el movimiento de stock %s', mov['id'])
            res.error('salida_stock', codigo, str(mov['id']), str(e))
    conn_int.commit()
    for id_mov in marcados:
        cursor_wms.execute("UPDATE stock_movimientos SET salida_publicada = TRUE WHERE id = %s", (id_mov,))
    conn_wms.commit()


def publicar_salida(tenant_id=None, conn_int=None, conn_wms=None, conn_admin=None, omitir=None):
    """Copia a las tablas de salida lo nuevo del WMS. Con tenant_id, solo esa empresa.

    Devuelve un _Resultado (publicados, errores y el detalle por módulo y empresa).
    """
    cerrar = [c is None for c in (conn_int, conn_wms, conn_admin)]
    if conn_int is None:
        conn_int = get_intercambio_connection()
    if conn_wms is None:
        conn_wms = get_db_connection()
    if conn_admin is None:
        conn_admin = _get_admin_connection()
    res = _Resultado()
    try:
        cursor_int = conn_int.cursor()
        cursor_wms = conn_wms.cursor()
        # Empresa por empresa: una sin Intercambio habilitado no se toca (ni ocupa el cupo de la corrida)
        for id_empresa, codigo in _tenants(conn_admin.cursor(), tenant_id, omitir).items():
            for publicar in (_publicar_recepciones, _publicar_pedidos, _publicar_stock):
                publicar(cursor_wms, cursor_int, conn_int, conn_wms, {id_empresa: codigo}, id_empresa, res)
    finally:
        for conn, cerrar_conn in zip((conn_int, conn_wms, conn_admin), cerrar, strict=True):
            if cerrar_conn:
                conn.close()
    return res


def resumen_salida(cursor_int, where_tenant, params_tenant, limite=100):
    """Para la pantalla: cantidad pendiente / leída por tabla y los últimos registros publicados."""
    tablas = (
        ('intercambio_salida_recepciones', 'Recepciones', 'numero_recepcion', 'proveedor_codigo', "'cerrada'"),
        ('intercambio_salida_pedidos', 'Pedidos', 'nro_pedido', 'cliente_codigo', 'evento'),
        ('intercambio_salida_stock', 'Ajustes de stock', 'material_codigo', 'ubicacion_codigo', 'tipo'),
    )
    conteo = {'pendiente': 0, 'leido': 0}
    filas = []
    for tabla, nombre, referencia, detalle, evento in tablas:
        cursor_int.execute(f"SELECT estado, COUNT(*) AS total FROM {tabla} WHERE {where_tenant} GROUP BY estado",
                           params_tenant)
        for r in cursor_int.fetchall():
            conteo[r['estado']] = conteo.get(r['estado'], 0) + r['total']
        cursor_int.execute(f"""
            SELECT id, tenant_codigo, {referencia} AS referencia, {detalle} AS detalle, {evento} AS evento,
                   estado, fecha_generado, fecha_leido
            FROM {tabla} WHERE {where_tenant} ORDER BY id DESC {limit_sql(limite)}
        """, params_tenant)
        filas.extend(dict(f, tipo=nombre) for f in cursor_int.fetchall())
    filas.sort(key=lambda f: f['fecha_generado'] or datetime.datetime.min, reverse=True)
    return conteo, filas[:limite]
