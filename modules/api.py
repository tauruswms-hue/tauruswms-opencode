"""API REST /api/v1 para integraciones con sistemas externos (Fase 5.2).

Autenticación: header `Authorization: Bearer <token>`. El token se genera por
tenant desde el panel admin y se guarda como hash sha256 en `tenants.api_token`
(taurus_admin). Todos los endpoints quedan acotados al tenant del token.

Endpoints:
  GET  /api/v1/materiales[/<codigo>]         catálogo de materiales
  GET  /api/v1/ubicaciones                   catálogo de ubicaciones
  GET  /api/v1/stock                         stock por posición
  GET  /api/v1/recepciones[/<numero>]        recepciones (?estado, ?proveedor, ?referencia)
  GET  /api/v1/pedidos                       pedidos
  GET  /api/v1/omcs                          órdenes de movimiento (OMC)
  POST /api/v1/recepciones                   alta de recepción (+ items)
  POST   /api/v1/recepciones/<numero>/items    agrega/actualiza ítems en lote (todo o nada, ?validar=1)
  PUT    /api/v1/recepciones/<numero>/items    reemplaza todo el detalle
  DELETE /api/v1/recepciones/<numero>/items/<contenedor>/<material>
  POST /api/v1/recepciones/<numero>/agregar-item   un ítem (forma anterior a /items)
  POST /api/v1/recepciones/<numero>/cerrar   cierra recepción (genera stock + una OMC por destino)

Recepciones: `referencia_externa` (remito, OC...) es opcional y no se repite por
proveedor: un alta con una referencia que ya existe devuelve esa recepción
(`existente: true`) en vez de crear otra. Cada ítem se valida como en la pantalla (material del proveedor,
lote si tiene trazabilidad, tipo de stock, fecha AAAA-MM-DD). `material_codigo`
acepta código, código de barras o código del proveedor; `cantidad_esperada` y
`cantidad_recibida` van por separado (`cantidad` completa las dos). `contenedor`
es opcional (si falta, va al principal de la recepción). En /items un renglón se
identifica por contenedor + material; `modo` reemplazar (default) o sumar. Los
errores de ítem traen item, campo, codigo y mensaje. Al cerrar,
`ubicacion_destino_codigo` es el destino común y `destinos: {"<contenedor>": "<codigo ubicación>"}` lo pisa por contenedor.
  POST /api/v1/omcs/<numero>/confirmar       pasa StockEntrando a Disponible
"""

import datetime
import hashlib
import json
from decimal import Decimal
from functools import wraps

from flask import Blueprint, g, jsonify, request

from modules.auditoria import registrar_movimiento
from modules.batch_utils import DatoInvalido
from modules.db_config import _get_admin_connection, get_db_connection
from modules.estados import EstadoCambiado, tomar_estado
from modules.recepciones import (
    _cantidad,
    _material_del_proveedor,
    _renglon,
    cerrar_en_almacenamiento,
    contenedor_item,
    contenedores_items,
    material_unico_en_contenedor,
    recepcion_con_referencia,
    referencia_externa,
    validar_contenedor_item,
)
from modules.sql_dialect import (
    cast_as_int,
    execute_insert,
    limit_sql,
    quote,
    substring_index,
)
from modules.sql_dialect import year as year_func

api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

_MAX_LIMITE = 500


def _hash_token(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _serializable(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime.datetime, datetime.date, datetime.time)):
        return valor.isoformat()
    return valor


def _filas_json(filas):
    return [{k: _serializable(v) for k, v in fila.items()} for fila in filas]


def _error(mensaje, codigo=400):
    return jsonify({'ok': False, 'error': mensaje}), codigo


def _limite_param():
    try:
        limite = int(request.args.get('limite', 100))
    except (TypeError, ValueError):
        limite = 100
    return min(max(limite, 1), _MAX_LIMITE)


def _bool_param(nombre, default=True):
    valor = request.args.get(nombre)
    if valor is None:
        return default
    return valor.strip().lower() in ('1', 'true', 'si', 'yes')


def _requiere_token(f):
    """Exige `Authorization: Bearer <token>` y resuelve el tenant en `g`."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            return _error('Falta el header Authorization: Bearer <token>', 401)
        token = auth[len('Bearer '):].strip()
        if not token:
            return _error('Token vacío', 401)
        try:
            conn = _get_admin_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, codigo, nombre, activo FROM tenants WHERE api_token = %s",
                (_hash_token(token),)
            )
            tenant = cursor.fetchone()
            cursor.close()
            conn.close()
        except Exception as e:
            return _error(f'Error interno de autenticación: {e!s}', 500)
        if not tenant:
            return _error('Token inválido', 401)
        if not tenant['activo']:
            return _error('El tenant está desactivado', 403)
        g.tenant_id = tenant['id']
        g.tenant_codigo = tenant['codigo']
        g.tenant_nombre = tenant['nombre']
        return f(*args, **kwargs)

    return wrapper


# ============================================================================
# CATÁLOGOS (lectura)
# ============================================================================
@api_bp.route('/materiales')
@_requiere_token
def materiales_listar():
    q = request.args.get('q', '').strip()
    activo = request.args.get('activo')
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR m.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if q:
                like = f'%{q}%'
                condiciones.append("(m.codigo LIKE %s OR m.nombre LIKE %s "
                                    "OR COALESCE(m.codigo_barras, '') LIKE %s)")
                params += [like, like, like]
            if activo is not None:
                condiciones.append("m.activo = %s")
                params.append(1 if _bool_param('activo', True) else 0)
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT m.id, m.codigo, m.codigo_barras, m.nombre, m.descripcion,
                       m.trazabilidad, m.metodo_picking, m.stock_minimo,
                       m.stock_maximo, m.costo_promedio, m.ultimo_costo, m.activo,
                       un.nombre AS unidad_nombre
                FROM materiales m
                LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
                WHERE {where}
                ORDER BY m.codigo
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


@api_bp.route('/materiales/<codigo>')
@_requiere_token
def materiales_detalle(codigo):
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT m.id, m.codigo, m.codigo_barras, m.nombre, m.descripcion,
                       m.trazabilidad, m.metodo_picking, m.stock_minimo,
                       m.stock_maximo, m.costo_promedio, m.ultimo_costo, m.activo,
                       un.nombre AS unidad_nombre
                FROM materiales m
                LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
                WHERE (m.codigo = %s OR COALESCE(m.codigo_barras, '') = %s)
                  AND (%s IS NULL OR m.tenant_id = %s)
                {limit_sql(1)}
            """, (codigo, codigo, tenant_id, tenant_id))
            mat = cursor.fetchone()
        if not mat:
            return _error(f'Material "{codigo}" no encontrado', 404)
        return jsonify({'ok': True, 'material': _filas_json([mat])[0]})
    finally:
        conn.close()


@api_bp.route('/ubicaciones')
@_requiere_token
def ubicaciones_listar():
    q = request.args.get('q', '').strip()
    tipo = request.args.get('tipo', '').strip()
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR u.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if q:
                like = f'%{q}%'
                condiciones.append("(u.codigo LIKE %s OR u.descipcion LIKE %s OR u.nombre LIKE %s)")
                params += [like, like, like]
            if tipo:
                condiciones.append(f"t.{quote('descripcion')} LIKE %s")
                params.append(f'%{tipo}%')
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT u.id, u.codigo, u.descipcion AS nombre,
                       t.{quote('descripcion')} AS tipo,
                       ta.codigo AS tipo_almacenamiento,
                       ta.nombre AS tipo_almacenamiento_nombre,
                       u.zona, u.activo,
                       u.disponible_entrada, u.disponible_salida
                FROM ubicaciones u
                JOIN tipoubicacion t ON u.tipoubicacion = t.id
                LEFT JOIN tipos_almacenamiento ta ON u.id_tipo_almacenamiento = ta.id
                WHERE {where}
                ORDER BY u.codigo
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


@api_bp.route('/stock')
@_requiere_token
def stock_listar():
    ubicacion = request.args.get('ubicacion', '').strip()
    material = request.args.get('material', '').strip()
    lote = request.args.get('lote', '').strip()
    tipo_stock = request.args.get('tipo_stock', '').strip()
    solo_saldos = _bool_param('todos', True)
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR s.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if ubicacion:
                condiciones.append("u.codigo = %s")
                params.append(ubicacion)
            if material:
                condiciones.append("(m.codigo = %s OR COALESCE(m.codigo_barras, '') = %s)")
                params += [material, material]
            if lote:
                condiciones.append("s.Lote = %s")
                params.append(lote)
            if tipo_stock:
                condiciones.append("s.TipoStock = %s")
                params.append(tipo_stock)
            if solo_saldos:
                condiciones.append("(s.StockTotal <> 0 OR s.StockDisponible <> 0 "
                                   "OR s.StockEntrando <> 0 OR s.StockSaliendo <> 0)")
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT u.codigo AS ubicacion_codigo, m.codigo AS material_codigo,
                       m.nombre AS material_nombre, s.Lote, s.TipoStock,
                       s.IDContenedor, s.FechaVencimiento,
                       s.StockTotal, s.StockDisponible, s.StockEntrando, s.StockSaliendo,
                       s.UltimoMovimiento, s.UsuarioUltimoMov
                FROM stockcontable s
                JOIN ubicaciones u ON s.Ubicacion = u.id
                JOIN materiales m ON s.Material = m.id
                WHERE {where}
                ORDER BY u.codigo, m.codigo, s.Lote
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


@api_bp.route('/recepciones')
@_requiere_token
def recepciones_listar():
    estado = request.args.get('estado', '').strip()
    proveedor = request.args.get('proveedor', '').strip()
    referencia = request.args.get('referencia', '').strip()
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR r.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if estado:
                condiciones.append("r.estado = %s")
                params.append(estado)
            if proveedor:
                condiciones.append("(p.codigo = %s OR p.razonsocial LIKE %s)")
                params += [proveedor, f'%{proveedor}%']
            if referencia:
                condiciones.append("r.referencia_externa = %s")
                params.append(referencia)
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT r.id_recepcion, r.numero, r.referencia_externa, r.estado, r.fecha_recepcion,
                       r.fecha_cierre, r.id_contenedor, r.observaciones,
                       p.codigo AS proveedor_codigo, p.razonsocial AS proveedor_nombre,
                       ur.codigo AS ubicacion_recep_codigo,
                       ud.codigo AS ubicacion_destino_codigo,
                       (SELECT COUNT(*) FROM recepciones_detalle d
                        WHERE d.id_recepcion = r.id_recepcion) AS total_items,
                       (SELECT COALESCE(SUM(d.cantidad_recibida), 0) FROM recepciones_detalle d
                        WHERE d.id_recepcion = r.id_recepcion) AS total_unidades
                FROM recepciones_cabecera r
                JOIN proveedores p ON r.id_proveedor = p.id
                JOIN ubicaciones ur ON r.id_ubicacion_recep = ur.id
                LEFT JOIN ubicaciones ud ON r.id_ubicacion_destino = ud.id
                WHERE {where}
                ORDER BY r.id_recepcion DESC
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


def _items_recepcion(cursor, recepcion, tenant_id):
    """Renglones de la recepción tal como los devuelve la API."""
    cursor.execute("""
        SELECT d.id_detalle, d.id_contenedor AS contenedor, d.lote, d.fecha_vencimiento, d.cantidad_esperada,
               d.cantidad_recibida, d.tipo_stock, d.observaciones,
               m.codigo AS material_codigo, m.nombre AS material_nombre,
               mp.codigo_referencia_prov
        FROM recepciones_detalle d
        JOIN materiales m ON d.id_material = m.id
        LEFT JOIN material_proveedor mp
               ON mp.id_material = m.id AND mp.id_proveedor = %s
        WHERE d.id_recepcion = %s AND (%s IS NULL OR d.tenant_id = %s)
        ORDER BY d.id_detalle
    """, (recepcion['id_proveedor'], recepcion['id_recepcion'], tenant_id, tenant_id))
    return _filas_json(cursor.fetchall())


@api_bp.route('/recepciones/<numero>')
@_requiere_token
def recepciones_detalle(numero):
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT r.*, p.codigo AS proveedor_codigo, p.razonsocial AS proveedor_nombre,
                       ur.codigo AS ubicacion_recep_codigo,
                       ud.codigo AS ubicacion_destino_codigo
                FROM recepciones_cabecera r
                JOIN proveedores p ON r.id_proveedor = p.id
                JOIN ubicaciones ur ON r.id_ubicacion_recep = ur.id
                LEFT JOIN ubicaciones ud ON r.id_ubicacion_destino = ud.id
                WHERE r.numero = %s AND (%s IS NULL OR r.tenant_id = %s)
                {limit_sql(1)}
            """, (numero, tenant_id, tenant_id))
            recepcion = cursor.fetchone()
            if not recepcion:
                return _error(f'Recepción "{numero}" no encontrada', 404)
            items = _items_recepcion(cursor, recepcion, tenant_id)
        data = _filas_json([recepcion])[0]
        data['items'] = items
        return jsonify({'ok': True, 'recepcion': data})
    finally:
        conn.close()


@api_bp.route('/pedidos')
@_requiere_token
def pedidos_listar():
    estado = request.args.get('estado', '').strip()
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR p.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if estado:
                condiciones.append("p.estado = %s")
                params.append(estado)
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT p.id_pedido, p.nro_pedido, p.fecha_pedido, p.estado,
                       p.direccion_entrega, p.observaciones, p.fecha_despacho,
                       c.codigo AS cliente_codigo, c.razonsocial AS cliente_nombre,
                       r.nombre_ruta, t.codigo AS transporte_codigo,
                       t.razonsocial AS transporte_nombre
                FROM pedidos_cabecera p
                JOIN clientes c ON p.id_cliente = c.id_cliente
                LEFT JOIN rutas r ON p.id_ruta = r.id_ruta
                LEFT JOIN transportes t ON p.id_transporte = t.id_transporte
                WHERE {where}
                ORDER BY p.fecha_pedido DESC, p.id_pedido DESC
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


@api_bp.route('/omcs')
@_requiere_token
def omcs_listar():
    estado = request.args.get('estado', '').strip()
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            condiciones = ["(%s IS NULL OR o.tenant_id = %s)"]
            params = [tenant_id, tenant_id]
            if estado:
                condiciones.append("o.estado = %s")
                params.append(estado)
            where = ' AND '.join(condiciones)
            cursor.execute(f"""
                SELECT o.id_omc, o.numero, o.estado, o.fecha_creacion,
                       o.fecha_confirmacion, o.id_contenedor,
                       uo.codigo AS origen_codigo, ud.codigo AS destino_codigo,
                       r.numero AS recepcion_numero, p.nro_pedido AS pedido_numero
                FROM omc o
                JOIN ubicaciones uo ON o.id_ubicacion_origen = uo.id
                JOIN ubicaciones ud ON o.id_ubicacion_destino = ud.id
                LEFT JOIN recepciones_cabecera r ON o.id_recepcion = r.id_recepcion
                LEFT JOIN pedidos_cabecera p ON o.id_pedido = p.id_pedido
                WHERE {where}
                ORDER BY o.id_omc DESC
                {limit_sql(_limite_param())}
            """, params)
            filas = cursor.fetchall()
        return jsonify({'ok': True, 'total': len(filas), 'items': _filas_json(filas)})
    finally:
        conn.close()


# ============================================================================
# OPERACIONES DE STOCK (escritura)
# ============================================================================
def _buscar_ubicacion(cursor, codigo, tenant_id):
    cursor.execute(f"""
        SELECT id, codigo, activo FROM ubicaciones
        WHERE codigo = %s AND (%s IS NULL OR tenant_id = %s)
        ORDER BY id {limit_sql(1)}
    """, (codigo, tenant_id, tenant_id))
    return cursor.fetchone()


def _material_de_recepcion(cursor, codigo, id_proveedor, tenant_id):
    """Material por código interno, código de barras o código del proveedor de la recepción.

    Si el valor coincide con más de un material gana el código interno, después el de barras.
    """
    cursor.execute(f"""
        SELECT m.id FROM materiales m
        LEFT JOIN material_proveedor mp ON mp.id_material = m.id AND mp.id_proveedor = %s
        WHERE (m.codigo = %s OR COALESCE(m.codigo_barras, '') = %s OR mp.codigo_referencia_prov = %s)
          AND (%s IS NULL OR m.tenant_id = %s)
        ORDER BY CASE WHEN m.codigo = %s THEN 0 WHEN COALESCE(m.codigo_barras, '') = %s THEN 1 ELSE 2 END, m.id
        {limit_sql(1)}
    """, (id_proveedor, codigo, codigo, codigo, tenant_id, tenant_id, codigo, codigo))
    fila = cursor.fetchone()
    return fila['id'] if fila else None


def _renglon_api(item):
    """Lote, vencimiento, cantidades y tipo de stock de un ítem, con las reglas de la pantalla.

    `cantidad_esperada` y `cantidad_recibida` van por separado; `cantidad` sola completa las
    dos (la recepción llega tal como se anunció). Al menos una tiene que ser mayor a 0.
    """
    datos = dict(item)
    for campo in ('cantidad_esperada', 'cantidad_recibida'):
        if datos.get(campo) in (None, ''):
            datos[campo] = item.get('cantidad')
    renglon = _renglon(datos)
    if renglon['cantidad_esperada'] <= 0 and renglon['cantidad_recibida'] <= 0:
        raise DatoInvalido('Hay que indicar una cantidad mayor a 0 '
                           '(cantidad, cantidad_esperada o cantidad_recibida).',
                           'cantidad_recibida', 'CANTIDAD_INVALIDA')
    return renglon


_MODOS_ITEMS = ('reemplazar', 'sumar')


def _error_item(i, item, e, compat=False):
    """Error de un ítem: número, material, campo, código fijo y mensaje."""
    material = str(item.get('material_codigo') or '').strip() if isinstance(item, dict) else ''
    error = {
        'item': i,
        'material': material or None,
        'campo': getattr(e, 'campo', None),
        'codigo': getattr(e, 'codigo', None) or 'DATO_INVALIDO',
        'mensaje': str(e),
    }
    if compat:            # el alta de recepción informaba el texto en `error`
        error['error'] = str(e)
    return error


def _aplicar_item(cursor, rec, item, modo, tenant_id):
    """Graba un ítem en la recepción y devuelve cómo quedó el renglón.

    El renglón se identifica por contenedor + material (un material va una sola vez
    por contenedor). `modo`:
      - 'nuevo': el renglón no puede existir (alta de recepción, reemplazo completo).
      - 'reemplazar': si existe, lo actualiza; los datos que el ítem no trae se conservan.
      - 'sumar': si existe, suma las cantidades (mismo lote y tipo de stock).
    Lanza DatoInvalido (con campo y código) antes de escribir.
    """
    if not isinstance(item, dict):
        raise DatoInvalido('Cada ítem debe ser un objeto.', None, 'ITEM_INVALIDO')
    material_cod = str(item.get('material_codigo', '') or '').strip()
    if not material_cod:
        raise DatoInvalido('material_codigo es obligatorio.', 'material_codigo', 'MATERIAL_OBLIGATORIO')
    id_material = _material_de_recepcion(cursor, material_cod, rec['id_proveedor'], tenant_id)
    if not id_material:
        raise DatoInvalido(f'Material "{material_cod}" no encontrado.', 'material_codigo', 'MATERIAL_NO_ENCONTRADO')
    contenedor = contenedor_item(item.get('contenedor'), rec)

    existente = None
    if modo != 'nuevo':
        cursor.execute("""
            SELECT id_detalle, lote, fecha_vencimiento, tipo_stock, cantidad_esperada, cantidad_recibida
            FROM recepciones_detalle
            WHERE id_recepcion = %s AND id_material = %s AND id_contenedor = %s
              AND (%s IS NULL OR tenant_id = %s)
        """, (rec['id_recepcion'], id_material, contenedor, tenant_id, tenant_id))
        existente = cursor.fetchone()

    datos = dict(item)
    if existente:
        for campo in ('lote', 'tipo_stock', 'fecha_vencimiento'):
            if datos.get(campo) in (None, ''):
                datos[campo] = existente[campo]
        if modo == 'reemplazar' and datos.get('cantidad') in (None, ''):
            for campo in ('cantidad_esperada', 'cantidad_recibida'):
                if datos.get(campo) in (None, ''):
                    datos[campo] = existente[campo]
    renglon = _renglon_api(datos)
    material = _material_del_proveedor(cursor, id_material, rec['id_proveedor'], tenant_id, renglon['lote'])
    observaciones = str(item.get('observaciones', '') or '').strip() or None

    if existente:
        if modo == 'sumar':
            if (renglon['lote'], renglon['tipo_stock']) != (existente['lote'], existente['tipo_stock']):
                raise DatoInvalido(
                    f'El material "{material["codigo"]}" ya está cargado en el contenedor {contenedor} con lote '
                    f'{existente["lote"]} ({existente["tipo_stock"]}): para sumar tiene que ser el mismo lote y '
                    'tipo de stock. Otro lote va en otro contenedor.', 'lote', 'LOTE_DISTINTO')
            for campo, rotulo in (('cantidad_esperada', 'Cantidad esperada'),
                                  ('cantidad_recibida', 'Cantidad recibida')):
                renglon[campo] = _cantidad(float(existente[campo]) + renglon[campo], rotulo, campo)
        cursor.execute("""
            UPDATE recepciones_detalle
            SET cantidad_esperada = %s, cantidad_recibida = %s, lote = %s, fecha_vencimiento = %s,
                tipo_stock = %s, observaciones = COALESCE(%s, observaciones)
            WHERE id_detalle = %s AND (%s IS NULL OR tenant_id = %s)
        """, (renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['lote'],
              renglon['fecha_vencimiento'], renglon['tipo_stock'], observaciones,
              existente['id_detalle'], tenant_id, tenant_id))
        id_detalle, accion = existente['id_detalle'], 'actualizado'
    else:
        validar_contenedor_item(cursor, contenedor, rec['id_recepcion'], tenant_id)
        material_unico_en_contenedor(cursor, rec['id_recepcion'], id_material, contenedor)
        id_detalle = execute_insert(cursor, """
            INSERT INTO recepciones_detalle
                (id_recepcion, id_material, id_contenedor, lote, fecha_vencimiento,
                 cantidad_esperada, cantidad_recibida, tipo_stock, observaciones, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (rec['id_recepcion'], id_material, contenedor, renglon['lote'], renglon['fecha_vencimiento'],
              renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['tipo_stock'],
              observaciones, tenant_id))
        accion = 'creado'
    return {'id_detalle': id_detalle, 'accion': accion, 'contenedor': contenedor,
            'material_codigo': material['codigo'], 'lote': renglon['lote'],
            'fecha_vencimiento': renglon['fecha_vencimiento'], 'tipo_stock': renglon['tipo_stock'],
            'cantidad_esperada': renglon['cantidad_esperada'],
            'cantidad_recibida': renglon['cantidad_recibida']}


def _recepcion_abierta(cursor, numero, tenant_id):
    """(recepción, None) si existe y está Abierta; si no, (None, respuesta de error)."""
    cursor.execute(
        "SELECT id_recepcion, numero, estado, id_proveedor, id_contenedor FROM recepciones_cabecera "
        "WHERE numero = %s AND (%s IS NULL OR tenant_id = %s)",
        (numero, tenant_id, tenant_id))
    rec = cursor.fetchone()
    if not rec:
        return None, _error(f'Recepción "{numero}" no encontrada', 404)
    if rec['estado'].upper() != 'ABIERTA':
        return None, _error('La recepción no está en estado Abierta', 409)
    return rec, None


def _cargar_items(numero, reemplazar_todo):
    """Carga en lote de ítems: todo o nada; con ?validar=1 solo verifica."""
    d = request.get_json(silent=True)
    if isinstance(d, list):
        d = {'items': d}
    if not isinstance(d, dict):
        return _error('El cuerpo debe ser un objeto JSON con "items" (o directamente la lista de ítems)')
    items = d.get('items')
    if not isinstance(items, list):
        return _error('items debe ser una lista')
    if not items and not reemplazar_todo:
        return _error('items no puede estar vacía')
    modo = str(d.get('modo') or 'reemplazar').strip().lower()
    if modo not in _MODOS_ITEMS:
        return _error(f'modo debe ser uno de: {", ".join(_MODOS_ITEMS)}')
    if reemplazar_todo:
        modo = 'nuevo'        # se borran los renglones: contenedor + material repetido en el envío es un error
    validar = _bool_param('validar', False)

    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            rec, error = _recepcion_abierta(cursor, numero, tenant_id)
            if error:
                return error
            if reemplazar_todo:
                cursor.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s "
                               "AND (%s IS NULL OR tenant_id = %s)", (rec['id_recepcion'], tenant_id, tenant_id))
            resultados, errores = [], []
            for i, item in enumerate(items, 1):
                try:
                    resultados.append({'item': i, **_aplicar_item(cursor, rec, item, modo, tenant_id)})
                except DatoInvalido as e:
                    errores.append(_error_item(i, item, e))
            if errores:
                conn.rollback()
                return jsonify({'ok': False, 'errores': errores,
                                'error': f'{len(errores)} de {len(items)} ítems con errores: no se grabó ninguno.'}), 422
            if validar:
                conn.rollback()
                return jsonify({'ok': True, 'numero': numero, 'grabado': False, 'items': resultados})
            renglones = _items_recepcion(cursor, rec, tenant_id)
            conn.commit()
        return jsonify({'ok': True, 'numero': numero, 'grabado': True, 'items': resultados,
                        'renglones': renglones})
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@api_bp.route('/recepciones/<numero>/items', methods=['POST'])
@_requiere_token
def recepciones_items_cargar(numero):
    """Agrega o actualiza ítems (por contenedor + material) sin tocar el resto."""
    return _cargar_items(numero, reemplazar_todo=False)


@api_bp.route('/recepciones/<numero>/items', methods=['PUT'])
@_requiere_token
def recepciones_items_reemplazar(numero):
    """Reemplaza todos los renglones de la recepción por los ítems enviados."""
    return _cargar_items(numero, reemplazar_todo=True)


@api_bp.route('/recepciones/<numero>/items/<contenedor>/<path:material>', methods=['DELETE'])
@_requiere_token
def recepciones_items_borrar(numero, contenedor, material):
    """Borra el renglón de un material (código, barras o código del proveedor) en un contenedor."""
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            rec, error = _recepcion_abierta(cursor, numero, tenant_id)
            if error:
                return error
            id_material = _material_de_recepcion(cursor, material, rec['id_proveedor'], tenant_id)
            cursor.execute("""
                DELETE FROM recepciones_detalle
                WHERE id_recepcion = %s AND id_material = %s AND id_contenedor = %s
                  AND (%s IS NULL OR tenant_id = %s)
            """, (rec['id_recepcion'], id_material or 0, contenedor_item(contenedor), tenant_id, tenant_id))
            if not cursor.rowcount:
                conn.rollback()
                return _error(f'No hay un renglón del material "{material}" en el contenedor {contenedor}', 404)
            renglones = _items_recepcion(cursor, rec, tenant_id)
            conn.commit()
        return jsonify({'ok': True, 'numero': numero, 'renglones': renglones})
    finally:
        conn.close()


@api_bp.route('/recepciones', methods=['POST'])
@_requiere_token
def recepciones_crear():
    d = request.get_json(silent=True) or {}
    proveedor_cod = str(d.get('proveedor_codigo', '') or '').strip()
    ubic_recep_cod = str(d.get('ubicacion_recep_codigo', '') or '').strip()
    ubic_dest_cod = str(d.get('ubicacion_destino_codigo', '') or '').strip()
    observaciones = str(d.get('observaciones', '') or '').strip() or None
    items = d.get('items') or []
    try:
        referencia = referencia_externa(d.get('referencia_externa'))
    except DatoInvalido as e:
        return _error(str(e))

    if not proveedor_cod:
        return _error('proveedor_codigo es obligatorio')
    if not ubic_recep_cod:
        return _error('ubicacion_recep_codigo es obligatorio')
    if not isinstance(items, list):
        return _error('items debe ser una lista')

    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM proveedores WHERE codigo = %s AND (%s IS NULL OR tenant_id = %s)",
                           (proveedor_cod, tenant_id, tenant_id))
            prov = cursor.fetchone()
            if not prov:
                return _error(f'Proveedor "{proveedor_cod}" no encontrado', 404)
            # Reintento de un alta ya hecha: se devuelve la recepción existente en lugar de duplicarla
            existente = recepcion_con_referencia(cursor, prov['id'], referencia, tenant_id)
            if existente:
                return jsonify({'ok': True, 'existente': True, 'id_recepcion': existente['id_recepcion'],
                                'numero': existente['numero'], 'contenedor': existente['id_contenedor'],
                                'estado': existente['estado'], 'referencia_externa': referencia,
                                'items_insertados': 0, 'errores': []})
            ubic_recep = _buscar_ubicacion(cursor, ubic_recep_cod, tenant_id)
            if not ubic_recep:
                return _error(f'Ubicación de recepción "{ubic_recep_cod}" no encontrada', 404)
            id_dest = None
            if ubic_dest_cod:
                dest = _buscar_ubicacion(cursor, ubic_dest_cod, tenant_id)
                if not dest:
                    return _error(f'Ubicación destino "{ubic_dest_cod}" no encontrada', 404)
                id_dest = dest['id']

            anio = datetime.datetime.now().year
            expr = cast_as_int(substring_index('numero', '-', -1))
            cursor.execute(
                f"SELECT MAX({expr}) AS max_seq "
                f"FROM recepciones_cabecera WHERE {year_func('fecha_recepcion')} = %s "
                f"AND (%s IS NULL OR tenant_id = %s)",
                (anio, tenant_id, tenant_id)
            )
            seq = (cursor.fetchone()['max_seq'] or 0) + 1
            numero = f'REC-{anio}-{seq:05d}'

            id_recepcion = execute_insert(cursor, """
                INSERT INTO recepciones_cabecera
                    (numero, id_proveedor, referencia_externa, id_ubicacion_recep, id_ubicacion_destino,
                     id_contenedor, observaciones, usuario_creacion, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (numero, prov['id'], referencia, ubic_recep['id'], id_dest, '',
                  observaciones, 'API', tenant_id))
            contenedor = f'RC{id_recepcion:05d}'
            cursor.execute(
                "UPDATE recepciones_cabecera SET id_contenedor = %s WHERE id_recepcion = %s "
                "AND (%s IS NULL OR tenant_id = %s)",
                (contenedor, id_recepcion, tenant_id, tenant_id)
            )

            rec = {'id_recepcion': id_recepcion, 'id_proveedor': prov['id'], 'id_contenedor': contenedor}
            errores, insertados = [], 0
            for i, item in enumerate(items, 1):
                try:
                    _aplicar_item(cursor, rec, item, 'nuevo', tenant_id)
                except DatoInvalido as e:
                    errores.append(_error_item(i, item, e, compat=True))
                    continue
                insertados += 1

            if insertados == 0:
                conn.rollback()
                return jsonify({'ok': False, 'errores': errores,
                                'error': 'Ningún ítem válido para crear la recepción: ' +
                                         json.dumps([e['mensaje'] for e in errores], ensure_ascii=False)}), 400

            conn.commit()
        return jsonify({'ok': True, 'existente': False, 'id_recepcion': id_recepcion, 'numero': numero,
                        'contenedor': contenedor, 'referencia_externa': referencia,
                        'items_insertados': insertados, 'errores': errores})
    finally:
        conn.close()


@api_bp.route('/recepciones/<numero>/agregar-item', methods=['POST'])
@_requiere_token
def recepciones_agregar_item(numero):
    d = request.get_json(silent=True) or {}
    material_cod = str(d.get('material_codigo', '') or '').strip()
    id_detalle = d.get('id_detalle')

    if not material_cod and not id_detalle:
        return _error('material_codigo es obligatorio (o id_detalle para actualizar)')
    try:
        renglon = _renglon_api(d)
    except DatoInvalido as e:
        return _error(str(e))
    observaciones = str(d.get('observaciones', '') or '').strip() or None

    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id_recepcion, estado, id_proveedor, id_contenedor FROM recepciones_cabecera "
                "WHERE numero = %s AND (%s IS NULL OR tenant_id = %s)",
                (numero, tenant_id, tenant_id)
            )
            rec = cursor.fetchone()
            if not rec:
                return _error(f'Recepción "{numero}" no encontrada', 404)
            if rec['estado'].upper() != 'ABIERTA':
                return _error('La recepción no está en estado Abierta', 409)

            # Sin `contenedor` el ítem va al principal de la recepción (o conserva el suyo al actualizar)
            actual = None
            if id_detalle:
                cursor.execute(
                    "SELECT id_material, id_contenedor FROM recepciones_detalle "
                    "WHERE id_detalle = %s AND id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                    (id_detalle, rec['id_recepcion'], tenant_id, tenant_id))
                actual = cursor.fetchone()
                if not actual:
                    return _error('Ítem no encontrado en la recepción', 404)
                id_material = actual['id_material']
            else:
                id_material = _material_de_recepcion(cursor, material_cod, rec['id_proveedor'], tenant_id)
                if not id_material:
                    return _error(f'Material "{material_cod}" no encontrado', 404)
            contenedor = contenedor_item(d.get('contenedor'), actual if actual and actual['id_contenedor'] else rec)
            try:
                _material_del_proveedor(cursor, id_material, rec['id_proveedor'], tenant_id, renglon['lote'])
                validar_contenedor_item(cursor, contenedor, rec['id_recepcion'], tenant_id)
                material_unico_en_contenedor(cursor, rec['id_recepcion'], id_material, contenedor, id_detalle or 0)
            except DatoInvalido as e:
                return _error(str(e), 409)

            if id_detalle:
                cursor.execute("""
                    UPDATE recepciones_detalle
                    SET cantidad_esperada = %s, cantidad_recibida = %s, lote = %s,
                        fecha_vencimiento = %s, tipo_stock = %s, id_contenedor = %s,
                        observaciones = COALESCE(%s, observaciones)
                    WHERE id_detalle = %s AND id_recepcion = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['lote'],
                      renglon['fecha_vencimiento'], renglon['tipo_stock'], contenedor, observaciones,
                      id_detalle, rec['id_recepcion'], tenant_id, tenant_id))
            else:
                id_detalle = execute_insert(cursor, """
                    INSERT INTO recepciones_detalle
                        (id_recepcion, id_material, id_contenedor, lote, fecha_vencimiento,
                         cantidad_esperada, cantidad_recibida, tipo_stock, observaciones, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (rec['id_recepcion'], id_material, contenedor, renglon['lote'], renglon['fecha_vencimiento'],
                      renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['tipo_stock'],
                      observaciones, tenant_id))
            conn.commit()
        return jsonify({'ok': True, 'id_detalle': id_detalle, 'numero': numero, 'contenedor': contenedor,
                        'cantidad_esperada': renglon['cantidad_esperada'],
                        'cantidad_recibida': renglon['cantidad_recibida']})
    finally:
        conn.close()


@api_bp.route('/recepciones/<numero>/cerrar', methods=['POST'])
@_requiere_token
def recepciones_cerrar(numero):
    d = request.get_json(silent=True) or {}
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM recepciones_cabecera "
                "WHERE numero = %s AND estado = 'Abierta' AND (%s IS NULL OR tenant_id = %s)",
                (numero, tenant_id, tenant_id)
            )
            recepcion = cursor.fetchone()
            if not recepcion:
                return _error(f'Recepción "{numero}" no existe o no está Abierta', 404)

            cursor.execute("""
                SELECT * FROM recepciones_detalle
                WHERE id_recepcion = %s AND cantidad_recibida > 0
                  AND (%s IS NULL OR tenant_id = %s)
                ORDER BY id_detalle
            """, (recepcion['id_recepcion'], tenant_id, tenant_id))
            items = cursor.fetchall()
            if not items:
                return _error('No hay ítems con cantidad recibida para cerrar', 409)

            # Destino común (`ubicacion_destino_codigo` o el de la cabecera) y, opcional,
            # uno por contenedor: `destinos: {"<contenedor>": "<codigo ubicación>"}`.
            id_comun = recepcion.get('id_ubicacion_destino')
            dest_cod = str(d.get('ubicacion_destino_codigo', '') or '').strip()
            if dest_cod:
                dest = _buscar_ubicacion(cursor, dest_cod, tenant_id)
                if not dest:
                    return _error(f'Ubicación destino "{dest_cod}" no encontrada', 404)
                id_comun = dest['id']
            por_contenedor = d.get('destinos') or {}
            if not isinstance(por_contenedor, dict):
                return _error('destinos debe ser un objeto {contenedor: ubicacion_codigo}')
            destinos = {}
            for cont in contenedores_items(items, recepcion):
                cod = str(por_contenedor.get(cont, '') or '').strip()
                if cod:
                    dest = _buscar_ubicacion(cursor, cod, tenant_id)
                    if not dest:
                        return _error(f'Ubicación destino "{cod}" no encontrada', 404)
                    destinos[cont] = dest['id']
                elif id_comun:
                    destinos[cont] = id_comun
                else:
                    return _error(f'Debe indicar ubicacion_destino_codigo o el destino del contenedor {cont}', 400)
                if destinos[cont] == recepcion['id_ubicacion_recep']:
                    return _error('La ubicación destino tiene que ser distinta de la de recepción', 400)

            omcs = cerrar_en_almacenamiento(cursor, conn, recepcion, items, destinos, tenant_id,
                                            datetime.datetime.now(), 'API', modulo='api',
                                            accion='API_RECEPCION')
            conn.commit()
        return jsonify({'ok': True, 'numero': numero, 'numero_omc': omcs[0]['numero'],
                        'id_omc': omcs[0]['id_omc'], 'omcs': omcs, 'items': len(items)})
    except EstadoCambiado as e:
        conn.rollback()
        return _error(str(e), 409)
    finally:
        conn.close()


@api_bp.route('/omcs/<numero>/confirmar', methods=['POST'])
@_requiere_token
def omcs_confirmar(numero):
    tenant_id = g.tenant_id
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM omc WHERE numero = %s AND estado = 'Pendiente' "
                "AND (%s IS NULL OR tenant_id = %s)",
                (numero, tenant_id, tenant_id)
            )
            omc = cursor.fetchone()
            if not omc:
                return _error(f'OMC "{numero}" no existe o no está Pendiente', 404)
            if not omc.get('id_recepcion') or omc.get('id_pedido'):
                return _error('Solo se pueden confirmar OMCs de recepción por la API', 409)

            ahora = datetime.datetime.now()
            usuario = 'API'
            # Tomar la OMC antes de mover stock: un reintento o una confirmación simultánea no la repite
            if not tomar_estado(cursor, 'omc', 'id_omc', omc['id_omc'], 'Pendiente', 'Confirmada', tenant_id,
                                fecha_confirmacion=ahora, usuario_confirmacion=usuario):
                conn.rollback()
                return _error(f'OMC "{numero}" ya fue procesada', 409)
            # Una OMC de recepción puede llevar varios contenedores (uno por renglón elegido)
            cursor.execute("""
                SELECT id_contenedor, id_contenedor_destino, id_ubicacion_origen
                FROM omc_contenedores WHERE id_omc = %s
            """, (omc['id_omc'],))
            contenedores = cursor.fetchall() or [{'id_contenedor': omc['id_contenedor'],
                                                  'id_contenedor_destino': None,
                                                  'id_ubicacion_origen': omc['id_ubicacion_origen']}]
            filas = 0
            for cont in contenedores:
                cont_dest = cont.get('id_contenedor_destino') or cont['id_contenedor']
                cursor.execute("""
                    SELECT Ubicacion, Material, Lote, TipoStock,
                           SUM(StockEntrando) AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                    GROUP BY Ubicacion, Material, Lote, TipoStock
                """, (cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                movimientos = cursor.fetchall()

                # El contenedor deja la ubicación de origen (quedaba como StockSaliendo)
                cursor.execute("""
                    DELETE FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))

                cursor.execute("""
                    UPDATE stockcontable
                    SET StockTotal       = StockTotal + StockEntrando,
                        StockDisponible  = StockDisponible + StockEntrando,
                        StockEntrando    = 0,
                        UltimaEntrada    = %s,
                        UltimoMovimiento = %s,
                        UsuarioUltimoMov = %s
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (ahora, ahora, usuario, cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                filas += cursor.rowcount

                for mov in movimientos:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='API_CONFIRMAR_OMC', usuario=usuario,
                        modulo='api', id_ubicacion=mov['Ubicacion'], id_material=mov['Material'],
                        id_contenedor=cont_dest, lote=mov['Lote'],
                        tipo_stock=mov['TipoStock'], cantidad=mov['cantidad'],
                        detalle=f"Stock pasó a Disponible (OMC {numero})")

            cursor.execute("""
                UPDATE recepciones_cabecera SET estado = 'Confirmada'
                WHERE id_recepcion = %s AND estado = 'Cerrada'
                  AND (%s IS NULL OR tenant_id = %s)
                  AND NOT EXISTS (SELECT 1 FROM omc o2
                                  WHERE o2.id_recepcion = recepciones_cabecera.id_recepcion
                                    AND o2.estado = 'Pendiente' AND o2.id_omc <> %s)
            """, (omc['id_recepcion'], tenant_id, tenant_id, omc['id_omc']))
            conn.commit()
        return jsonify({'ok': True, 'numero': numero, 'filas_stock': filas})
    finally:
        conn.close()
