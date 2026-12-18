"""Conteo cíclico: cada ubicación con stock se cuenta cada N días, de a una tanda por día.

La empresa define N en el panel admin (parámetros, `tenants.conteo_ciclico_dias`; vacío =
apagado). Cada día corresponde contar ceil(ubicaciones con stock / N) ubicaciones: las que
hace más tiempo no se cuentan (nunca contadas primero). La tanda se arma como un inventario
común (origen 'ciclico'), que se cuenta, cierra y ajusta igual que cualquier otro.

- Última vez contada: la fecha de conteo más reciente de la ubicación en un inventario no
  anulado (inventarios_detalle.fecha_conteo).
- La genera la tarea programada `conteo_ciclico.py` (diaria) o el botón de la pantalla de
  Inventarios. No se genera otra mientras haya un conteo cíclico Abierto de la empresa, ni dos
  el mismo día.
"""

import datetime
import logging
import math

from modules.db_config import _get_admin_connection, get_db_connection

logger = logging.getLogger(__name__)

ORIGEN = 'ciclico'


class ConteoNoGenerado(Exception):
    """El conteo cíclico no se generó (el mensaje dice por qué)."""


def dias_ciclo(tenant_id):
    """Días del ciclo de la empresa, o None si el conteo cíclico está apagado."""
    conn = _get_admin_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT conteo_ciclico_dias FROM tenants WHERE id = %s", (tenant_id,))
        fila = cursor.fetchone() or {}
        cursor.close()
    finally:
        conn.close()
    dias = fila.get('conteo_ciclico_dias')
    return int(dias) if dias else None


def _ubicaciones(cursor, tenant_id):
    """Ubicaciones con stock y la última vez que se contaron: [{id, codigo, ultimo_conteo}], las más atrasadas primero."""
    cursor.execute("""
        SELECT u.id, u.codigo, uc.ultimo_conteo
        FROM ubicaciones u
        JOIN (SELECT DISTINCT Ubicacion FROM stockcontable
              WHERE (StockTotal > 0 OR StockDisponible > 0) AND tenant_id = %s) s ON s.Ubicacion = u.id
        LEFT JOIN (
            SELECT d.id_ubicacion, MAX(d.fecha_conteo) AS ultimo_conteo
            FROM inventarios_detalle d
            JOIN inventarios_cabecera c ON c.id = d.id_inventario
            WHERE c.estado <> 'Anulado' AND d.fecha_conteo IS NOT NULL AND d.stock_contado IS NOT NULL
              AND d.tenant_id = %s
            GROUP BY d.id_ubicacion
        ) uc ON uc.id_ubicacion = u.id
        WHERE u.tenant_id = %s
    """, (tenant_id, tenant_id, tenant_id))
    filas = [dict(f) for f in cursor.fetchall()]
    filas.sort(key=lambda f: (f['ultimo_conteo'] is not None, f['ultimo_conteo'] or datetime.datetime.min, f['codigo']))
    return filas


def _abierto(cursor, tenant_id):
    cursor.execute("SELECT id, numero, fecha_creacion FROM inventarios_cabecera "
                   "WHERE tenant_id = %s AND origen = %s AND estado = 'Abierto' ORDER BY id DESC",
                   (tenant_id, ORIGEN))
    return cursor.fetchone()


def resumen(conn, tenant_id, dias, hoy=None):
    """Estado del ciclo para la pantalla: ubicaciones con stock, tanda diaria, atrasadas y conteo abierto."""
    hoy = hoy or datetime.date.today()
    with conn.cursor() as cursor:
        ubicaciones = _ubicaciones(cursor, tenant_id)
        abierto = _abierto(cursor, tenant_id)
    limite = datetime.datetime.combine(hoy - datetime.timedelta(days=dias), datetime.time.min)
    atrasadas = sum(1 for u in ubicaciones if u['ultimo_conteo'] is None or u['ultimo_conteo'] < limite)
    return {'dias': dias, 'ubicaciones': len(ubicaciones), 'por_dia': tanda(len(ubicaciones), dias),
            'atrasadas': atrasadas, 'abierto': abierto}


def tanda(total, dias):
    """Ubicaciones a contar por día para recorrer `total` en `dias` días (al menos una si hay stock)."""
    return math.ceil(total / dias) if total and dias else 0


def generar(conn, tenant_id, usuario, dias, hoy=None):
    """Arma el conteo cíclico del día. Devuelve (numero, id_inventario, ubicaciones, posiciones).

    Lanza ConteoNoGenerado si hay uno abierto, si ya se generó hoy o si no hay stock. Hace commit.
    """
    from modules.inventario import crear_inventario
    hoy = hoy or datetime.date.today()
    try:
        with conn.cursor() as cursor:
            abierto = _abierto(cursor, tenant_id)
            if abierto:
                raise ConteoNoGenerado(f"El conteo cíclico {abierto['numero']} sigue abierto: terminalo "
                                       '(contar y cerrar) o anulalo antes de generar otro.')
            cursor.execute("SELECT numero FROM inventarios_cabecera WHERE tenant_id = %s AND origen = %s "
                           "AND fecha_creacion >= %s",
                           (tenant_id, ORIGEN, datetime.datetime.combine(hoy, datetime.time.min)))
            hecho = cursor.fetchone()
            if hecho:
                raise ConteoNoGenerado(f"El conteo cíclico de hoy ya se generó ({hecho['numero']}).")
            ubicaciones = _ubicaciones(cursor, tenant_id)
            elegidas = ubicaciones[:tanda(len(ubicaciones), dias)]
            if not elegidas:
                raise ConteoNoGenerado('No hay ubicaciones con stock para contar.')
            creado = crear_inventario(
                cursor, tenant_id, usuario,
                f"Conteo cíclico {hoy.strftime('%d/%m/%Y')} ({len(elegidas)} de {len(ubicaciones)} ubicaciones)",
                ubicaciones=[u['id'] for u in elegidas], origen=ORIGEN)
            if not creado:
                raise ConteoNoGenerado('No hay ubicaciones con stock para contar.')
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    numero, id_inventario, posiciones = creado
    return numero, id_inventario, len(elegidas), posiciones


def generar_programado(usuario='scheduler', hoy=None, tenant_id=None):
    """Tarea programada: genera el conteo del día en cada empresa activa con el ciclo configurado.

    Devuelve {codigo_empresa: texto del resultado}.
    """
    conn_admin = _get_admin_connection()
    try:
        cursor = conn_admin.cursor()
        cursor.execute("SELECT id, codigo, conteo_ciclico_dias FROM tenants WHERE activo = %s "
                       "AND conteo_ciclico_dias > 0 AND (%s IS NULL OR id = %s) ORDER BY id",
                       (True, tenant_id, tenant_id))
        empresas = cursor.fetchall()
        cursor.close()
    finally:
        conn_admin.close()
    resultado = {}
    for empresa in empresas:
        conn = get_db_connection()
        try:
            numero, _, ubicaciones, posiciones = generar(conn, empresa['id'], usuario,
                                                         int(empresa['conteo_ciclico_dias']), hoy)
            resultado[empresa['codigo']] = f'{numero}: {ubicaciones} ubicación(es), {posiciones} posición(es)'
        except ConteoNoGenerado as e:
            resultado[empresa['codigo']] = str(e)
        except Exception:
            logger.exception('No se pudo generar el conteo cíclico de %s', empresa['codigo'])
            resultado[empresa['codigo']] = 'ERROR: no se pudo generar (detalle en el log)'
        finally:
            conn.close()
    return resultado
