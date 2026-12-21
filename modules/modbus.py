"""Cliente Modbus TCP mínimo: leer holding registers (función 3) y escribir uno (función 6).

Es todo lo que usa el PLC de los VLM (modules/vlm_plc.py), así que no hace falta una librería.
Trama Modbus TCP: cabecera MBAP (transacción, protocolo 0, largo, unit id) + PDU (función + datos).
"""

import contextlib
import socket
import struct
import threading

FUNCION_LEER = 3
FUNCION_ESCRIBIR = 6
EXCEPCIONES = {
    1: 'función no soportada',
    2: 'dirección de registro inválida',
    3: 'valor inválido',
    4: 'falla del equipo',
    6: 'equipo ocupado',
}


class ModbusError(Exception):
    """Error de comunicación o respuesta de excepción del equipo."""


class ClienteModbus:
    """Una conexión TCP con el PLC. No es reentrante entre hilos sin el lock interno (lo tiene)."""

    def __init__(self, host, puerto=502, unit_id=1, timeout=3.0):
        self.host, self.puerto, self.unit_id, self.timeout = host, int(puerto), int(unit_id), float(timeout)
        self._sock = None
        self._transaccion = 0
        self._lock = threading.Lock()

    # ── conexión ──
    def conectar(self):
        self.cerrar()
        try:
            self._sock = socket.create_connection((self.host, self.puerto), timeout=self.timeout)
        except OSError as e:
            self._sock = None
            raise ModbusError(f'No se pudo conectar con {self.host}:{self.puerto} ({e.__class__.__name__}).') from e
        self._sock.settimeout(self.timeout)

    @property
    def conectado(self):
        return self._sock is not None

    def cerrar(self):
        if self._sock is not None:
            with contextlib.suppress(OSError):
                self._sock.close()
            self._sock = None

    def __enter__(self):
        if not self.conectado:
            self.conectar()
        return self

    def __exit__(self, *exc):
        self.cerrar()

    # ── protocolo ──
    def _recibir(self, n):
        datos = b''
        while len(datos) < n:
            parte = self._sock.recv(n - len(datos))
            if not parte:
                raise ModbusError('El equipo cerró la conexión.')
            datos += parte
        return datos

    def _pedir(self, pdu):
        with self._lock:
            if not self.conectado:
                self.conectar()
            self._transaccion = (self._transaccion + 1) % 0x10000
            trama = struct.pack('>HHHB', self._transaccion, 0, len(pdu) + 1, self.unit_id) + pdu
            try:
                self._sock.sendall(trama)
                transaccion, protocolo, largo, _unit = struct.unpack('>HHHB', self._recibir(7))
                respuesta = self._recibir(largo - 1)
            except (OSError, ModbusError) as e:
                self.cerrar()
                if isinstance(e, ModbusError):
                    raise
                raise ModbusError(f'Se cortó la comunicación con {self.host}:{self.puerto} ({e.__class__.__name__}).') from e
            if protocolo != 0 or transaccion != self._transaccion:
                self.cerrar()
                raise ModbusError('Respuesta inesperada del equipo (transacción distinta).')
            if respuesta[0] & 0x80:
                codigo = respuesta[1] if len(respuesta) > 1 else 0
                raise ModbusError(f'El equipo rechazó el pedido: {EXCEPCIONES.get(codigo, f"excepción {codigo}")}.')
            return respuesta

    def leer(self, direccion, cantidad):
        """Lee `cantidad` holding registers desde `direccion` (base 0). Devuelve una lista de enteros."""
        respuesta = self._pedir(struct.pack('>BHH', FUNCION_LEER, direccion, cantidad))
        if respuesta[0] != FUNCION_LEER or respuesta[1] != 2 * cantidad:
            raise ModbusError('Respuesta de lectura con un largo inesperado.')
        return list(struct.unpack(f'>{cantidad}H', respuesta[2:2 + 2 * cantidad]))

    def escribir(self, direccion, valor):
        """Escribe un holding register (base 0). El equipo responde con el mismo pedido."""
        valor = int(valor)
        if not 0 <= valor <= 0xFFFF:
            raise ModbusError(f'Valor fuera de rango para un registro: {valor}.')
        respuesta = self._pedir(struct.pack('>BHH', FUNCION_ESCRIBIR, direccion, valor))
        if respuesta[:5] != struct.pack('>BHH', FUNCION_ESCRIBIR, direccion, valor):
            raise ModbusError('El equipo no confirmó la escritura.')
