"""Simulador del PLC del VLM (perfil DH Systems / Fatek, modules/vlm_plc.py) por Modbus TCP.

Sirve para desarrollar y para los tests sin el equipo: responde las funciones 3 y 6 sobre los 23
registros y se mueve como el VLM:
  - orden = 1 en una boca en reposo con una estación libre: el almacén pasa a "en movimiento" y,
    pasado `duracion`, la bandeja queda en la primera estación libre de la boca y la orden vuelve a 0;
  - guardar = 1 con una estación ocupada: se mueve y libera la estación que tiene la bandeja más vieja;
  - `validar(boca)` simula el botón Validar del equipo; `alarma()` / `reponer()` la alarma.
El avance es perezoso: se calcula en cada pedido o consulta, sin hilos propios. `historial` guarda lo
último que pasó (escrituras de Taurus, movimientos y acciones del operario) y `foto()` el estado
completo, para el VLM virtual del navegador (modules/vlm_simulador_web.py).
"""

import collections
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
        self.historial = collections.deque(maxlen=200)        # (hora, quién, texto)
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
                    self._anotar('equipo', f'Bandeja {bandeja} en la estación {libre} (boca {boca})')
                else:
                    ocupadas = [e for e in self.estaciones[boca] if r[plc.ESTADO_ESTACION[e]]]
                    vieja = min(ocupadas, key=lambda e: self.en_estacion.get(e, (0, 0))[1])
                    r[plc.ESTADO_ESTACION[vieja]] = 0
                    guardada = self.en_estacion.pop(vieja, (None, 0))[0]
                    r[plc.GUARDAR[boca]] = 0
                    self._anotar('equipo', f'Bandeja {guardada} guardada; estación {vieja} libre')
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
        if tipo == 'traer':
            self._anotar('equipo', f'Moviendo: trae la bandeja {bandeja} a la boca {boca}')
        else:
            self._anotar('equipo', f'Moviendo: guarda la bandeja de la boca {boca}')

    def _anotar(self, quien, texto):
        self.historial.append((time.time(), quien, texto))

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
            self._anotar('taurus', describir_escritura(direccion, valor))
        self.avanzar()

    # ── lo que hace el operario en el equipo ──
    def validar(self, boca=1):
        with self.lock:
            self.registros[plc.VALIDACION[boca]] = 1
            self._anotar('operario', f'Validar en la boca {boca}')

    def modo_pc(self, boca, activo):
        with self.lock:
            self.registros[plc.MODO_PC[boca]] = 1 if activo else 0
            self._anotar('operario', f'Boca {boca} en modo {"PC" if activo else "PLC"}')

    def alarma(self):
        with self.lock:
            self.registros[plc.ESTADO_ALMACEN] = plc.EN_ALARMA
            self._anotar('operario', 'Alarma')

    def reponer(self):
        with self.lock:
            self.registros[plc.ESTADO_ALMACEN] = plc.REPOSO
            self._accion = None
            self._anotar('operario', 'Alarma repuesta')

    def foto(self, ultimos=40):
        """El estado completo (almacén, movimiento en curso, bocas y estaciones, registros, historial)."""
        self.avanzar()
        with self.lock:
            r = list(self.registros)
            accion = None
            if self._accion:
                fin, tipo, boca, bandeja = self._accion
                if tipo == 'guardar':
                    ocupadas = [e for e in self.estaciones[boca] if r[plc.ESTADO_ESTACION[e]]]
                    if ocupadas:
                        bandeja = self.en_estacion.get(min(ocupadas, key=lambda e: self.en_estacion.get(e, (0, 0))[1]),
                                                       (None, 0))[0]
                restante = max(0.0, fin - time.monotonic())
                progreso = 1.0 if not self.duracion else 1 - restante / self.duracion
                accion = {'tipo': tipo, 'boca': boca, 'bandeja': bandeja, 'progreso': round(min(max(progreso, 0.0), 1.0), 2)}
            bocas = []
            for boca, estaciones in self.estaciones.items():
                bocas.append({
                    'boca': boca, 'modo_pc': r[plc.MODO_PC[boca]] == 1, 'orden_pendiente': r[plc.ORDEN[boca]] == 1,
                    'guardado_pendiente': r[plc.GUARDAR[boca]] == 1, 'bandeja_pedida': r[plc.BANDEJA[boca]],
                    'validacion': r[plc.VALIDACION[boca]] == 1,
                    'estaciones': [{'estacion': e,
                                    'bandeja': self.en_estacion[e][0] if r[plc.ESTADO_ESTACION[e]] and e in self.en_estacion else None,
                                    'led_origen': r[plc.LED_ORIGEN[e]], 'led_destino': r[plc.LED_DESTINO[e]]}
                                   for e in estaciones],
                })
            historial = [{'hora': time.strftime('%H:%M:%S', time.localtime(h)), 'quien': q, 'texto': t}
                         for h, q, t in reversed(list(self.historial)[-ultimos:])]
            return {'almacen': r[plc.ESTADO_ALMACEN], 'almacen_texto': plc.ESTADOS_ALMACEN.get(r[plc.ESTADO_ALMACEN], '?'),
                    'duracion': self.duracion, 'accion': accion, 'bocas': bocas, 'registros': r, 'historial': historial}

    def resumen(self):
        self.avanzar()
        with self.lock:
            r = self.registros
            estaciones = ', '.join(
                f'E{e}: ' + (f'bandeja {self.en_estacion[e][0]}' if r[plc.ESTADO_ESTACION[e]] else 'libre')
                for es in self.estaciones.values() for e in es)
            return f'{plc.ESTADOS_ALMACEN.get(r[plc.ESTADO_ALMACEN])} | {estaciones}'


def describir_escritura(direccion, valor):
    """Qué significa que Taurus escriba `valor` en el registro `direccion`."""
    def clave(mapa):
        return next((k for k, v in mapa.items() if v == direccion), None)
    if (boca := clave(plc.BANDEJA)) is not None:
        return f'N° de bandeja de la boca {boca}: {valor}'
    if (boca := clave(plc.ORDEN)) is not None:
        return f'Traer la bandeja a la boca {boca}' if valor == 1 else f'Orden de la boca {boca} = {valor}'
    if (estacion := clave(plc.LED_ORIGEN)) is not None:
        return f'LED de origen de la estación {estacion}: ' + (str(valor) if valor else 'apagado')
    if (estacion := clave(plc.LED_DESTINO)) is not None:
        return f'LED de destino de la estación {estacion}: ' + (f'cajón {valor}' if valor else 'apagado')
    if (boca := clave(plc.VALIDACION)) is not None:
        return f'Validar de la boca {boca} leído' if valor == 0 else f'Validación de la boca {boca} = {valor}'
    if (boca := clave(plc.GUARDAR)) is not None:
        return f'Guardar la bandeja de la boca {boca}' if valor == 1 else f'Guardar de la boca {boca} = {valor}'
    return f'Registro {direccion} = {valor}'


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
