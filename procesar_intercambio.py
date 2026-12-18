"""
procesar_intercambio.py — Script para ejecutar el proceso de intercambio WMS.

Lee los registros 'pendiente' de la base de intercambio (intercambio_*: rutas,
transportes, asignaciones ruta<->transporte, clientes, proveedores, materiales,
asignaciones material<->proveedor, recepciones y pedidos) y los aplica sobre las tablas operativas del WMS. Despues publica la
salida hacia el sistema de gestion (intercambio_salida_*: recepciones cerradas,
pedidos preparados / despachados / anulados y ajustes de stock). Para programar:

    # Windows Task Scheduler / cron
    python procesar_intercambio.py
    python procesar_intercambio.py --tenant 1     # solo un tenant

Salida: resumen por consola y log de ejecucion en intercambio_log (una fila por
empresa). Codigo de salida: 0 todo aplicado, 2 hubo registros con error, 1 no se
pudo procesar (error general o --tenant inexistente).
"""

import argparse
import sys

from modules.intercambio import procesar_intercambio


def main():
    parser = argparse.ArgumentParser(description="Procesa la base de intercambio hacia el WMS")
    parser.add_argument("--tenant", type=int, default=None,
                        help="ID de tenant (opcional). Si se omite, procesa todos.")
    args = parser.parse_args()

    try:
        resultado = procesar_intercambio(tenant_id=args.tenant, usuario='scheduler')
    except Exception as e:
        print(f"[ERROR] No se pudo procesar el intercambio: {e}", file=sys.stderr)
        sys.exit(1)

    print("=" * 50)
    print("RESULTADO DEL PROCESO DE INTERCAMBIO")
    print("=" * 50)
    print(f"  Procesados: {resultado['procesados']}")
    print(f"  Errores:    {resultado['errores']}")
    if resultado.get('aviso'):
        print(f"  Aviso:      {resultado['aviso']}")
    for det in resultado.get('errores_detalle', []):
        print(f"  - id={det['id']} codigo={det['codigo']}: {det['error']}")
    print(f"  Salida publicada: {resultado['salida_publicados']}")
    if resultado['salida_errores']:
        print(f"  Salida con error: {resultado['salida_errores']} (detalle en intercambio_log)")
    if resultado.get('aviso_salida'):
        print(f"  [ERROR] {resultado['aviso_salida']}")

    if resultado.get('aviso') or resultado.get('aviso_salida'):
        sys.exit(1)  # p. ej. --tenant con un id que no existe: la tarea no tiene que darse por buena
    if resultado['errores'] > 0 or resultado['salida_errores'] > 0:
        sys.exit(2)
    sys.exit(0)


if __name__ == '__main__':
    main()
