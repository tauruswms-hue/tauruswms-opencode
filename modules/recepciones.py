import math
from collections import OrderedDict
from datetime import datetime

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from modules import vlm, vlm_equipos, vlm_guardado_plc
from modules.auditoria import registrar_movimiento
from modules.batch_utils import (
    DatoInvalido,
    parse_file,
    plantilla_csv,
    plantilla_json,
    plantilla_xlsx,
)
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_archivo, error_interno, razon_fila
from modules.estados import exigir_estado, tomar_estado
from modules.filtro_fechas import condicion_rango, params_rango, rango_listado
from modules.numeracion import insertar_numerado
from modules.sql_dialect import (
    execute_insert,
    is_duplicate_key_error,
    limit_sql,
    quote,
    upsert_incremental_sql,
)

recepciones_bp = Blueprint('recepciones', __name__)

TIPOS_STOCK = ('Libre Venta', 'Calidad', 'Bloqueado', 'Mal Estado')
LOTE_MAX = 100                    # largo de recepciones_detalle.lote
LOTE_UNICO = 'UNICO'              # lote de los materiales que no llevan trazabilidad
REFERENCIA_MAX = 50               # largo de recepciones_cabecera.referencia_externa
CANTIDAD_MAX = 99999999999.9999   # mayor valor de las columnas decimal(15,4)
# Qué hacer con el material al cerrar: dejarlo en recepción o moverlo a almacenamiento
MODOS_CIERRE = ('recepcion', 'almacenamiento')


def _id(valor):
    """Id entero de un formulario o JSON, o 0 si no es un id."""
    try:
        return int(str(valor if valor is not None else '').strip() or 0)
    except ValueError:
        return 0


def _proveedor(cursor, valor, tenant_id):
    """Id de un proveedor activo de la empresa. DatoInvalido si falta, no existe o está inactivo."""
    id_proveedor = _id(valor)
    if not id_proveedor:
        raise DatoInvalido('Debe seleccionar un proveedor.')
    cursor.execute("SELECT razonsocial, activo FROM proveedores WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                   (id_proveedor, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if not fila:
        raise DatoInvalido('El proveedor elegido no existe.')
    if not fila['activo']:
        raise DatoInvalido(f'El proveedor "{fila["razonsocial"]}" está inactivo.')
    return id_proveedor


def _ubicacion(cursor, valor, tenant_id, rotulo, de_recepcion=False):
    """Id de una ubicación activa de la empresa; con `de_recepcion`, de un tipo de recepción (operación 'R')."""
    id_ubicacion = _id(valor)
    if not id_ubicacion:
        raise DatoInvalido(f'Debe seleccionar la {rotulo}.')
    cursor.execute("""SELECT u.codigo, u.activo, t.operacion FROM ubicaciones u
                      LEFT JOIN tipoubicacion t ON u.tipoubicacion = t.id
                      WHERE u.id = %s AND (%s IS NULL OR u.tenant_id = %s)""", (id_ubicacion, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if not fila:
        raise DatoInvalido(f'La {rotulo} elegida no existe.')
    if not fila['activo']:
        raise DatoInvalido(f'La ubicación "{fila["codigo"]}" está inactiva.')
    if de_recepcion and (fila['operacion'] or '').strip().upper() != 'R':
        raise DatoInvalido(f'La ubicación "{fila["codigo"]}" no es de recepción: su tipo tiene que tener esa operación.')
    return id_ubicacion


def _destino(cursor, valor, tenant_id, id_ubicacion_recep):
    """Ubicación destino: activa, de la empresa y distinta de la de recepción."""
    id_destino = _ubicacion(cursor, valor, tenant_id, 'ubicación destino')
    if id_destino == id_ubicacion_recep:
        # El traslado se registra como salida del origen y entrada al destino: no pueden ser la misma
        raise DatoInvalido('La ubicación destino tiene que ser distinta de la ubicación de recepción.')
    return id_destino


def destino_almacenamiento(cursor, valor, tenant_id, id_ubicacion_recep):
    """Destino del cierre con traslado: una ubicación de almacenamiento.

    La operación del tipo de ubicación es la única regla: 'R' es recepción, 'S'
    es salida y la vacía es almacenamiento. No se mira la descripción.
    """
    id_destino = _destino(cursor, valor, tenant_id, id_ubicacion_recep)
    cursor.execute("""SELECT u.codigo, u.disponible_entrada, t.operacion FROM ubicaciones u
                      LEFT JOIN tipoubicacion t ON u.tipoubicacion = t.id
                      WHERE u.id = %s AND (%s IS NULL OR u.tenant_id = %s)""",
                   (id_destino, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if not fila or (fila['operacion'] or '').strip().upper() in ('R', 'S'):
        raise DatoInvalido('La ubicación destino debe ser de almacenamiento: su tipo no puede ser de recepción ni de salida.')
    if fila['disponible_entrada'] is not None and not fila['disponible_entrada']:
        raise DatoInvalido(f'La ubicación {fila["codigo"]} no admite entradas (está marcada sin Entrada en Ubicaciones).')
    return id_destino


def contenedor_item(valor, recepcion=None):
    """Contenedor elegido para un renglón; si no viene, el principal de la recepción.

    Las recepciones anteriores al cambio no tenían contenedor por renglón: el de
    la cabecera es el que siempre se usó y sirve de compatibilidad.
    """
    contenedor = str(valor or '').strip().upper()[:10]
    if contenedor:
        return contenedor
    if recepcion and recepcion.get('id_contenedor'):
        return str(recepcion['id_contenedor']).strip()[:10]
    return ''


def validar_contenedor_item(cursor, contenedor, id_recepcion, tenant_id):
    """Un contenedor de renglón no puede pertenecer a otra recepción ni tener stock.

    El stock y la confirmación de entrada se identifican por contenedor: si se
    reusara uno existente, al cerrar se mezclarían stocks y al confirmar se
    pasaría a Disponible stock que no es de esta recepción.
    """
    if not contenedor:
        raise DatoInvalido('Debe indicar el contenedor del renglón.', 'contenedor', 'CONTENEDOR_OBLIGATORIO')
    cursor.execute("""
        SELECT numero FROM recepciones_cabecera r
        WHERE r.id_recepcion <> %s AND (%s IS NULL OR r.tenant_id = %s)
          AND (r.id_contenedor = %s OR EXISTS (
                SELECT 1 FROM recepciones_detalle d
                WHERE d.id_recepcion = r.id_recepcion AND d.id_contenedor = %s))
    """, (id_recepcion, tenant_id, tenant_id, contenedor, contenedor))
    otra = cursor.fetchone()
    if otra:
        raise DatoInvalido(f'El contenedor {contenedor} ya se usa en la recepción {otra["numero"]}.',
                           'contenedor', 'CONTENEDOR_DE_OTRA_RECEPCION')
    cursor.execute("""
        SELECT u.codigo FROM stockcontable sc
        JOIN ubicaciones u ON u.id = sc.Ubicacion
        WHERE sc.IDContenedor = %s
          AND (sc.StockTotal <> 0 OR sc.StockEntrando <> 0 OR sc.StockSaliendo <> 0)
          AND (%s IS NULL OR sc.tenant_id = %s)
    """, (contenedor, tenant_id, tenant_id))
    con_stock = cursor.fetchone()
    if con_stock:
        raise DatoInvalido(f'El contenedor {contenedor} ya tiene stock en la ubicación {con_stock["codigo"]}.',
                           'contenedor', 'CONTENEDOR_CON_STOCK')


def material_unico_en_contenedor(cursor, id_recepcion, id_material, contenedor, id_detalle=0):
    """El stock admite una fila por material dentro de un contenedor.

    Dos lotes del mismo material en el mismo contenedor se fundirían al cerrar;
    en contenedores distintos son filas distintas.
    """
    cursor.execute("""SELECT m.codigo FROM recepciones_detalle d
                      JOIN materiales m ON m.id = d.id_material
                      WHERE d.id_recepcion = %s AND d.id_material = %s AND d.id_contenedor = %s
                        AND d.id_detalle <> %s""",
                   (id_recepcion, id_material, contenedor, _id(id_detalle)))
    repetido = cursor.fetchone()
    if repetido:
        raise DatoInvalido(f'El material "{repetido["codigo"]}" ya está cargado en el contenedor {contenedor}. '
                           'Para recibirlo de nuevo, elegí otro contenedor.', 'contenedor', 'MATERIAL_REPETIDO_EN_CONTENEDOR')


def contenedores_items(items, recepcion):
    """Contenedores distintos del detalle, en orden de aparición (sin renglones, el principal)."""
    contenedores = list(dict.fromkeys(contenedor_item(i.get('id_contenedor'), recepcion) for i in items))
    return contenedores or [contenedor_item(None, recepcion)]


def destinos_almacenamiento(datos, items, recepcion, cursor, tenant_id):
    """Destino por contenedor al cerrar con traslado.

    Acepta los campos `destino[<contenedor>]` del formulario web/móvil, un dict
    `destino` (API) y `id_ubicacion_destino` como valor común para todos los
    contenedores (clientes viejos). Todo se valida con `destino_almacenamiento`.
    """
    contenedores = contenedores_items(items, recepcion)
    elegidos = {}
    for clave, valor in datos.items():
        if clave.startswith('destino[') and clave.endswith(']'):
            elegidos[clave[8:-1]] = valor
    if isinstance(datos.get('destino'), dict):
        elegidos.update({str(k): v for k, v in datos['destino'].items()})
    comun = datos.get('id_ubicacion_destino')
    destinos = {}
    for contenedor in contenedores:
        valor = elegidos.get(contenedor) or comun
        if not valor:
            raise DatoInvalido(
                f'Debe seleccionar la ubicación de almacenamiento destino para el contenedor {contenedor}.')
        destinos[contenedor] = destino_almacenamiento(
            cursor, valor, tenant_id, recepcion['id_ubicacion_recep'])
    return destinos


def contenedores_de_recepcion(cursor, recepcion, tenant_id):
    """Contenedores del detalle (o el principal si no hay renglones)."""
    cursor.execute("""SELECT DISTINCT id_contenedor FROM recepciones_detalle
                      WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)
                      ORDER BY id_contenedor""", (recepcion['id_recepcion'], tenant_id, tenant_id))
    return [r['id_contenedor'] for r in cursor.fetchall() if r['id_contenedor']] or [recepcion['id_contenedor']]


_COLS_STOCK = ['Ubicacion', 'Material', 'Lote', 'TipoStock', 'IDContenedor',
               'StockTotal', 'StockDisponible', 'StockEntrando', 'StockSaliendo',
               'UltimaEntrada', 'UltimoMovimiento', 'FechaVencimiento', 'UsuarioUltimoMov', 'tenant_id']


_YA_CERRADA = 'La recepción {} ya fue cerrada por otro usuario.'


def cerrar_en_recepcion(cursor, conn, recepcion, items, tenant_id, ahora, usuario, modulo='recepciones'):
    """Cierra dejando el stock disponible en recepción, con el contenedor de cada ítem."""
    # El estado se toma antes de cargar stock: un doble cierre no lo suma dos veces
    exigir_estado(cursor, 'recepciones_cabecera', 'id_recepcion', recepcion['id_recepcion'], 'Abierta',
                  'Confirmada', tenant_id, mensaje=_YA_CERRADA.format(recepcion['numero']),
                  fecha_cierre=ahora, usuario_cierre=usuario,
                  id_ubicacion_destino=recepcion['id_ubicacion_recep'])
    sql = upsert_incremental_sql(
        'stockcontable', _COLS_STOCK, ['Ubicacion', 'Material', 'IDContenedor'],
        ['StockTotal', 'StockDisponible'],
        ['UltimaEntrada', 'UltimoMovimiento', 'FechaVencimiento', 'UsuarioUltimoMov']
    )
    for item in items:
        contenedor = contenedor_item(item.get('id_contenedor'), recepcion)
        cursor.execute(sql, (
            recepcion['id_ubicacion_recep'], item['id_material'], item['lote'],
            item['tipo_stock'], contenedor,
            item['cantidad_recibida'], item['cantidad_recibida'], 0, 0,
            ahora, ahora, item['fecha_vencimiento'], usuario, tenant_id
        ))
        registrar_movimiento(
            conn, tenant_id=tenant_id, accion='RECEPCION', usuario=usuario,
            modulo=modulo, id_ubicacion=recepcion['id_ubicacion_recep'],
            id_material=item['id_material'], id_contenedor=contenedor,
            lote=item['lote'], tipo_stock=item['tipo_stock'],
            cantidad=item['cantidad_recibida'],
            detalle=f"Stock disponible en recepción al cerrar recepción {recepcion['numero']}")


_ORIGEN_OMC = {'movil': ' (móvil)', 'api': ' (API)'}


def cerrar_en_almacenamiento(cursor, conn, recepcion, items, destinos, tenant_id, ahora, usuario,
                             modulo='recepciones', accion='RECEPCION'):
    """Cierra con traslado y devuelve las OMC generadas (`[{'numero', 'id_omc'}]`).

    Cada destino tiene su propia OMC: `omc_contenedores` junta los contenedores
    que van a esa ubicación. Cada contenedor viaja entero (`id_contenedor_destino`
    NULL = el mismo), de modo que la confirmación no mezcla stocks.
    """
    exigir_estado(cursor, 'recepciones_cabecera', 'id_recepcion', recepcion['id_recepcion'], 'Abierta',
                  'Cerrada', tenant_id, mensaje=_YA_CERRADA.format(recepcion['numero']),
                  fecha_cierre=ahora, usuario_cierre=usuario)
    sql_saliendo = upsert_incremental_sql('stockcontable', _COLS_STOCK,
                                          ['Ubicacion', 'Material', 'IDContenedor'],
                                          ['StockSaliendo'], ['UltimoMovimiento', 'UsuarioUltimoMov'])
    sql_entrando = upsert_incremental_sql('stockcontable', _COLS_STOCK,
                                          ['Ubicacion', 'Material', 'IDContenedor'],
                                          ['StockEntrando'], ['UltimoMovimiento', 'UsuarioUltimoMov'])
    grupos = OrderedDict()  # id_ubicacion_destino -> [contenedores]
    for item in items:
        contenedor = contenedor_item(item.get('id_contenedor'), recepcion)
        id_destino = destinos[contenedor]
        grupos.setdefault(id_destino, [])
        if contenedor not in grupos[id_destino]:
            grupos[id_destino].append(contenedor)

        cursor.execute(sql_saliendo, (
            recepcion['id_ubicacion_recep'], item['id_material'], item['lote'],
            item['tipo_stock'], contenedor,
            0, 0, 0, item['cantidad_recibida'],
            None, ahora, item['fecha_vencimiento'], usuario, tenant_id
        ))
        registrar_movimiento(
            conn, tenant_id=tenant_id, accion=accion, usuario=usuario,
            modulo=modulo, id_ubicacion=recepcion['id_ubicacion_recep'],
            id_material=item['id_material'], id_contenedor=contenedor,
            lote=item['lote'], tipo_stock=item['tipo_stock'],
            cantidad=-item['cantidad_recibida'],
            detalle=f"Stock saliendo al cerrar recepción {recepcion['numero']}")

        cursor.execute(sql_entrando, (
            id_destino, item['id_material'], item['lote'],
            item['tipo_stock'], contenedor,
            0, 0, item['cantidad_recibida'], 0,
            None, ahora, item['fecha_vencimiento'], usuario, tenant_id
        ))
        registrar_movimiento(
            conn, tenant_id=tenant_id, accion=accion, usuario=usuario,
            modulo=modulo, id_ubicacion=id_destino,
            id_material=item['id_material'], id_contenedor=contenedor,
            lote=item['lote'], tipo_stock=item['tipo_stock'],
            cantidad=item['cantidad_recibida'],
            detalle=f"Stock entrando al cerrar recepción {recepcion['numero']}")

    omcs = []
    for id_destino, contenedores in grupos.items():
        numero_omc, id_omc = insertar_numerado(cursor, 'omc', tenant_id, """
            INSERT INTO omc
                (numero, id_contenedor, id_ubicacion_origen, id_ubicacion_destino,
                 id_recepcion, estado, observaciones, usuario_creacion, fecha_creacion, tenant_id)
            VALUES (%s, %s, %s, %s, %s, 'Pendiente', %s, %s, %s, %s)
        """, (
            contenedores[0],
            recepcion['id_ubicacion_recep'], id_destino,
            recepcion['id_recepcion'],
            f"Generada al cerrar recepción {recepcion['numero']}{_ORIGEN_OMC.get(modulo, '')}",
            usuario, ahora, tenant_id
        ), anio=ahora.year)
        for contenedor in contenedores:
            cursor.execute("""
                INSERT INTO omc_contenedores
                    (id_omc, id_contenedor, id_contenedor_destino, id_ubicacion_origen, tenant_id)
                VALUES (%s, %s, %s, %s, %s)
            """, (id_omc, contenedor, None, recepcion['id_ubicacion_recep'], tenant_id))
        omcs.append({'numero': numero_omc, 'id_omc': id_omc})

    cursor.execute("""
        UPDATE recepciones_cabecera SET id_ubicacion_destino = %s
        WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)
    """, (next(iter(grupos)) if len(grupos) == 1 else None,
          recepcion['id_recepcion'], tenant_id, tenant_id))
    return omcs


def _cantidad(valor, rotulo, campo=None):
    """Cantidad de un renglón (vacío = 0): un número, no negativo y que entre en la columna."""
    try:
        n = float(str(valor if valor is not None else '').strip().replace(',', '.') or 0)
    except ValueError:
        n = math.nan
    if not math.isfinite(n):
        raise DatoInvalido(f'{rotulo}: "{valor}" no es un número válido.', campo, 'CANTIDAD_INVALIDA')
    if n < 0:
        raise DatoInvalido(f'{rotulo}: no puede ser negativa.', campo, 'CANTIDAD_INVALIDA')
    if n > CANTIDAD_MAX:
        raise DatoInvalido(f'{rotulo}: el valor es demasiado grande.', campo, 'CANTIDAD_INVALIDA')
    return n


def _renglon(datos, cantidad_recibida='cantidad_recibida'):
    """Lote, vencimiento, cantidades y tipo de stock de un renglón, verificados."""
    lote = str(datos.get('lote') or '').strip() or LOTE_UNICO
    if len(lote) > LOTE_MAX:
        raise DatoInvalido(f'Lote: admite hasta {LOTE_MAX} caracteres.', 'lote', 'LOTE_INVALIDO')
    vencimiento = str(datos.get('fecha_vencimiento') or '').strip()[:10] or None
    if vencimiento:
        try:
            datetime.strptime(vencimiento, '%Y-%m-%d')
        except ValueError:
            raise DatoInvalido(f'Fecha de vencimiento: "{datos.get("fecha_vencimiento")}" no es una fecha válida '
                               '(formato AAAA-MM-DD).', 'fecha_vencimiento', 'FECHA_INVALIDA') from None
    tipo_stock = str(datos.get('tipo_stock') or '').strip() or TIPOS_STOCK[0]
    if tipo_stock not in TIPOS_STOCK:
        raise DatoInvalido(f'Tipo de stock: "{tipo_stock}" no es válido. Usar: {", ".join(TIPOS_STOCK)}.',
                           'tipo_stock', 'TIPO_STOCK_INVALIDO')
    return {
        'lote': lote,
        'fecha_vencimiento': vencimiento,
        'cantidad_esperada': _cantidad(datos.get('cantidad_esperada'), 'Cantidad esperada', 'cantidad_esperada'),
        'cantidad_recibida': (_cantidad(datos.get(cantidad_recibida), 'Cantidad recibida', cantidad_recibida)
                              if cantidad_recibida else 0.0),
        'tipo_stock': tipo_stock,
    }


def _material_del_proveedor(cursor, id_material, id_proveedor, tenant_id, renglon, id_detalle=0):
    """Verifica que el material se pueda recibir: activo, de la empresa y asignado al proveedor,
    y que el renglón respete su trazabilidad (`validar_trazabilidad`). `id_detalle`: el renglón que se
    modifica (no cuenta como serie repetida).
    """
    cursor.execute("""SELECT m.codigo, m.activo, m.trazabilidad,
                             (SELECT COUNT(*) FROM material_proveedor mp
                              WHERE mp.id_material = m.id AND mp.id_proveedor = %s) AS asignado
                      FROM materiales m WHERE m.id = %s AND (%s IS NULL OR m.tenant_id = %s)""",
                   (id_proveedor, id_material, tenant_id, tenant_id))
    material = cursor.fetchone()
    if not material:
        raise DatoInvalido('El material elegido no existe.', 'material_codigo', 'MATERIAL_NO_ENCONTRADO')
    if not material['activo']:
        raise DatoInvalido(f'El material "{material["codigo"]}" está inactivo.', 'material_codigo', 'MATERIAL_INACTIVO')
    if not material['asignado']:
        raise DatoInvalido(f'El material "{material["codigo"]}" no está asignado al proveedor de la recepción.',
                           'material_codigo', 'MATERIAL_NO_ASIGNADO')
    validar_trazabilidad(cursor, material, id_material, renglon, tenant_id, id_detalle)
    return material


def trazabilidad_de(material):
    """'ninguna', 'lote' o 'serie'."""
    return (material.get('trazabilidad') or 'ninguna').lower()


def validar_trazabilidad(cursor, material, id_material, renglon, tenant_id, id_detalle=0):
    """El lote/serie y el vencimiento de un renglón según la trazabilidad del material.

    La columna `lote` guarda el lote o el número de serie:
      - ninguna: sin lote (queda UNICO) y sin vencimiento.
      - lote: lote y fecha de vencimiento obligatorios.
      - serie: número de serie obligatorio, sin vencimiento, una unidad por serie y sin repetirse
        (ni en el stock ni en otra recepción Abierta).
    Es la única regla para la ficha, el móvil, la API, Intercambio y la importación.
    """
    trazabilidad = trazabilidad_de(material)
    codigo = material['codigo']
    sin_lote = renglon['lote'].upper() == LOTE_UNICO
    vencimiento = renglon.get('fecha_vencimiento')
    if trazabilidad == 'lote':
        if sin_lote:
            raise DatoInvalido(f'El material "{codigo}" lleva trazabilidad por lote: hay que indicar el lote.',
                               'lote', 'LOTE_OBLIGATORIO')
        if not vencimiento:
            raise DatoInvalido(f'El material "{codigo}" lleva trazabilidad por lote: hay que indicar la fecha '
                               'de vencimiento.', 'fecha_vencimiento', 'VENCIMIENTO_OBLIGATORIO')
        return
    if trazabilidad == 'serie':
        if sin_lote:
            raise DatoInvalido(f'El material "{codigo}" lleva trazabilidad por número de serie: hay que indicar '
                               'el número de serie.', 'lote', 'LOTE_OBLIGATORIO')
        if vencimiento:
            raise DatoInvalido(f'El material "{codigo}" se controla por número de serie: no lleva fecha de '
                               'vencimiento.', 'fecha_vencimiento', 'VENCIMIENTO_NO_CORRESPONDE')
        cantidad_de_serie(material, renglon)
        serie_libre(cursor, id_material, codigo, renglon['lote'], tenant_id, id_detalle)
        return
    if not sin_lote:
        raise DatoInvalido(f'El material "{codigo}" no lleva trazabilidad: no se indica lote ni número de serie.',
                           'lote', 'LOTE_NO_CORRESPONDE')
    renglon['lote'] = LOTE_UNICO
    if vencimiento:
        raise DatoInvalido(f'El material "{codigo}" no lleva trazabilidad por lote: no se indica fecha de '
                           'vencimiento.', 'fecha_vencimiento', 'VENCIMIENTO_NO_CORRESPONDE')


def cantidad_de_serie(material, renglon):
    """Un número de serie es una unidad: la cantidad esperada y la recibida van en 0 o 1."""
    if trazabilidad_de(material) != 'serie':
        return
    for campo in ('cantidad_esperada', 'cantidad_recibida'):
        if renglon.get(campo) not in (0, 1):
            raise DatoInvalido(f'El material "{material["codigo"]}" se controla por número de serie: cada serie '
                               'es una unidad (cantidad 1). Cargá cada número de serie por separado.',
                               campo, 'CANTIDAD_SERIE')


def serie_libre(cursor, id_material, codigo, serie, tenant_id, id_detalle=0):
    """El número de serie no puede estar en el stock ni en otro renglón de una recepción Abierta."""
    cursor.execute(f"""SELECT 1 FROM stockcontable
                       WHERE Material = %s AND Lote = %s AND (StockTotal > 0 OR StockEntrando > 0 OR StockSaliendo > 0)
                         AND (%s IS NULL OR tenant_id = %s) {limit_sql(1)}""",
                   (id_material, serie, tenant_id, tenant_id))
    if cursor.fetchone():
        raise DatoInvalido(f'El número de serie {serie} del material "{codigo}" ya está en el stock.',
                           'lote', 'SERIE_REPETIDA')
    cursor.execute(f"""SELECT c.numero FROM recepciones_detalle d
                       JOIN recepciones_cabecera c ON c.id_recepcion = d.id_recepcion
                       WHERE d.id_material = %s AND d.lote = %s AND c.estado = 'Abierta' AND d.id_detalle <> %s
                         AND (%s IS NULL OR d.tenant_id = %s) {limit_sql(1)}""",
                   (id_material, serie, id_detalle or 0, tenant_id, tenant_id))
    otra = cursor.fetchone()
    if otra:
        raise DatoInvalido(f'El número de serie {serie} del material "{codigo}" ya está cargado en la recepción '
                           f'{otra["numero"]}.', 'lote', 'SERIE_REPETIDA')


def referencia_externa(valor):
    """Referencia externa de la recepción (remito, OC...), recortada; None si no viene."""
    referencia = str(valor or '').strip()
    if len(referencia) > REFERENCIA_MAX:
        raise DatoInvalido(f'Referencia: admite hasta {REFERENCIA_MAX} caracteres.',
                           'referencia_externa', 'REFERENCIA_INVALIDA')
    return referencia or None


def crear_cabecera_recepcion(cursor, tenant_id, id_proveedor, referencia, id_ubicacion_recep,
                             id_ubicacion_destino, observaciones, usuario, anio=None):
    """Alta de la cabecera (Abierta) con su número y su contenedor principal `RC` + id.

    La usan la pantalla, la app móvil, la importación, la API y el Intercambio. `anio`: el
    del número (la importación numera por la fecha del archivo). Devuelve (numero,
    id_recepcion, contenedor). No hace commit.
    """
    numero, id_recepcion = insertar_numerado(cursor, 'recepcion', tenant_id, """
        INSERT INTO recepciones_cabecera
            (numero, id_proveedor, referencia_externa, id_ubicacion_recep, id_ubicacion_destino,
             id_contenedor, observaciones, usuario_creacion, tenant_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (id_proveedor, referencia, id_ubicacion_recep, id_ubicacion_destino, '', observaciones,
          usuario, tenant_id), anio=anio)
    # El contenedor se genera con el ID definitivo
    contenedor = f"RC{id_recepcion:05d}"
    cursor.execute(
        "UPDATE recepciones_cabecera SET id_contenedor = %s WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
        (contenedor, id_recepcion, tenant_id, tenant_id)
    )
    return numero, id_recepcion, contenedor


def recepcion_con_referencia(cursor, id_proveedor, referencia, tenant_id):
    """Recepción no anulada del proveedor que ya tiene esa referencia externa (o None)."""
    if not referencia:
        return None
    cursor.execute(f"""
        SELECT id_recepcion, numero, estado, id_contenedor FROM recepciones_cabecera
        WHERE id_proveedor = %s AND referencia_externa = %s AND estado <> 'Anulada'
          AND (%s IS NULL OR tenant_id = %s)
        ORDER BY id_recepcion {limit_sql(1)}
    """, (id_proveedor, referencia, tenant_id, tenant_id))
    return cursor.fetchone()


def referencia_libre(cursor, id_proveedor, referencia, tenant_id):
    """Una referencia externa no se repite para el mismo proveedor (salvo en recepciones anuladas)."""
    existente = recepcion_con_referencia(cursor, id_proveedor, referencia, tenant_id)
    if existente:
        raise DatoInvalido(f'La referencia "{referencia}" ya está en la recepción {existente["numero"]} '
                           'de este proveedor.', 'referencia_externa', 'REFERENCIA_REPETIDA')


# ============================================================================
# LISTADO
# ============================================================================
@recepciones_bp.route('/recepciones')
def listar():
    tenant_id = get_tenant_filter()
    rango = rango_listado(request.args, tenant_id)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT r.*, p.razonsocial AS proveedor_nombre, p.codigo AS proveedor_codigo,
                       ur.codigo AS ubicacion_recep_codigo,
                       ud.codigo AS ubicacion_dest_codigo,
                       (SELECT COUNT(*) FROM recepciones_detalle d
                       WHERE d.id_recepcion = r.id_recepcion) AS total_items,
                       (SELECT COALESCE(SUM(d.cantidad_recibida), 0) FROM recepciones_detalle d
                       WHERE d.id_recepcion = r.id_recepcion) AS total_unidades
                FROM recepciones_cabecera r
                JOIN proveedores p ON r.id_proveedor = p.id
                JOIN ubicaciones ur ON r.id_ubicacion_recep = ur.id
                LEFT JOIN ubicaciones ud ON r.id_ubicacion_destino = ud.id
                WHERE (%s IS NULL OR r.tenant_id = %s)
                  AND {condicion_rango('r.fecha_recepcion', 'r.estado', ('Confirmada', 'Anulada'))}
                ORDER BY r.id_recepcion DESC
            """, (tenant_id, tenant_id, *params_rango(rango)))
            recepciones = cursor.fetchall()

        return render_template('recepciones.html', recepciones=recepciones, rango=rango)
    finally:
        conn.close()


# ============================================================================
# NUEVA RECEPCIÓN — formulario de cabecera
# ============================================================================
@recepciones_bp.route('/recepciones/nueva')
def nueva():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, codigo, razonsocial FROM proveedores WHERE activo = 1 AND (%s IS NULL OR proveedores.tenant_id = %s) ORDER BY razonsocial",
                (tenant_id, tenant_id)
            )
            proveedores = cursor.fetchall()

            cursor.execute(f"""
                SELECT u.id, u.codigo, u.descipcion AS nombre, t.{quote('descripcion')} AS tipo
                FROM ubicaciones u
                JOIN tipoubicacion t ON u.tipoubicacion = t.id
                WHERE t.operacion = 'R' AND u.activo = 1 AND (%s IS NULL OR u.tenant_id = %s)
                ORDER BY u.codigo
            """, (tenant_id, tenant_id))
            ubicaciones_recep = cursor.fetchall()

        ultima_ubicacion = session.get('ultima_ubicacion_recepcion')

        return render_template('recepciones_nueva.html',
                               proveedores=proveedores,
                               ubicaciones_recep=ubicaciones_recep,
                               ubicacion_default=ultima_ubicacion,
                               hoy=datetime.now().strftime('%Y-%m-%d'))
    finally:
        conn.close()


# ============================================================================
# GUARDAR CABECERA
# ============================================================================
@recepciones_bp.route('/recepciones/guardar', methods=['POST'])
def guardar():
    d = request.form
    tenant_id = get_tenant_filter()

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            id_proveedor = _proveedor(cursor, d.get('id_proveedor'), tenant_id)
            id_ubicacion_recep = _ubicacion(cursor, d.get('id_ubicacion_recep'), tenant_id, 'ubicación de recepción',
                                            de_recepcion=True)
            id_destino = (_destino(cursor, d.get('id_ubicacion_destino'), tenant_id, id_ubicacion_recep)
                          if (d.get('id_ubicacion_destino') or '').strip() else None)

            referencia = referencia_externa(d.get('referencia_externa'))
            referencia_libre(cursor, id_proveedor, referencia, tenant_id)

            usuario = session.get('nombre', 'sistema')

            numero, id_recepcion, contenedor = crear_cabecera_recepcion(
                cursor, tenant_id, id_proveedor, referencia, id_ubicacion_recep, id_destino,
                (d.get('observaciones') or '').strip() or None, usuario)
            conn.commit()
            session['ultima_ubicacion_recepcion'] = d.get('id_ubicacion_recep')
            if d.get('redirect_to') == 'listar':
                flash(f"Recepción {numero} creada — contenedor {contenedor}.", "success")
                return redirect(url_for('recepciones.listar'))
            flash(f"Recepción {numero} creada — contenedor {contenedor}. Agregue los materiales.", "success")
            return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), "danger")
        return redirect(url_for('recepciones.nueva'))
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            flash("No se pudo crear la recepción: hubo demasiadas altas a la vez. Volver a intentar.", "danger")
        else:
            flash(error_interno("Error al crear la recepción", e), "danger")
        return redirect(url_for('recepciones.nueva'))
    finally:
        conn.close()


# ============================================================================
# VER / GESTIONAR RECEPCIÓN
# ============================================================================
@recepciones_bp.route('/recepciones/ver/<int:id_recepcion>')
def ver(id_recepcion):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT r.*, p.razonsocial AS proveedor_nombre, p.codigo AS proveedor_codigo,
                       ur.codigo AS ubicacion_recep_codigo, ur.descipcion AS ubicacion_recep_nombre,
                       ud.id AS ubicacion_dest_id,
                       ud.codigo AS ubicacion_dest_codigo, ud.descipcion AS ubicacion_dest_nombre
                FROM recepciones_cabecera r
                JOIN proveedores p ON r.id_proveedor = p.id
                JOIN ubicaciones ur ON r.id_ubicacion_recep = ur.id
                LEFT JOIN ubicaciones ud ON r.id_ubicacion_destino = ud.id
                WHERE r.id_recepcion = %s AND (%s IS NULL OR r.tenant_id = %s)
            """, (id_recepcion, tenant_id, tenant_id))
            recepcion = cursor.fetchone()

            if not recepcion:
                flash("Recepción no encontrada.", "danger")
                return redirect(url_for('recepciones.listar'))

            cursor.execute("""
                SELECT d.*, m.codigo AS material_codigo, m.nombre AS material_nombre,
                       COALESCE(m.trazabilidad, 'ninguna') AS trazabilidad, mp.codigo_referencia_prov,
                       un.nombre AS unidad_nombre
                FROM recepciones_detalle d
                JOIN materiales m ON d.id_material = m.id
                LEFT JOIN material_proveedor mp
                       ON mp.id_material = m.id AND mp.id_proveedor = %s
                LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
                WHERE d.id_recepcion = %s
                  AND (%s IS NULL OR d.tenant_id = %s)
                ORDER BY d.id_detalle
            """, (recepcion['id_proveedor'], id_recepcion, tenant_id, tenant_id))
            detalle = cursor.fetchall()

            # Materiales disponibles del proveedor para el selector
            cursor.execute("""
                SELECT m.id, m.codigo, m.nombre,
                       COALESCE(m.codigo_barras, '') AS codigo_barras,
                       mp.codigo_referencia_prov,
                       un.nombre AS unidad_nombre, COALESCE(m.trazabilidad, 'ninguna') AS trazabilidad
                FROM materiales m
                JOIN material_proveedor mp ON m.id = mp.id_material
                LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
                WHERE mp.id_proveedor = %s AND m.activo = 1 AND (%s IS NULL OR m.tenant_id = %s)
                ORDER BY m.nombre
            """, (recepcion['id_proveedor'], tenant_id, tenant_id))
            materiales = cursor.fetchall()

            # Ubicaciones para el modal de cierre: solo de almacenamiento.
            # La operación del tipo es la única regla: 'R' es recepción y 'S' es salida.
            cursor.execute(f"""
                SELECT u.id, u.codigo, u.descipcion AS nombre, t.{quote('descripcion')} AS tipo
                FROM ubicaciones u
                JOIN tipoubicacion t ON u.tipoubicacion = t.id
                WHERE u.activo = 1 AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S')
                  AND (%s IS NULL OR u.tenant_id = %s)
                ORDER BY u.codigo
            """, (tenant_id, tenant_id))
            ubicaciones_destino = cursor.fetchall()

            # Cierre con traslado: la ubicación propuesta para cada contenedor (y para todos juntos)
            # y los valores de los filtros del buscador (modules/destinos.py)
            sugerencias, filtros_destino = {}, None
            if recepcion['estado'] == 'Abierta' and any(float(d['cantidad_recibida'] or 0) > 0 for d in detalle):
                from modules import destinos  # destinos importa de este módulo
                cargas = destinos.carga_por_contenedor(cursor, recepcion, tenant_id)
                for clave, carga in [('', destinos.sumar_cargas(cargas.values())), *cargas.items()]:
                    sugerencias[clave] = {'ubicacion': destinos.sugerida(cursor, tenant_id, carga,
                                                                          recepcion['id_ubicacion_recep']),
                                          'carga': destinos.resumen_carga(carga)}
                filtros_destino = destinos.opciones_filtros(cursor, tenant_id)
            equipos_vlm = vlm.equipos(cursor, tenant_id) if recepcion['estado'] == 'Abierta' else []
            guardados_vlm = vlm.guardados_de_recepcion(cursor, id_recepcion, tenant_id)

            # OMC de la recepción: una por cada destino elegido al cerrar
            cursor.execute("""
                SELECT o.id_omc, o.numero, o.estado, u.codigo AS destino_codigo
                FROM omc o
                LEFT JOIN ubicaciones u ON u.id = o.id_ubicacion_destino
                WHERE o.id_recepcion = %s AND (%s IS NULL OR o.tenant_id = %s)
                ORDER BY o.id_omc
            """, (id_recepcion, tenant_id, tenant_id))
            omcs_relacionadas = cursor.fetchall()

        return render_template('recepciones_ver.html',
                               recepcion=recepcion,
                               detalle=detalle,
                               materiales=materiales,
                               contenedores=contenedores_items(detalle, recepcion),
                               ubicaciones_destino=ubicaciones_destino,
                               sugerencias_destino=sugerencias,
                               filtros_destino=filtros_destino,
                               equipos_vlm=equipos_vlm,
                               guardados_vlm=guardados_vlm,
                               omcs_relacionadas=omcs_relacionadas)
    finally:
        conn.close()


# ============================================================================
# BÚSQUEDA DE MATERIALES (AJAX)
# ============================================================================
def _iguala_codigo(columna):
    """Condición SQL: la columna es el código leído, también sin los ceros a la izquierda.

    Un lector puede devolver un UPC-A de 12 dígitos para un EAN-13 guardado con un 0 adelante
    (o al revés): comparando sin ceros iniciales los dos coinciden. Usa dos parámetros.
    """
    return f"({columna} = %s OR (%s <> '' AND TRIM(LEADING '0' FROM {columna}) = %s))"


def buscar_material_por_codigo(cursor, codigo, id_proveedor, tenant_id):
    """Material a recibir por un código exacto. Devuelve (material, mensaje).

    Acepta el código interno, el código de barras del material o de una presentación activa
    (caja, bulto: `presentacion` dice cuál y cuántas unidades trae), el código del proveedor de
    la recepción y los códigos alternativo y de proveedor del material. Si el código existe pero
    el material no se puede recibir (no está asignado al proveedor o está inactivo), material es
    None y el mensaje explica por qué.
    """
    codigo = (codigo or '').strip()
    if not codigo:
        return None, 'Falta el código.'
    sin_ceros = codigo.lstrip('0') if codigo.isdigit() else ''
    cursor.execute(f"""
        SELECT m.id, m.codigo, m.nombre, COALESCE(m.codigo_barras, '') AS codigo_barras,
               mp.codigo_referencia_prov, un.nombre AS unidad_nombre, m.activo, m.trazabilidad,
               CASE WHEN mp.id_material IS NULL THEN 0 ELSE 1 END AS del_proveedor,
               pr.nombre AS presentacion_nombre, pr.cantidad_unidades AS presentacion_unidades,
               CASE WHEN m.codigo = %s THEN 0
                    WHEN {_iguala_codigo('m.codigo_barras')} THEN 1
                    WHEN pr.id IS NOT NULL THEN 2
                    WHEN mp.codigo_referencia_prov = %s THEN 3
                    ELSE 4 END AS prioridad
        FROM materiales m
        LEFT JOIN material_proveedor mp ON mp.id_material = m.id AND mp.id_proveedor = %s
        LEFT JOIN material_presentaciones pr ON pr.id_material = m.id AND pr.activo = 1
             AND {_iguala_codigo('pr.codigo_barras')}
        LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
        WHERE (%s IS NULL OR m.tenant_id = %s)
          AND (m.codigo = %s OR {_iguala_codigo('m.codigo_barras')} OR pr.id IS NOT NULL
               OR mp.codigo_referencia_prov = %s OR m.codigo_alternativo = %s OR m.codigo_proveedor = %s)
        ORDER BY del_proveedor DESC, m.activo DESC, prioridad, m.id
        {limit_sql(1)}
    """, (codigo, codigo, sin_ceros, sin_ceros, codigo, id_proveedor, codigo, sin_ceros, sin_ceros,
          tenant_id, tenant_id, codigo, codigo, sin_ceros, sin_ceros, codigo, codigo, codigo))
    fila = cursor.fetchone()
    if not fila:
        return None, (f'No hay ningún material con el código «{codigo}» (código, código de barras, '
                      'presentación ni código del proveedor).')
    nombre = f"{fila['codigo']} — {fila['nombre']}"
    if not fila['del_proveedor']:
        return None, (f'El código «{codigo}» es del material {nombre}, que no está asignado a este proveedor. '
                      'Asignalo en Materiales (pestaña Proveedores) para poder recibirlo.')
    if not fila['activo']:
        return None, f'El material {nombre} está inactivo: reactivalo en Materiales para poder recibirlo.'
    material = {k: fila[k] for k in ('id', 'codigo', 'nombre', 'codigo_barras', 'codigo_referencia_prov',
                                      'unidad_nombre')}
    material['trazabilidad'] = trazabilidad_de(fila)
    material['presentacion'] = material['presentacion_unidades'] = None
    if fila['presentacion_nombre']:
        unidades = float(fila['presentacion_unidades']) if fila['presentacion_unidades'] is not None else None
        material['presentacion_unidades'] = unidades
        material['presentacion'] = f"{fila['presentacion_nombre']} ({f'{unidades:g}' if unidades else '?'} u.)"
    return material, None


@recepciones_bp.route('/recepciones/buscar_destinos/<int:id_recepcion>')
def buscar_destinos(id_recepcion):
    """Ubicaciones de almacenamiento para un contenedor (o todos, sin `contenedor`) al cerrar con traslado.

    Filtros por query string: q, zona, tipo_almacenamiento, pasillo, estante, nivel, solo_con_lugar,
    mismo_material (ver modules/destinos.py).
    """
    from modules import destinos  # destinos importa de este módulo
    tenant_id = get_tenant_filter()
    contenedor = request.args.get('contenedor', '').strip().upper()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""SELECT id_recepcion, id_contenedor, id_ubicacion_recep FROM recepciones_cabecera
                              WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)""",
                           (id_recepcion, tenant_id, tenant_id))
            recepcion = cursor.fetchone()
            if not recepcion:
                return jsonify({'error': 'La recepción no existe.'}), 404
            cargas = destinos.carga_por_contenedor(cursor, recepcion, tenant_id)
            carga = cargas.get(contenedor) if contenedor else destinos.sumar_cargas(cargas.values())
            lista, total = destinos.candidatas(cursor, tenant_id, carga, recepcion['id_ubicacion_recep'],
                                               request.args.to_dict())
            return jsonify({'ubicaciones': lista, 'total': total, 'limite': destinos.LIMITE,
                            'carga': destinos.resumen_carga(carga)})
    except Exception as e:
        return jsonify({'error': error_interno('No se pudieron buscar las ubicaciones', e)}), 500
    finally:
        conn.close()


@recepciones_bp.route('/recepciones/buscar_materiales/<int:id_proveedor>')
def buscar_materiales(id_proveedor):
    q = request.args.get('q', '').strip()
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            like = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            # Lo que coincide exacto (un código leído o escrito completo) va primero
            cursor.execute(f"""
                SELECT m.id, m.codigo, m.nombre,
                       COALESCE(m.codigo_barras, '') AS codigo_barras,
                       mp.codigo_referencia_prov,
                       un.nombre AS unidad_nombre, COALESCE(m.trazabilidad, 'ninguna') AS trazabilidad
                FROM materiales m
                JOIN material_proveedor mp ON m.id = mp.id_material
                LEFT JOIN unidades_medida un ON m.unidad_medida_id = un.id_unidad
                WHERE mp.id_proveedor = %s AND m.activo = 1 AND (%s IS NULL OR m.tenant_id = %s)
                  AND (m.nombre LIKE %s OR m.codigo LIKE %s OR m.codigo_barras LIKE %s
                       OR mp.codigo_referencia_prov LIKE %s OR m.codigo_alternativo LIKE %s
                       OR m.codigo_proveedor LIKE %s
                       OR EXISTS (SELECT 1 FROM material_presentaciones pr
                                  WHERE pr.id_material = m.id AND pr.activo = 1 AND pr.codigo_barras LIKE %s))
                ORDER BY CASE WHEN m.codigo = %s OR m.codigo_barras = %s OR mp.codigo_referencia_prov = %s
                              THEN 0 ELSE 1 END, m.nombre
                {limit_sql(20)}
            """, (id_proveedor, tenant_id, tenant_id, like, like, like, like, like, like, like, q, q, q))
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


@recepciones_bp.route('/recepciones/buscar_barcode/<int:id_proveedor>')
def buscar_barcode(id_proveedor):
    """Búsqueda exacta por código (lector o Enter en el buscador): el material o {error: motivo}."""
    barcode = request.args.get('barcode', '').strip()
    if not barcode:
        return jsonify({})
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            material, mensaje = buscar_material_por_codigo(cursor, barcode, id_proveedor, tenant_id)
        return jsonify(material or {'error': mensaje})
    finally:
        conn.close()


# ============================================================================
# BÚSQUEDA DE UBICACIONES (AJAX)
# ============================================================================
@recepciones_bp.route('/recepciones/buscar_ubicaciones')
def buscar_ubicaciones():
    q = request.args.get('q', '').strip()
    tipo = request.args.get('tipo', '')  # 'recep' filtra solo tipo Recepcion
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            like = f'%{q}%'
            if tipo == 'recep':
                cursor.execute(f"""
                    SELECT u.id, u.codigo, u.descipcion AS nombre, t.{quote('descripcion')} AS tipo
                    FROM ubicaciones u
                    JOIN tipoubicacion t ON u.tipoubicacion = t.id
                    WHERE t.operacion = 'R' AND u.activo = 1
                      AND (u.codigo LIKE %s OR u.descipcion LIKE %s)
                      AND (%s IS NULL OR u.tenant_id = %s)
                    ORDER BY u.codigo
                    {limit_sql(20)}
                """, (like, like, tenant_id, tenant_id))
            else:
                cursor.execute(f"""
                    SELECT u.id, u.codigo, u.descipcion AS nombre, t.{quote('descripcion')} AS tipo
                    FROM ubicaciones u
                    JOIN tipoubicacion t ON u.tipoubicacion = t.id
                    WHERE (u.codigo LIKE %s OR u.descipcion LIKE %s) AND u.activo = 1
                      AND (%s IS NULL OR u.tenant_id = %s)
                    ORDER BY u.codigo
                    {limit_sql(20)}
                """, (like, like, tenant_id, tenant_id))
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


# ============================================================================
# GUARDAR ÍTEM (AJAX)
# ============================================================================
@recepciones_bp.route('/recepciones/guardar_item', methods=['POST'])
def guardar_item():
    d = request.json or {}
    id_recepcion  = _id(d.get('id_recepcion'))
    id_material   = _id(d.get('id_material'))
    observaciones = (d.get('observaciones') or '').strip() or None
    id_detalle    = _id(d.get('id_detalle'))
    tenant_id = get_tenant_filter()

    conn = get_db_connection()
    try:
        renglon = _renglon(d)
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT estado, id_proveedor, id_contenedor FROM recepciones_cabecera "
                "WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            rec = cursor.fetchone()
            if not rec or rec['estado'].upper() != 'ABIERTA':
                return jsonify({"ok": False, "msg": "La recepción no está Abierta."})
            contenedor = contenedor_item(d.get('id_contenedor'), rec)
            validar_contenedor_item(cursor, contenedor, id_recepcion, tenant_id)

            if id_detalle:
                cursor.execute("SELECT id_material FROM recepciones_detalle WHERE id_detalle = %s AND id_recepcion = %s",
                               (id_detalle, id_recepcion))
                actual = cursor.fetchone()
                if not actual:
                    raise DatoInvalido('El renglón que se intenta modificar no existe.')
                _material_del_proveedor(cursor, actual['id_material'], rec['id_proveedor'], tenant_id, renglon,
                                        id_detalle)
                material_unico_en_contenedor(cursor, id_recepcion, actual['id_material'], contenedor, id_detalle)
                cursor.execute("""
                    UPDATE recepciones_detalle
                    SET cantidad_esperada=%s, cantidad_recibida=%s, lote=%s,
                        fecha_vencimiento=%s, tipo_stock=%s, observaciones=%s, id_contenedor=%s
                    WHERE id_detalle=%s AND id_recepcion=%s
                """, (renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['lote'],
                      renglon['fecha_vencimiento'], renglon['tipo_stock'], observaciones,
                      contenedor, id_detalle, id_recepcion))
            else:
                if not id_material:
                    return jsonify({"ok": False, "msg": "Debe seleccionar un material."})
                _material_del_proveedor(cursor, id_material, rec['id_proveedor'], tenant_id, renglon)
                material_unico_en_contenedor(cursor, id_recepcion, id_material, contenedor)
                id_detalle = execute_insert(cursor, """
                    INSERT INTO recepciones_detalle
                        (id_recepcion, id_material, id_contenedor, lote, fecha_vencimiento,
                         cantidad_esperada, cantidad_recibida, tipo_stock, observaciones, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (id_recepcion, id_material, contenedor, renglon['lote'], renglon['fecha_vencimiento'],
                      renglon['cantidad_esperada'], renglon['cantidad_recibida'], renglon['tipo_stock'],
                      observaciones, tenant_id))

            conn.commit()
            return jsonify({"ok": True, "id_detalle": id_detalle})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({"ok": False, "msg": str(e)})
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            return jsonify({"ok": False, "msg": "Ese material ya está cargado en ese contenedor de la recepción."})
        return jsonify({"ok": False, "msg": error_interno("No se pudo guardar el renglón", e)})
    finally:
        conn.close()


# ============================================================================
# ELIMINAR ÍTEM (AJAX)
# ============================================================================
@recepciones_bp.route('/recepciones/eliminar_item/<int:id_detalle>', methods=['POST'])
def eliminar_item(id_detalle):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT r.estado FROM recepciones_detalle d
                JOIN recepciones_cabecera r ON d.id_recepcion = r.id_recepcion
                WHERE d.id_detalle = %s AND (%s IS NULL OR r.tenant_id = %s)
            """, (id_detalle, tenant_id, tenant_id))
            row = cursor.fetchone()
            if not row or row['estado'].upper() != 'ABIERTA':
                return jsonify({"ok": False, "msg": "No se puede eliminar."})

            cursor.execute("DELETE FROM recepciones_detalle WHERE id_detalle = %s AND (%s IS NULL OR tenant_id = %s)", (id_detalle, tenant_id, tenant_id))
            conn.commit()
            return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "msg": error_interno("No se pudo eliminar el renglón", e)})
    finally:
        conn.close()


# ============================================================================
# CERRAR RECEPCIÓN — impacta stockcontable
# ============================================================================
@recepciones_bp.route('/recepciones/cerrar/<int:id_recepcion>', methods=['POST'])
def cerrar(id_recepcion):
    """Cierra una recepción Abierta y define qué pasa con el material recibido.

    Modos (campo `modo` del formulario):
      * 'recepcion': el stock queda Disponible en la ubicación de recepción, sin OMC.
      * 'almacenamiento': se mueve a una ubicación de almacenamiento. El stock
        queda Entrando en el destino y se genera una OMC Pendiente para confirmar
        el traslado (mismo circuito que la confirmación de entrada).
      * 'vlm' (solo la web): se guarda en los compartimentos de un VLM o carrusel (`equipo`);
        se genera un guardado que el operario confirma bandeja por bandeja (modules/vlm.py).
    """
    modo = (request.form.get('modo') or '').strip().lower()
    if modo not in (*MODOS_CIERRE, 'vlm'):
        flash("Debe elegir si el material queda en la ubicación de recepción o se mueve a una de almacenamiento.", "warning")
        return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM recepciones_cabecera WHERE id_recepcion = %s AND estado = 'Abierta' AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            recepcion = cursor.fetchone()
            if not recepcion:
                flash("La recepción no existe o ya no está Abierta.", "danger")
                return redirect(url_for('recepciones.listar'))

            cursor.execute("""
                SELECT * FROM recepciones_detalle
                WHERE id_recepcion = %s AND cantidad_recibida > 0
                  AND (%s IS NULL OR tenant_id = %s)
                ORDER BY id_detalle
            """, (id_recepcion, tenant_id, tenant_id))
            items = cursor.fetchall()
            if not items:
                flash("No hay ítems con cantidad recibida para cerrar la recepción.", "warning")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

            try:
                destinos = (destinos_almacenamiento(request.form, items, recepcion, cursor, tenant_id)
                            if modo == 'almacenamiento' else {})
            except DatoInvalido as e:
                flash(str(e), "danger")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

            ahora = datetime.now()
            usuario = session.get('nombre', 'sistema')
            if modo == 'vlm':
                equipo = (request.form.get('equipo') or '').strip().upper()
                if not equipo:
                    flash("Elegí el VLM o carrusel donde se guarda el material.", "warning")
                    return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
                try:
                    numero, id_guardado = vlm.cerrar_en_vlm(
                        cursor, conn, recepcion, items, equipo, tenant_id, ahora, usuario,
                        lambda item: contenedor_item(item.get('id_contenedor'), recepcion))
                except DatoInvalido as e:
                    conn.rollback()
                    flash(str(e), "danger")
                    return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
                conn.commit()
                flash(f"Recepción {recepcion['numero']} cerrada. Guardado {numero} en {equipo}: llamá cada bandeja "
                      "y confirmá lo que guardás.", "success")
                return redirect(url_for('recepciones.guardado_vlm', id_recepcion=id_recepcion, id_guardado=id_guardado))
            if modo == 'recepcion':
                cerrar_en_recepcion(cursor, conn, recepcion, items, tenant_id, ahora, usuario)
                conn.commit()
                flash(
                    f"Recepción {recepcion['numero']} cerrada. "
                    f"{len(items)} ítem(s) con stock Disponible en la ubicación de recepción.",
                    "success"
                )
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

            numeros = [o['numero'] for o in cerrar_en_almacenamiento(cursor, conn, recepcion, items, destinos,
                                                                     tenant_id, ahora, usuario)]
            conn.commit()
            omcs = (f"OMC {numeros[0]} generada para confirmar el traslado." if len(numeros) == 1 else
                    f"{len(numeros)} OMCs generadas ({', '.join(numeros)}) para confirmar los traslados.")
            flash(
                f"Recepción {recepcion['numero']} cerrada. "
                f"{len(items)} ítem(s) registrado(s). {omcs}",
                "success"
            )
            return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

    except Exception as e:
        conn.rollback()
        flash(error_interno("Error al cerrar la recepción (sin cambios guardados)", e), "danger")
        return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
    finally:
        conn.close()


# ============================================================================
# GUARDADO EN VLM / CARRUSEL (bajo /recepciones/cerrar/*: lo hace quien puede cerrar)
# ============================================================================
@recepciones_bp.route('/recepciones/cerrar/<int:id_recepcion>/vlm/<int:id_guardado>')
def guardado_vlm(id_recepcion, id_guardado):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cabecera, bandejas = vlm.guardado(cursor, id_guardado, tenant_id)
            if not cabecera or cabecera['id_recepcion'] != id_recepcion:
                flash("El guardado no existe.", "danger")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
            equipo = vlm_guardado_plc.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            con_plc = _estado_guardado_plc(cursor, cabecera, tenant_id, equipo) if equipo else None
        return render_template('recepciones_vlm.html', guardado=cabecera, bandejas=bandejas, equipo=equipo,
                               con_plc=con_plc, modos=vlm_guardado_plc.MODOS_VALIDAR)
    finally:
        conn.close()


def _estado_guardado_plc(cursor, cabecera, tenant_id, equipo):
    conexion = vlm_equipos.resumen_conexion(equipo, vlm_equipos.fila_estado(cursor, equipo['id']))
    return vlm_guardado_plc.estado_pantalla(cursor, cabecera, tenant_id, equipo, conexion)


def _cabecera_guardado(cursor, id_recepcion, id_guardado, tenant_id):
    cursor.execute("""SELECT * FROM vlm_guardados WHERE id_guardado = %s AND id_recepcion = %s
                        AND (%s IS NULL OR tenant_id = %s)""", (id_guardado, id_recepcion, tenant_id, tenant_id))
    cabecera = cursor.fetchone()
    if not cabecera:
        raise DatoInvalido('El guardado no existe.')
    return cabecera


@recepciones_bp.route('/recepciones/cerrar/<int:id_recepcion>/vlm/<int:id_guardado>/estado')
def guardado_vlm_estado(id_recepcion, id_guardado):
    """Estado del guardado con el PLC (la pantalla lo consulta cada segundo y medio)."""
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cabecera = _cabecera_guardado(cursor, id_recepcion, id_guardado, tenant_id)
            equipo = vlm_guardado_plc.equipo_conectable(cursor, tenant_id, cabecera['equipo'])
            if not equipo:
                return jsonify({'ok': False, 'msg': 'El equipo no está conectado a su PLC.'}), 400
            return jsonify({'ok': True, **_estado_guardado_plc(cursor, cabecera, tenant_id, equipo)})
    except DatoInvalido as e:
        return jsonify({'ok': False, 'msg': str(e)}), 404
    finally:
        conn.close()


@recepciones_bp.route('/recepciones/cerrar/<int:id_recepcion>/vlm/<int:id_guardado>/equipo', methods=['POST'])
def guardado_vlm_equipo(id_recepcion, id_guardado):
    """Usar el equipo ({accion: 'iniciar', boca, modo}) o volver al modo manual ({accion: 'dejar'})."""
    d = request.get_json(silent=True) or {}
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _cabecera_guardado(cursor, id_recepcion, id_guardado, tenant_id)
            if d.get('accion') == 'dejar':
                vlm_guardado_plc.dejar(cursor, id_guardado, tenant_id)
            else:
                vlm_guardado_plc.iniciar(cursor, id_guardado, tenant_id, d.get('boca'), str(d.get('modo') or ''),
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


@recepciones_bp.route('/recepciones/cerrar/<int:id_recepcion>/vlm/<int:id_guardado>/guardar', methods=['POST'])
def guardar_vlm(id_recepcion, id_guardado):
    """Confirma un renglón del guardado: {id_detalle, modo: 'caja' | 'vaciar'}."""
    d = request.json or {}
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""SELECT 1 FROM vlm_guardados_detalle dd JOIN vlm_guardados g ON g.id_guardado = dd.id_guardado
                              WHERE dd.id = %s AND g.id_guardado = %s AND g.id_recepcion = %s
                                AND (%s IS NULL OR g.tenant_id = %s)""",
                           (_id(d.get('id_detalle')), id_guardado, id_recepcion, tenant_id, tenant_id))
            if not cursor.fetchone():
                return jsonify({'ok': False, 'msg': 'El renglón no es de este guardado.'})
            estado = vlm.guardar_renglon(cursor, conn, _id(d.get('id_detalle')), str(d.get('modo') or ''),
                                         tenant_id, session.get('nombre', 'sistema'), datetime.now())
            conn.commit()
            return jsonify({'ok': True, **estado})
    except DatoInvalido as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': str(e)})
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'msg': error_interno('No se pudo registrar el guardado', e)})
    finally:
        conn.close()


# ============================================================================
# ELIMINAR RECEPCIÓN (solo Abierta sin materiales)
# ============================================================================
@recepciones_bp.route('/recepciones/eliminar/<int:id_recepcion>', methods=['POST'])
def eliminar(id_recepcion):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT numero, estado FROM recepciones_cabecera WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            rec = cursor.fetchone()
            if not rec or rec['estado'].upper() != 'ABIERTA':
                flash("Solo se pueden eliminar recepciones Abiertas.", "warning")
                return redirect(url_for('recepciones.listar'))

            cursor.execute(
                "SELECT COUNT(*) AS total FROM recepciones_detalle WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            if cursor.fetchone()['total'] > 0:
                flash("No se puede eliminar: la recepción tiene materiales asignados.", "danger")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

            cursor.execute(
                "DELETE FROM recepciones_cabecera WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            conn.commit()
            flash(f"Recepción {rec['numero']} eliminada.", "success")
    except Exception as e:
        conn.rollback()
        flash(error_interno("No se pudo eliminar la recepción", e), "danger")
    finally:
        conn.close()
    return redirect(url_for('recepciones.listar'))


@recepciones_bp.route('/recepciones/confirmar_stock/<int:id_recepcion>', methods=['POST'])
def confirmar_stock(id_recepcion):
    """Confirma la entrada de una recepción Cerrada que no tiene una OMC pendiente.

    Al cerrar una recepción se genera una OMC, y el stock se confirma confirmando
    esa OMC. Esta acción queda para las recepciones cerradas sin OMC (anteriores)
    o cuya OMC ya no está pendiente.
    """
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM recepciones_cabecera WHERE id_recepcion = %s AND estado = 'Cerrada' AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            recepcion = cursor.fetchone()
            if not recepcion:
                flash("La recepción no existe o no está en estado Cerrada.", "danger")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))

            # Con una OMC pendiente, confirmar desde acá dejaba el stock disponible en el destino sin
            # cerrar la OMC: si después se la anulaba, el stock quedaba también en el origen (duplicado).
            cursor.execute("SELECT numero FROM omc WHERE id_recepcion = %s AND estado = 'Pendiente'", (id_recepcion,))
            pendiente = cursor.fetchone()
            if pendiente:
                flash(f"La entrada de esta recepción se confirma confirmando la OMC {pendiente['numero']}.", "warning")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
            cursor.execute("SELECT id_guardado, numero FROM vlm_guardados WHERE id_recepcion = %s AND estado = 'Pendiente'",
                           (id_recepcion,))
            guardado = cursor.fetchone()
            if guardado:
                flash(f"La entrada de esta recepción se confirma guardando en el VLM / carrusel ({guardado['numero']}).",
                      "warning")
                return redirect(url_for('recepciones.guardado_vlm', id_recepcion=id_recepcion,
                                        id_guardado=guardado['id_guardado']))

            ahora = datetime.now()
            usuario = session.get('nombre', 'sistema')
            # Tomar la recepción antes de mover stock: una doble confirmación no lo pasa dos veces
            if not tomar_estado(cursor, 'recepciones_cabecera', 'id_recepcion', id_recepcion, 'Cerrada',
                                'Confirmada', tenant_id):
                conn.rollback()
                flash("La recepción ya fue confirmada por otro usuario.", "warning")
                return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))
            contenedores = contenedores_de_recepcion(cursor, recepcion, tenant_id)
            marcadores = ', '.join(['%s'] * len(contenedores))
            params = (*contenedores, tenant_id, tenant_id)

            cursor.execute(f"""
                SELECT IDContenedor, Material, Lote, TipoStock, Ubicacion,
                       SUM(StockEntrando) AS cantidad
                FROM stockcontable
                WHERE IDContenedor IN ({marcadores}) AND StockEntrando > 0
                  AND (%s IS NULL OR tenant_id = %s)
                GROUP BY IDContenedor, Ubicacion, Material, Lote, TipoStock
            """, params)
            movimientos = cursor.fetchall()

            cursor.execute(f"""
                UPDATE stockcontable
                SET StockTotal       = StockTotal + StockEntrando,
                    StockDisponible  = StockDisponible + StockEntrando,
                    StockEntrando    = 0,
                    UltimaEntrada    = %s,
                    UltimoMovimiento = %s,
                    UsuarioUltimoMov = %s
                WHERE IDContenedor IN ({marcadores}) AND StockEntrando > 0
                  AND (%s IS NULL OR tenant_id = %s)
            """, (ahora, ahora, usuario, *contenedores, tenant_id, tenant_id))
            filas = cursor.rowcount

            if movimientos:
                # El stock ya entró al destino: se quita el "saliendo" que quedaba en la ubicación de recepción
                cursor.execute(f"""DELETE FROM stockcontable
                                  WHERE IDContenedor IN ({marcadores}) AND Ubicacion = %s
                                    AND StockTotal = 0 AND StockEntrando = 0
                                    AND (%s IS NULL OR tenant_id = %s)""",
                               (*contenedores, recepcion['id_ubicacion_recep'], tenant_id, tenant_id))
                cursor.execute(f"""UPDATE stockcontable SET StockSaliendo = 0
                                  WHERE IDContenedor IN ({marcadores}) AND Ubicacion = %s
                                    AND (%s IS NULL OR tenant_id = %s)""",
                               (*contenedores, recepcion['id_ubicacion_recep'], tenant_id, tenant_id))
                destino = movimientos[0]['Ubicacion']
            else:
                # Sin stock por entrar (su OMC se anuló): la mercadería quedó en la ubicación de recepción
                destino = recepcion['id_ubicacion_recep']

            for mov in movimientos:
                registrar_movimiento(
                    conn, tenant_id=tenant_id, accion='CONFIRMAR_RECEPCION', usuario=usuario,
                    modulo='recepciones', id_ubicacion=mov['Ubicacion'],
                    id_material=mov['Material'], id_contenedor=mov['IDContenedor'],
                    lote=mov['Lote'], tipo_stock=mov['TipoStock'], cantidad=mov['cantidad'],
                    detalle=f"Stock pasó a Disponible (recepción {recepcion['numero']})")

            cursor.execute(
                "UPDATE recepciones_cabecera SET id_ubicacion_destino = %s WHERE id_recepcion = %s",
                (destino, id_recepcion)
            )

            conn.commit()
            if movimientos:
                flash(f"Entrada confirmada. {filas} registro(s) de stock pasaron a Disponible.", "success")
            else:
                flash("Recepción confirmada: la mercadería quedó disponible en la ubicación de recepción.", "success")

    except Exception as e:
        conn.rollback()
        flash(error_interno("Error al confirmar la entrada", e), "danger")
    finally:
        conn.close()

    return redirect(url_for('recepciones.ver', id_recepcion=id_recepcion))


# ============================================================================
# ANULAR RECEPCIÓN
# ============================================================================
@recepciones_bp.route('/recepciones/anular/<int:id_recepcion>', methods=['POST'])
def anular(id_recepcion):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT numero, estado FROM recepciones_cabecera WHERE id_recepcion = %s AND (%s IS NULL OR tenant_id = %s)",
                (id_recepcion, tenant_id, tenant_id)
            )
            rec = cursor.fetchone()
            if not rec or rec['estado'].upper() != 'ABIERTA':
                flash("Solo se pueden anular recepciones Abiertas.", "warning")
                return redirect(url_for('recepciones.listar'))

            usuario = session.get('nombre', 'sistema')
            if not tomar_estado(cursor, 'recepciones_cabecera', 'id_recepcion', id_recepcion, 'Abierta',
                                'Anulada', tenant_id, fecha_cierre=datetime.now(), usuario_cierre=usuario):
                conn.rollback()
                flash(f"La recepción {rec['numero']} ya no está Abierta: la procesó otro usuario.", "warning")
                return redirect(url_for('recepciones.listar'))
            conn.commit()
            flash(f"Recepción {rec['numero']} anulada.", "success")
    except Exception as e:
        conn.rollback()
        flash(error_interno("No se pudo anular la recepción", e), "danger")
    finally:
        conn.close()
    return redirect(url_for('recepciones.listar'))


# ============================================================================
# IMPORTAR RECEPCIONES
# ============================================================================
_CAMPOS_IMPORT_REC = [
    'agrupador', 'proveedor_codigo', 'referencia_externa', 'ubicacion_recep', 'ubicacion_destino',
    'observaciones', 'material_codigo', 'contenedor', 'lote', 'fecha_vencimiento', 'cantidad', 'tipo_stock'
]
_EJEMPLO_IMPORT_REC = [
    'LOTE-2024-001', 'PROV001', 'R-0001-00012345', 'UB-RECEP', 'UB-DEPOSITO',
    'Importación masiva', 'MAT001', '', 'UNICO', '', '100', 'Libre Venta'
]


@recepciones_bp.route('/recepciones/importar', methods=['POST'])
def importar():
    file = request.files.get('archivo')
    if not file or not file.filename:
        return jsonify({'error': 'No se proporcionó archivo'}), 400
    try:
        rows = parse_file(file, request.form.get('hoja'))
    except Exception as e:
        return jsonify({'error': error_archivo(e)}), 400

    grupos = OrderedDict()
    for i, row in enumerate(rows, 1):
        agrupador = str(row.get('agrupador', '') or '').strip() or f'__fila_{i}__'
        grupos.setdefault(agrupador, []).append((i, row))

    insertados, errores = 0, []
    conn = get_db_connection()
    try:
        usuario = session.get('nombre', 'sistema')
        anio = datetime.now().year
        tenant_id = get_tenant_filter()

        for agrupador, filas in grupos.items():
            # Cada grupo es una recepción: se verifica entero antes de guardar nada, y se guarda todo o nada
            fila_cabecera, primera = filas[0]
            errores_grupo = []
            id_recepcion = None
            try:
                with conn.cursor() as cursor:
                    cabecera = _cabecera_importada(cursor, primera, tenant_id)
                    lineas = []
                    vistos = set()
                    for fila_num, row in filas:
                        try:
                            linea = _linea_importada(cursor, row, cabecera['id_proveedor'], tenant_id)
                            if linea is None:
                                continue
                            if linea['contenedor']:
                                validar_contenedor_item(cursor, linea['contenedor'], 0, tenant_id)
                            # Las líneas sin contenedor van al principal, así que entre sí sí se repiten.
                            clave = (linea['contenedor'] or '__principal__', linea['id_material'])
                            if clave in vistos:
                                raise DatoInvalido(f'El material "{row.get("material_codigo")}" está repetido '
                                                   'en ese contenedor de la recepción. '
                                                   'Para recibirlo de nuevo, indique otro contenedor.')
                            vistos.add(clave)
                            if linea['serie']:      # un número de serie una sola vez en el archivo
                                clave_serie = ('serie', linea['id_material'], linea['lote'].upper())
                                if clave_serie in vistos:
                                    raise DatoInvalido(f'El número de serie {linea["lote"]} del material '
                                                       f'"{row.get("material_codigo")}" está repetido en el archivo.')
                                vistos.add(clave_serie)
                            lineas.append(linea)
                        except DatoInvalido as e:
                            errores_grupo.append({'fila': fila_num, 'codigo': agrupador, 'razon': str(e)})
                    if not lineas and not errores_grupo:
                        errores_grupo.append({'fila': fila_cabecera, 'codigo': agrupador,
                                              'razon': 'Ninguna línea de material válida'})
                    if errores_grupo:
                        errores.extend(errores_grupo)
                        continue

                    _, id_recepcion, contenedor_principal = crear_cabecera_recepcion(
                        cursor, tenant_id, cabecera['id_proveedor'], cabecera['referencia_externa'],
                        cabecera['id_ubicacion_recep'], cabecera['id_ubicacion_destino'], cabecera['observaciones'],
                        usuario, anio=anio)
                    for linea in lineas:
                        cursor.execute("""
                            INSERT INTO recepciones_detalle
                                (id_recepcion, id_material, id_contenedor, lote, fecha_vencimiento,
                                 cantidad_esperada, cantidad_recibida, tipo_stock, tenant_id)
                            VALUES (%s, %s, %s, %s, %s, %s, 0, %s, %s)
                        """, (id_recepcion, linea['id_material'],
                              contenedor_item(linea['contenedor'], {'id_contenedor': contenedor_principal}),
                              linea['lote'], linea['fecha_vencimiento'],
                              linea['cantidad_esperada'], linea['tipo_stock'], tenant_id))
                    insertados += 1
            except DatoInvalido as e:
                errores.append({'fila': fila_cabecera, 'codigo': agrupador, 'razon': str(e)})
            except Exception as e:
                # Lo que se haya llegado a guardar de este grupo no queda: la cabecera arrastra sus renglones
                if id_recepcion:
                    with conn.cursor() as cursor:
                        cursor.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (id_recepcion,))
                errores.append({'fila': fila_cabecera, 'codigo': agrupador, 'razon': razon_fila(e)})

        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({'error': error_interno('No se pudo importar el archivo', e)}), 500
    finally:
        conn.close()

    return jsonify({'insertados': insertados, 'omitidos': [], 'errores': errores})


def _por_codigo(cursor, tabla, columna_id, codigo, tenant_id):
    cursor.execute(f"SELECT {columna_id} AS id FROM {tabla} WHERE codigo = %s AND (%s IS NULL OR tenant_id = %s)",
                   (codigo, tenant_id, tenant_id))
    fila = cursor.fetchone()
    return fila['id'] if fila else None


def _cabecera_importada(cursor, row, tenant_id):
    """Proveedor y ubicaciones de un grupo del archivo (indicados por código), verificados."""
    proveedor_cod = str(row.get('proveedor_codigo', '') or '').strip()
    ubic_recep_cod = str(row.get('ubicacion_recep', '') or '').strip()
    ubic_dest_cod = str(row.get('ubicacion_destino', '') or '').strip()
    if not proveedor_cod:
        raise DatoInvalido('proveedor_codigo es obligatorio')
    if not ubic_recep_cod:
        raise DatoInvalido('ubicacion_recep es obligatorio')

    id_proveedor = _por_codigo(cursor, 'proveedores', 'id', proveedor_cod, tenant_id)
    if not id_proveedor:
        raise DatoInvalido(f'Proveedor "{proveedor_cod}" no encontrado')
    id_proveedor = _proveedor(cursor, id_proveedor, tenant_id)

    id_recep = _por_codigo(cursor, 'ubicaciones', 'id', ubic_recep_cod, tenant_id)
    if not id_recep:
        raise DatoInvalido(f'Ubicación recep "{ubic_recep_cod}" no encontrada')
    id_recep = _ubicacion(cursor, id_recep, tenant_id, 'ubicación de recepción', de_recepcion=True)

    id_destino = None
    if ubic_dest_cod:
        id_destino = _por_codigo(cursor, 'ubicaciones', 'id', ubic_dest_cod, tenant_id)
        if not id_destino:
            raise DatoInvalido(f'Ubicación destino "{ubic_dest_cod}" no encontrada')
        id_destino = _destino(cursor, id_destino, tenant_id, id_recep)
    referencia = referencia_externa(row.get('referencia_externa'))
    referencia_libre(cursor, id_proveedor, referencia, tenant_id)
    return {'id_proveedor': id_proveedor, 'id_ubicacion_recep': id_recep, 'id_ubicacion_destino': id_destino,
            'referencia_externa': referencia,
            'observaciones': str(row.get('observaciones', '') or '').strip() or None}


def _linea_importada(cursor, row, id_proveedor, tenant_id):
    """Renglón de un grupo del archivo, verificado; None si la fila no trae material."""
    material_cod = str(row.get('material_codigo', '') or '').strip()
    if not material_cod:
        return None
    id_material = _por_codigo(cursor, 'materiales', 'id', material_cod, tenant_id)
    if not id_material:
        raise DatoInvalido(f'Material "{material_cod}" no encontrado')
    # En el archivo la cantidad es la esperada; la recibida se carga al recibir
    linea = _renglon({**row, 'cantidad_esperada': row.get('cantidad')}, cantidad_recibida=None)
    material = _material_del_proveedor(cursor, id_material, id_proveedor, tenant_id, linea)
    return {**linea, 'id_material': id_material, 'serie': trazabilidad_de(material) == 'serie',
            'contenedor': contenedor_item(row.get('contenedor'))}


@recepciones_bp.route('/recepciones/plantilla/<formato>')
def plantilla(formato):
    if formato == 'csv':
        return plantilla_csv(_CAMPOS_IMPORT_REC, _EJEMPLO_IMPORT_REC, 'plantilla_recepciones.csv')
    elif formato == 'json':
        return plantilla_json(_CAMPOS_IMPORT_REC, _EJEMPLO_IMPORT_REC, 'plantilla_recepciones.json')
    elif formato == 'xlsx':
        return plantilla_xlsx(_CAMPOS_IMPORT_REC, _EJEMPLO_IMPORT_REC, 'plantilla_recepciones.xlsx')
    return 'Formato no válido', 400
