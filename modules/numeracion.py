"""Numeración correlativa de documentos: REC-2026-00001, PED-..., OMC-..., INV-....

El número es el mayor ya usado con el prefijo del año, más uno, por tenant (la
clave única es número + tenant). Dos altas simultáneas pueden calcular el mismo
número: la base rechaza la segunda por clave duplicada y `insertar_numerado`
reintenta con el siguiente, así nunca le llega un error al usuario.

Por qué el reintento suma un salto en vez de volver a leer el máximo: dentro de
la transacción, MySQL (REPEATABLE READ) sigue viendo la foto tomada en la
primera lectura, sin el número que la otra operación acaba de grabar. Releer
daría el mismo número; sumarle el intento lleva al siguiente libre. Los
documentos que la propia transacción ya insertó sí se ven, así que varias OMC
de una misma operación salen correlativas sin saltos.
"""

import datetime
import logging

from modules.sql_dialect import cast_as_int, execute_insert, is_duplicate_key_error, substring_index

logger = logging.getLogger(__name__)

# tipo -> (tabla, columna del número, prefijo)
DOCUMENTOS = {
    'recepcion': ('recepciones_cabecera', 'numero', 'REC'),
    'pedido': ('pedidos_cabecera', 'nro_pedido', 'PED'),
    'omc': ('omc', 'numero', 'OMC'),
    'inventario': ('inventarios_cabecera', 'numero', 'INV'),
    'guardado_vlm': ('vlm_guardados', 'numero', 'GVL'),
    'picking_vlm': ('vlm_pickings', 'numero', 'PVL'),
}

INTENTOS = 10


def siguiente_numero(cursor, tipo, tenant_id, anio=None, salto=0):
    """Próximo número del documento `tipo` para el año (por defecto, el actual).

    Se busca por el prefijo del número (no por la fecha del documento): un
    documento fechado en otro año, o uno borrado, no hace repetir un número.
    """
    tabla, columna, prefijo = DOCUMENTOS[tipo]
    anio = anio or datetime.date.today().year
    inicio = f'{prefijo}-{anio}-'
    secuencia = cast_as_int(substring_index(columna, '-', -1))
    cursor.execute(f"SELECT MAX({secuencia}) AS max_seq FROM {tabla} "
                   f"WHERE {columna} LIKE %s AND (%s IS NULL OR tenant_id = %s)",
                   (inicio + '%', tenant_id, tenant_id))
    fila = cursor.fetchone()
    return f'{inicio}{int((fila or {}).get("max_seq") or 0) + 1 + salto:05d}'


def insertar_numerado(cursor, tipo, tenant_id, sql, params, anio=None):
    """Inserta la cabecera de un documento numerado; si otro tomó el número, prueba con el siguiente.

    `sql` es el INSERT con el número como **primer** parámetro; `params`, el
    resto. Devuelve `(numero, id)`. En MySQL una clave duplicada deshace solo
    esa sentencia: lo hecho antes en la transacción se conserva.
    """
    for salto in range(INTENTOS):
        numero = siguiente_numero(cursor, tipo, tenant_id, anio, salto)
        try:
            return numero, execute_insert(cursor, sql, (numero, *params))
        except Exception as e:
            if not is_duplicate_key_error(e) or salto == INTENTOS - 1:
                raise
            logger.info('Número %s tomado por otra operación; se prueba el siguiente.', numero)
    raise AssertionError('inalcanzable')
