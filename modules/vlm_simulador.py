"""Simulador del PLC del VLM (perfil DH Systems / Fatek, modules/vlm_plc.py) por Modbus TCP.

Sirve para desarrollar y para los tests sin el equipo: responde las funciones 3 y 6 sobre los 23
registros y se mueve como el VLM:
  - orden = 1 en una boca en reposo con una estación libre: el almacén pasa a "en movimiento" y,
    pasado `duracion`, la bandeja queda en la primera estación libre de la boca y la orden vuelve a 0;
  - guardar = 1 con una estación ocupada: se mueve y libera la estación que tiene la bandeja más vieja;
  - `validar(boca)` simula el botón Validar del equipo; `alarma()` / `reponer()` la alarma.
El avance es perezoso: se calcula en cada pedido o consulta, sin hilos propios.
"""

import contextlib
import socket
import socketserver
import struct
import threading
import time

from modules import vlm_plc as plc


class SimuladorPLC:
    def __init__(self, estaciones=None, duracion=2.0):
        self.estaciones = estaciones or {1: [1]}            # {boca: [estaciones]}
        self.duracion = float(duracion)
        self.registros = [0] * plc.CANTIDAD_REGISTROS
        for boca in self.estaciones:
            self.registros[plc.MODO_PC[boca]] = 1
        self.en_estacion = {}                                 # estación -> (bandeja, desde)
        self._accion = None                                   # (fin, tipo, boca, bandeja)
        self.escrituras = []                                  # (dirección, valor) recibidas
        self.lock = threading.RLock()

    # ── física ──
    def avanzar(self, ahora=None):
        with self.lock:
            ahora = time.monotonic() if ahora is None else ahora
            r = self.registros
            if self._accion and ahora >= self._accion[0] and r[plc.ESTADO_ALMACEN] == plc.EN_MOVIMIENTO:
                _, tipo, boca, bandeja = self._accion
                self._accion = None
                if tipo == 'traer':
                    libre = next(e for e in self.estaciones[boca] if not r[plc.ESTADO_ESTACION[e]])
                    r[plc.ESTADO_ESTACION[libre]] = 1
                    self.en_estacion[libre] = (bandeja, ahora)
                    r[plc.ORDEN[boca]] = 0
                else:
                    ocupadas = [e for e in self.estaciones[boca] if r[plc.ESTADO_ESTACION[e]]]
                    vieja = min(ocupadas, key=lambda e: self.en_estacion.get(e, (0, 0))[1])
                    r[plc.ESTADO_ESTACION[vieja]] = 0
                    self.en_estacion.pop(vieja, None)
                    r[plc.GUARDAR[boca]] = 0
                r[plc.ESTADO_ALMACEN] = plc.REPOSO
            if self._accion is None and r[plc.ESTADO_ALMACEN] == plc.REPOSO:
                for boca, estaciones in self.estaciones.items():
                    if not r[plc.MODO_PC[boca]]:
                        continue
                    if r[plc.ORDEN[boca]] == 1 and any(not r[plc.ESTADO_ESTACION[e]] for e in estaciones):
                        self._mover(ahora, 'traer', boca, r[plc.BANDEJA[boca]])
                        break
                    if r[plc.GUARDAR[boca]] == 1 and any(r[plc.ESTADO_ESTACION[e]] for e in estaciones):
                        self._mover(ahora, 'guardar', boca, None)
                        break

    def _mover(self, ahora, tipo, boca, bandeja):
        self.registros[plc.ESTADO_ALMACEN] = plc.EN_MOVIMIENTO
        self._accion = (ahora + self.duracion, tipo, boca, bandeja)

    # ── acceso Modbus ──
    def leer(self, direccion, cantidad):
        self.avanzar()
        with self.lock:
            if direccion < 0 or direccion + cantidad > plc.CANTIDAD_REGISTROS:
                raise IndexError
            return self.registros[direccion:direccion + cantidad]

    def escribir(self, direccion, valor):
        with self.lock:
            if not 0 <= direccion < plc.CANTIDAD_REGISTROS:
                raise IndexError
            self.registros[direccion] = valor
            self.escrituras.append((direccion, valor))
        self.avanzar()

    # ── lo que hace el operario en el equipo ──
    def validar(self, boca=1):
        with self.lock:
            self.registros[plc.VALIDACION[boca]] = 1

    def modo_pc(self, boca, activo):
        with self.lock:
            self.registros[plc.MODO_PC[boca]] = 1 if activo else 0

    def alarma(self):
        with self.lock:
            self.registros[plc.ESTADO_ALMACEN] = plc.EN_ALARMA

    def reponer(self):
        with self.lock:
            self.registros[plc.ESTADO_ALMACEN] = plc.REPOSO
            self._accion = None

    def resumen(self):
        self.avanzar()
        with self.lock:
            r = self.registros
            estaciones = ', '.join(
                f'E{e}: ' + (f'bandeja {self.en_estacion[e][0]}' if r[plc.ESTADO_ESTACION[e]] else 'libre')
                for es in self.estaciones.values() for e in es)
            return f'{plc.ESTADOS_ALMACEN.get(r[plc.ESTADO_ALMACEN])} | {estaciones}'


class _Atender(socketserver.BaseRequestHandler):
    def setup(self):
        self.server.conexiones.add(self.request)

    def finish(self):
        self.server.conexiones.discard(self.request)

    def handle(self):
        simulador = self.server.simulador
        while True:
            cabecera = self._recibir(7)
            if not cabecera:
                return
            transaccion, _protocolo, largo, unit = struct.unpack('>HHHB', cabecera)
            pdu = self._recibir(largo - 1)
            if pdu is None:
                return
            funcion = pdu[0]
            try:
                if funcion == 3:
                    direccion, cantidad = struct.unpack('>HH', pdu[1:5])
                    valores = simulador.leer(direccion, cantidad)
                    respuesta = struct.pack('>BB', 3, 2 * cantidad) + struct.pack(f'>{cantidad}H', *valores)
                elif funcion == 6:
                    direccion, valor = struct.unpack('>HH', pdu[1:5])
                    simulador.escribir(direccion, valor)
                    respuesta = pdu[:5]
                else:
                    respuesta = struct.pack('>BB', funcion | 0x80, 1)
            except IndexError:
                respuesta = struct.pack('>BB', funcion | 0x80, 2)
            self.request.sendall(struct.pack('>HHHB', transaccion, 0, len(respuesta) + 1, unit) + respuesta)

    def _recibir(self, n):
        datos = b''
        while len(datos) < n:
            try:
                parte = self.request.recv(n - len(datos))
            except OSError:
                return None
            if not parte:
                return None
            datos += parte
        return datos


class ServidorSimulado(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, simulador, host='127.0.0.1', puerto=0):
        self.simulador = simulador
        self.conexiones = set()
        super().__init__((host, puerto), _Atender)

    @property
    def puerto(self):
        return self.server_address[1]

    def iniciar(self):
        """Atiende en un hilo aparte; devuelve el puerto."""
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self.puerto

    def detener(self):
        """Deja de atender y corta las conexiones abiertas (como un PLC que se apaga)."""
        self.shutdown()
        self.server_close()
        for conexion in list(self.conexiones):
            with contextlib.suppress(OSError):
                conexion.shutdown(socket.SHUT_RDWR)
            with contextlib.suppress(OSError):
                conexion.close()
