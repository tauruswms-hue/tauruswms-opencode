"""Simulador del PLC de un VLM (DH Systems / Fatek) por Modbus TCP, para desarrollo y pruebas.

    python vlm_simulador.py --puerto 5020 --boca1 1,2 --duracion 3
    python vlm_simulador.py --puerto 5020 --boca1 1,2 --web 8020 --equipo VLM1   # VLM virtual en el navegador

En la ficha del equipo (VLM / Carruseles) configurar Modbus TCP con IP 127.0.0.1 y ese puerto, y
correr vlm_controlador.py. Comandos en la consola del simulador:
    v [boca]        apretar Validar en la boca (por defecto 1)
    a / r           poner / sacar la alarma
    pc <boca> 0|1   modo PLC / modo PC de la boca
    e               mostrar el estado
    q               salir
Con --web, el VLM virtual (http://127.0.0.1:8020) muestra bandejas, estaciones, LED e historial y tiene los
mismos botones; con --equipo <código> (y --tenant <id> si el código está en varias empresas) lee de la base
los compartimentos y su LED para marcar cuál se enciende. Sin consola (stdin cerrado) sigue corriendo hasta
Ctrl+C.
No es una herramienta de producción: nunca apuntar un controlador real a este puerto.
"""

import argparse
import contextlib
import time

from modules.vlm_simulador import ServidorSimulado, SimuladorPLC
from modules.vlm_simulador_web import ServidorWeb, cargar_compartimentos


def _estaciones(texto):
    return [int(x) for x in texto.split(',') if x.strip()]


def main():
    parser = argparse.ArgumentParser(description='Simulador del PLC de un VLM (Modbus TCP).')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--puerto', type=int, default=5020)
    parser.add_argument('--boca1', default='1', help='estaciones de la boca 1, por ejemplo 1 o 1,2')
    parser.add_argument('--boca2', default='', help='estaciones de la boca 2 (vacío = una sola boca)')
    parser.add_argument('--duracion', type=float, default=3.0, help='segundos que tarda cada movimiento')
    parser.add_argument('--web', type=int, help='puerto del VLM virtual en el navegador (por ejemplo 8020)')
    parser.add_argument('--web-host', default='127.0.0.1', help='dirección del VLM virtual (0.0.0.0 = toda la red)')
    parser.add_argument('--equipo', help='código del equipo, para mostrar sus compartimentos y LED (lee la base)')
    parser.add_argument('--tenant', type=int, help='empresa del equipo, si el código está en varias')
    args = parser.parse_args()

    estaciones = {1: _estaciones(args.boca1)}
    if args.boca2:
        estaciones[2] = _estaciones(args.boca2)
    simulador = SimuladorPLC(estaciones, args.duracion)
    servidor = ServidorSimulado(simulador, args.host, args.puerto)
    servidor.iniciar()
    print(f'Simulador de VLM en {args.host}:{servidor.puerto} - bocas {estaciones}. "q" para salir.')
    web = None
    if args.web is not None:
        compartimentos = {}
        if args.equipo:
            from modules.db_config import get_db_connection
            conn = get_db_connection()
            try:
                compartimentos = cargar_compartimentos(conn.cursor(), args.equipo, args.tenant)
            except ValueError as e:
                print(f'Aviso: {e}. El VLM virtual muestra solo el número de LED.')
            finally:
                conn.close()
        web = ServidorWeb(simulador, args.web_host, args.web, compartimentos, args.equipo or '')
        web.iniciar()
        print(f'VLM virtual: http://{"127.0.0.1" if args.web_host in ("0.0.0.0", "") else args.web_host}:{web.puerto}')
    try:
        while True:
            partes = input('> ').strip().lower().split()
            if not partes:
                continue
            if partes[0] == 'q':
                break
            if partes[0] == 'v':
                simulador.validar(int(partes[1]) if len(partes) > 1 else 1)
            elif partes[0] == 'a':
                simulador.alarma()
            elif partes[0] == 'r':
                simulador.reponer()
            elif partes[0] == 'pc' and len(partes) == 3:
                simulador.modo_pc(int(partes[1]), partes[2] == '1')
            print(simulador.resumen())
    except EOFError:
        if web:                      # sin consola: el VLM virtual sigue hasta Ctrl+C
            with contextlib.suppress(KeyboardInterrupt):
                while True:          # en Windows, una espera con timeout deja pasar el Ctrl+C
                    time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if web:
            web.detener()
        servidor.detener()


if __name__ == '__main__':
    main()
