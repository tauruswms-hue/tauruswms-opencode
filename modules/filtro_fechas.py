"""Rango de fechas de los listados (recepciones, pedidos, OMC, inventarios), aplicado en el servidor.

Los listados traen solo los documentos del rango Desde/Hasta (por defecto, los
últimos `dias_filtro_fechas` días del tenant) **más todos los que siguen
abiertos o pendientes**, sin importar la fecha: un documento sin terminar nunca
queda oculto por ser viejo. Así la consulta no crece con el historial.
"""

import datetime
import logging

from modules.db_config import _get_admin_connection

logger = logging.getLogger(__name__)

DIAS_POR_DEFECTO = 30


def dias_filtro_tenant(tenant_id):
    """Días del rango por defecto, configurados por tenant (`tenants.dias_filtro_fechas`)."""
    if tenant_id is None:
        return DIAS_POR_DEFECTO
    try:
        conn = _get_admin_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT dias_filtro_fechas FROM tenants WHERE id = %s", (tenant_id,))
                fila = cursor.fetchone()
        finally:
            conn.close()
    except Exception:
        logger.exception('No se pudo leer dias_filtro_fechas del tenant %s', tenant_id)
        return DIAS_POR_DEFECTO
    try:
        dias = int((fila or {}).get('dias_filtro_fechas') or DIAS_POR_DEFECTO)
    except (TypeError, ValueError):
        dias = DIAS_POR_DEFECTO
    return max(dias, 1)


def _fecha(valor):
    try:
        return datetime.date.fromisoformat(str(valor or '').strip())
    except ValueError:
        return None


def rango_listado(args, tenant_id, hoy=None):
    """Rango Desde/Hasta del listado, leído de `?desde=AAAA-MM-DD&hasta=AAAA-MM-DD`.

    Sin parámetros (o inválidos) usa hoy y hoy menos los días del tenant. Si
    vienen invertidos, los ordena. `hasta_exclusivo` es el día siguiente a
    `hasta`, para comparar igual una columna DATE o DATETIME:
    `fecha >= desde AND fecha < hasta_exclusivo`.
    """
    hoy = hoy or datetime.date.today()
    desde, hasta = _fecha(args.get('desde')), _fecha(args.get('hasta'))
    hasta = hasta or hoy
    desde = desde or hasta - datetime.timedelta(days=dias_filtro_tenant(tenant_id))
    if desde > hasta:
        desde, hasta = hasta, desde
    return {
        'desde': desde,
        'hasta': hasta,
        'hasta_exclusivo': hasta + datetime.timedelta(days=1),
        'desde_iso': desde.isoformat(),
        'hasta_iso': hasta.isoformat(),
        'desde_texto': desde.strftime('%d/%m/%Y'),
        'hasta_texto': hasta.strftime('%d/%m/%Y'),
    }


def condicion_rango(columna_fecha, columna_estado, estados_terminados):
    """SQL del filtro: en el rango, o todavía no terminado. Parámetros: `params_rango()`.

    Los estados terminados van como literales (constantes del código, no datos
    del usuario); cualquier otro estado, incluido uno nuevo, se considera
    pendiente y se muestra siempre.
    """
    lista = ', '.join(f"'{e}'" for e in estados_terminados)
    return (f"(({columna_fecha} >= %s AND {columna_fecha} < %s) "
            f"OR {columna_estado} NOT IN ({lista}))")


def params_rango(rango):
    return (rango['desde'], rango['hasta_exclusivo'])
