"""Controlador de los VLM: habla con el PLC de cada equipo configurado con Modbus TCP.

Uso (como servicio TaurusVLM, ver instalar_servicios.bat, o a mano):
    python vlm_controlador.py              # todos los equipos activos con Modbus TCP, de todas las empresas
    python vlm_controlador.py --equipo 3   # solo el equipo de id 3

Corre un hilo por equipo (modules/vlm_controlador.py). Cada hilo toma un lock de MySQL
(GET_LOCK('taurus_vlm_<id>')): si ya hay otro controlador con ese equipo, no se conecta, porque el
PLC no admite dos clientes. Cada INTERVALO_EQUIPOS segundos vuelve a leer la configuración: arranca
los equipos nuevos, reconecta los que cambiaron y suelta los que se desactivaron.
"""

import argparse
import logging
import signal
import threading

from modules.db_config import get_db_connection
from modules.vlm_controlador import Controlador

INTERVALO_EQUIPOS = 30
logger = logging.getLogger('vlm_controlador')
detener = threading.Event()


def equipos_activos(solo=None):
    conn = get_db_connection()
    try:
        with conn.cursor() as c:
            c.execute("""SELECT * FROM vlm_equipos WHERE activo = 1 AND protocolo = 'modbus_tcp'
                           AND host IS NOT NULL AND host <> ''""" + (" AND id = %s" if solo else ""),
                      (solo,) if solo else ())
            return {f['id']: f for f in c.fetchall()}
    finally:
        conn.close()


def _firma(equipo):
    """Lo que obliga a reconectar si cambia."""
    return tuple(equipo.get(k) for k in ('host', 'puerto', 'unit_id', 'timeout_ms', 'bocas', 'estaciones_boca1',
                                         'estaciones_boca2', 'intervalo_ms'))


class Hilo(threading.Thread):
    def __init__(self, equipo):
        super().__init__(name=f"vlm-{equipo['codigo']}", daemon=True)
        self.equipo = equipo
        self.firma = _firma(equipo)
        self.parar = threading.Event()

    def run(self):
        conn = get_db_connection()
        controlador = None
        try:
            with conn.cursor() as c:
                c.execute("SELECT GET_LOCK(%s, 0) AS ok", (f"taurus_vlm_{self.equipo['id']}",))
                if not (c.fetchone() or {}).get('ok'):
                    logger.warning('VLM %s: ya lo atiende otro controlador; se reintenta más tarde.',
                                   self.equipo['codigo'])
                    return
            logger.info('VLM %s: conectando con %s:%s', self.equipo['codigo'], self.equipo['host'],
                        self.equipo['puerto'] or 502)
            controlador = Controlador(self.equipo, conn)
            pausa = max(0.2, (self.equipo['intervalo_ms'] or 500) / 1000)
            conectado = None
            while not self.parar.is_set() and not detener.is_set():
                estado = controlador.ciclo()
                if (estado is not None) != conectado:
                    conectado = estado is not None
                    logger.info('VLM %s: %s', self.equipo['codigo'], 'conectado' if conectado else 'sin conexión')
                self.parar.wait(pausa if conectado else max(pausa, 3))
        except Exception:
            logger.exception('VLM %s: el controlador se detuvo por un error.', self.equipo['codigo'])
        finally:
            if controlador:
                controlador.cerrar()
            try:
                with conn.cursor() as c:
                    c.execute("SELECT RELEASE_LOCK(%s)", (f"taurus_vlm_{self.equipo['id']}",))
                    c.execute("UPDATE vlm_estado SET conectado = 0 WHERE id_equipo = %s", (self.equipo['id'],))
                conn.commit()
            except Exception:
                logger.debug('No se pudo soltar el lock del VLM %s', self.equipo['codigo'], exc_info=True)
            conn.close()


def main():
    parser = argparse.ArgumentParser(description='Controlador de los VLM (Modbus TCP).')
    parser.add_argument('--equipo', type=int, help='id de vlm_equipos (por defecto, todos)')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: detener.set())

    hilos = {}
    logger.info('Controlador de VLM iniciado.')
    while not detener.is_set():
        try:
            equipos = equipos_activos(args.equipo)
        except Exception:
            logger.exception('No se pudo leer la configuración de los equipos.')
            equipos = None
        if equipos is not None:
            for id_equipo, hilo in list(hilos.items()):
                equipo = equipos.get(id_equipo)
                if not hilo.is_alive() or equipo is None or _firma(equipo) != hilo.firma:
                    hilo.parar.set()
                    hilo.join(timeout=10)
                    del hilos[id_equipo]
            for id_equipo, equipo in equipos.items():
                if id_equipo not in hilos:
                    hilos[id_equipo] = Hilo(equipo)
                    hilos[id_equipo].start()
        detener.wait(INTERVALO_EQUIPOS)
    for hilo in hilos.values():
        hilo.parar.set()
    for hilo in hilos.values():
        hilo.join(timeout=10)
    logger.info('Controlador de VLM detenido.')


if __name__ == '__main__':
    main()
