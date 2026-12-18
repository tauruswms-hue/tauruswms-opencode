"""
conteo_ciclico.py — Tarea programada: genera el conteo cíclico del día.

Para cada empresa activa con "Conteo cíclico (días del ciclo)" configurado en sus
parámetros del panel admin (tenants.conteo_ciclico_dias), crea un inventario con las
ubicaciones con stock que hace más tiempo no se cuentan, de a ceil(ubicaciones / días)
por día. No genera otro si el anterior sigue abierto. Ver modules/conteo_ciclico.py.

    # Windows Task Scheduler / cron: una vez por día, antes de que empiece el turno
    python conteo_ciclico.py
    python conteo_ciclico.py --tenant 1        # solo una empresa

Código de salida: 0 bien (aunque alguna empresa no haya generado por tener uno abierto),
1 si alguna empresa dio error.
"""

import argparse
import sys

from modules.conteo_ciclico import generar_programado


def main():
    parser = argparse.ArgumentParser(description="Genera el conteo cíclico del día")
    parser.add_argument("--tenant", type=int, default=None, help="ID de tenant (opcional). Si se omite, todas.")
    args = parser.parse_args()
    try:
        resultado = generar_programado(usuario='scheduler', tenant_id=args.tenant)
    except Exception as e:
        print(f"[ERROR] No se pudo generar el conteo cíclico: {e}", file=sys.stderr)
        sys.exit(1)

    print("=" * 50)
    print("CONTEO CÍCLICO")
    print("=" * 50)
    if not resultado:
        print("  Ninguna empresa tiene el conteo cíclico configurado.")
    for codigo, texto in resultado.items():
        print(f"  {codigo}: {texto}")
    sys.exit(1 if any(t.startswith('ERROR') for t in resultado.values()) else 0)


if __name__ == '__main__':
    main()
