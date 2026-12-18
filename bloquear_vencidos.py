"""
bloquear_vencidos.py — Tarea programada: pasa a Bloqueado el stock vencido.

Para cada empresa activa con "Bloquear el stock vencido automáticamente" encendido
(parámetros de la empresa en el panel admin, tenants.bloquear_vencidos), pasa a
TipoStock 'Bloqueado' las posiciones Libre Venta y Calidad con vencimiento anterior a
hoy, y deja el historial en stock_movimientos (BLOQUEO_VENCIDO). Una posición con una
OMC en curso se saltea y se bloquea en una corrida posterior. Ver modules/vencimientos.py.

    # Windows Task Scheduler / cron: una vez por día, apenas pasada la medianoche
    python bloquear_vencidos.py
    python bloquear_vencidos.py --tenant 1        # solo una empresa

Código de salida: 0 bien (aunque haya posiciones salteadas por OMC), 1 no se pudo
procesar (el detalle va a la consola de errores y al log).
"""

import argparse
import sys

from modules.vencimientos import bloquear_programado


def main():
    parser = argparse.ArgumentParser(description="Pasa a Bloqueado el stock vencido")
    parser.add_argument("--tenant", type=int, default=None, help="ID de tenant (opcional). Si se omite, todas.")
    args = parser.parse_args()
    try:
        resultado = bloquear_programado(usuario='scheduler', tenant_id=args.tenant)
    except Exception as e:
        print(f"[ERROR] No se pudo bloquear el stock vencido: {e}", file=sys.stderr)
        sys.exit(1)

    print("=" * 50)
    print("BLOQUEO DE STOCK VENCIDO")
    print("=" * 50)
    if not resultado:
        print("  Ninguna empresa tiene el bloqueo automático encendido.")
    for codigo, res in resultado.items():
        linea = f"  {codigo}: {res['bloqueados']} posición(es) bloqueadas"
        if res['en_omc']:
            linea += f", {res['en_omc']} con OMC en curso (quedan para la próxima corrida)"
        print(linea)
    sys.exit(0)


if __name__ == '__main__':
    main()
