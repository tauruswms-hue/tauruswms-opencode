"""Cambios de estado protegidos contra el doble procesamiento.

Las confirmaciones y anulaciones leen el documento, controlan que esté en el
estado esperado y después mueven stock. Si dos pedidos llegan a la vez (doble
clic, web y móvil, reintento de la API), los dos pasan el control y el stock se
mueve dos veces.

`tomar_estado()` hace el cambio de estado *antes* de mover el stock, con el
estado esperado en el WHERE: el primer UPDATE bloquea la fila hasta el commit,
el segundo la vuelve a evaluar después, ya no la encuentra en el estado
esperado y no afecta ninguna fila. Quien recibe False tiene que hacer rollback
y avisar que otro usuario ya procesó el documento.
"""


class EstadoCambiado(Exception):
    """El documento ya no está en el estado esperado (lo procesó otro usuario)."""


def tomar_estado(cursor, tabla, columna_id, id_valor, desde, hasta, tenant_id=None, **extras):
    """Pasa el documento de `desde` (estado o tupla de estados) a `hasta`.

    `extras` son columnas que se actualizan junto con el estado (fecha y usuario
    de la operación). Devuelve True si el documento estaba en `desde` y quedó
    tomado por esta transacción; False si otro ya lo había cambiado.
    """
    desde = (desde,) if isinstance(desde, str) else tuple(desde)
    columnas = ['estado', *extras]
    asignaciones = ', '.join(f'{c} = %s' for c in columnas)
    marcas = ', '.join(['%s'] * len(desde))
    cursor.execute(
        f"UPDATE {tabla} SET {asignaciones} "
        f"WHERE {columna_id} = %s AND estado IN ({marcas}) "
        f"AND (%s IS NULL OR tenant_id = %s)",
        (hasta, *extras.values(), id_valor, *desde, tenant_id, tenant_id),
    )
    return cursor.rowcount == 1


def exigir_estado(cursor, tabla, columna_id, id_valor, desde, hasta, tenant_id=None, mensaje=None,
                  **extras):
    """Como `tomar_estado`, pero lanza EstadoCambiado (con `mensaje`) si el documento ya cambió."""
    if not tomar_estado(cursor, tabla, columna_id, id_valor, desde, hasta, tenant_id, **extras):
        raise EstadoCambiado(mensaje or 'El documento ya fue procesado por otro usuario.')
