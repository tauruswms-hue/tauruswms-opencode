"""Vencimientos: aviso de lotes próximos a vencer y bloqueo del stock vencido.

Cada empresa define en el panel admin (parámetros) con cuántos días de anticipación se
avisa (`tenants.dias_aviso_vencimiento`) y si la tarea programada `bloquear_vencidos.py`
bloquea lo vencido (`tenants.bloquear_vencidos`).

- Vencido: FechaVencimiento anterior a hoy (el día del vencimiento todavía se puede usar).
- Se controla el stock Libre Venta y Calidad; lo Bloqueado o en Mal Estado ya no se usa.
- Bloquear pasa la posición a TipoStock 'Bloqueado' y deja el historial en
  stock_movimientos (acción BLOQUEO_VENCIDO, sin cantidad: el stock no entra ni sale).
  Una posición con una OMC en curso (StockEntrando o StockSaliendo) no se toca: se
  informa y se bloquea en una corrida posterior, cuando la OMC termine.
"""

import datetime
import logging

from modules.auditoria import registrar_movimiento
from modules.db_config import _get_admin_connection, get_db_connection

logger = logging.getLogger(__name__)

TIPOS_CONTROLADOS = ('Libre Venta', 'Calidad')
DIAS_AVISO_DEFECTO = 30
ACCION_BLOQUEO = 'BLOQUEO_VENCIDO'


def parametros(tenant_id):
    """{'dias': n, 'bloquear': bool} de la empresa (valores por defecto si no se pueden leer)."""
    conn = _get_admin_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT dias_aviso_vencimiento, bloquear_vencidos FROM tenants WHERE id = %s", (tenant_id,))
        fila = cursor.fetchone() or {}
        cursor.close()
    finally:
        conn.close()
    dias = fila.get('dias_aviso_vencimiento')
    return {'dias': DIAS_AVISO_DEFECTO if dias is None else int(dias),
            'bloquear': bool(fila.get('bloquear_vencidos', True))}


def _situacion(dias_restantes):
    if dias_restantes < 0:
        return 'Vencido'
    if dias_restantes == 0:
        return 'Vence hoy'
    if dias_restantes == 1:
        return 'Vence mañana'
    return f'Vence en {dias_restantes} días'


def listar(conn, tenant_id, dias, hoy=None):
    """Posiciones Libre Venta / Calidad vencidas o que vencen en los próximos `dias` días."""
    hoy = hoy or datetime.date.today()
    with conn.cursor() as cursor:
        cursor.execute(f"""
            SELECT sc.ID, sc.IDContenedor, sc.Lote, sc.TipoStock, sc.FechaVencimiento,
                   sc.StockTotal, sc.StockDisponible, sc.StockEntrando, sc.StockSaliendo,
                   u.codigo AS ubicacion_codigo, m.codigo AS material_codigo, m.nombre AS material_nombre
            FROM stockcontable sc
            LEFT JOIN ubicaciones u ON u.id = sc.Ubicacion
            LEFT JOIN materiales m ON m.id = sc.Material
            WHERE sc.FechaVencimiento IS NOT NULL AND sc.FechaVencimiento <= %s
              AND sc.TipoStock IN ({', '.join(['%s'] * len(TIPOS_CONTROLADOS))})
              AND (sc.StockTotal <> 0 OR sc.StockEntrando <> 0 OR sc.StockSaliendo <> 0)
              AND (%s IS NULL OR sc.tenant_id = %s)
            ORDER BY sc.FechaVencimiento, u.codigo, sc.IDContenedor
        """, (hoy + datetime.timedelta(days=dias), *TIPOS_CONTROLADOS, tenant_id, tenant_id))
        filas = [dict(f) for f in cursor.fetchall()]
    for f in filas:
        venc = f['FechaVencimiento']
        if isinstance(venc, datetime.datetime):
            venc = venc.date()
        f['dias_restantes'] = (venc - hoy).days
        f['situacion'] = _situacion(f['dias_restantes'])
        f['vencido'] = f['dias_restantes'] < 0
        f['en_omc'] = bool(f['StockEntrando'] or f['StockSaliendo'])
    return filas


def resumen(conn, tenant_id, dias, hoy=None):
    """{'vencidos': n, 'proximos': n, 'dias': dias} en posiciones, para el aviso del inicio."""
    filas = listar(conn, tenant_id, dias, hoy)
    vencidos = sum(1 for f in filas if f['vencido'])
    return {'vencidos': vencidos, 'proximos': len(filas) - vencidos, 'dias': dias}


def bloquear(conn, tenant_id, usuario='sistema', hoy=None):
    """Pasa a Bloqueado el stock vencido de la empresa. Devuelve {'bloqueados': n, 'en_omc': n}.

    Toma las posiciones con bloqueo (FOR UPDATE), igual que la reserva de contenedores,
    así no se cruza con una OMC que se está armando. Hace commit.
    """
    hoy = hoy or datetime.date.today()
    ahora = datetime.datetime.now()
    bloqueados = en_omc = 0
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT ID, Ubicacion, Material, IDContenedor, Lote, TipoStock, FechaVencimiento,
                       StockTotal, StockEntrando, StockSaliendo, tenant_id
                FROM stockcontable
                WHERE FechaVencimiento IS NOT NULL AND FechaVencimiento < %s
                  AND TipoStock IN ({', '.join(['%s'] * len(TIPOS_CONTROLADOS))})
                  AND (StockTotal <> 0 OR StockEntrando <> 0 OR StockSaliendo <> 0)
                  AND (%s IS NULL OR tenant_id = %s)
                ORDER BY ID
                FOR UPDATE
            """, (hoy, *TIPOS_CONTROLADOS, tenant_id, tenant_id))
            for pos in cursor.fetchall():
                if pos['StockEntrando'] or pos['StockSaliendo']:
                    en_omc += 1
                    continue
                cursor.execute("""
                    UPDATE stockcontable SET TipoStock = 'Bloqueado', UltimoMovimiento = %s, UsuarioUltimoMov = %s
                    WHERE ID = %s
                """, (ahora, usuario, pos['ID']))
                bloqueados += 1
                venc = pos['FechaVencimiento']
                registrar_movimiento(
                    conn, tenant_id=pos['tenant_id'], accion=ACCION_BLOQUEO, usuario=usuario,
                    modulo='vencimientos', id_ubicacion=pos['Ubicacion'], id_material=pos['Material'],
                    id_contenedor=pos['IDContenedor'], lote=pos['Lote'], tipo_stock='Bloqueado',
                    detalle=(f"Vencido el {venc.strftime('%d/%m/%Y')}: {pos['TipoStock']} → Bloqueado "
                             f"({float(pos['StockTotal']):g} unidades)"))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {'bloqueados': bloqueados, 'en_omc': en_omc}


def bloquear_programado(usuario='scheduler', hoy=None, tenant_id=None):
    """Tarea programada: bloquea lo vencido de cada empresa activa con el bloqueo encendido.

    Con tenant_id, solo esa empresa (si tiene el bloqueo encendido).
    Devuelve {codigo_empresa: {'bloqueados': n, 'en_omc': n}}.
    """
    conn_admin = _get_admin_connection()
    try:
        cursor = conn_admin.cursor()
        cursor.execute("SELECT id, codigo FROM tenants WHERE activo = %s AND bloquear_vencidos = %s "
                       "AND (%s IS NULL OR id = %s) ORDER BY id", (True, True, tenant_id, tenant_id))
        empresas = cursor.fetchall()
        cursor.close()
    finally:
        conn_admin.close()
    resultado = {}
    for empresa in empresas:
        conn = get_db_connection()
        try:
            resultado[empresa['codigo']] = bloquear(conn, empresa['id'], usuario, hoy)
        finally:
            conn.close()
    return resultado
