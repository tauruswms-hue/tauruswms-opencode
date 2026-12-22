"""Controlador de un VLM: habla con el PLC (modules/vlm_plc.py) y con la base.

Cada `ciclo()`:
  1. lee los 23 registros del PLC (si se cortó la conexión, reconecta);
  2. si el operario apretó Validar en una boca, lo registra (vlm_estado.validacion_bN) y vuelve el
     registro a 0, como pide el protocolo;
  3. sigue la orden en curso (`enviado`): traer termina cuando el PLC vuelve la orden a 0, guardar
     cuando vuelve "guardar" a 0; si el equipo entra en alarma o pasa TIEMPO_ORDEN, queda en error;
  4. si no hay orden en curso, toma la pendiente más vieja (vlm_comandos) y la manda si el equipo
     puede recibirla (reglas de vlm_plc); si no puede durante TIEMPO_PENDIENTE, queda en error con
     el motivo. Los LED se escriben y quedan hechos en el momento;
  5. avanza los guardados de recepciones que usan el equipo (modules/vlm_guardado_plc.py): pide y
     devuelve sus bandejas, enciende el LED del renglón en curso en la estación donde está su bandeja
     y lo confirma con Validar;
  6. guarda el estado leído en vlm_estado (cuando cambia, y cada LATIDO segundos para mostrar que el
     controlador está vivo).
Una orden por vez por equipo: así se respeta la secuencia del PLC. No hace commit del trabajo de
otros: cada ciclo termina con commit propio.

El script vlm_controlador.py corre un controlador por equipo (Modbus TCP, activo), cada uno con un
lock de MySQL (GET_LOCK) para que nunca haya dos clientes hablando con el mismo PLC.
"""

import json
import logging
import os
import socket
import time
from datetime import datetime, timedelta

from modules import vlm_guardado_plc
from modules import vlm_plc as plc
from modules.modbus import ClienteModbus, ModbusError

logger = logging.getLogger(__name__)

TIEMPO_ORDEN = 180          # segundos máximos para que el equipo cumpla una orden enviada
TIEMPO_PENDIENTE = 120      # segundos máximos esperando que el equipo pueda recibir una orden
LATIDO = 5                  # cada cuánto se refresca vlm_estado aunque no cambie nada
TIPOS = ('traer', 'guardar', 'led_origen', 'led_destino')


def identificacion():
    return f'{socket.gethostname()}:{os.getpid()}'[:100]


class Controlador:
    def __init__(self, equipo, conn, cliente=None, pausa_escritura=plc.PAUSA_ESCRITURA, ahora=datetime.now):
        self.equipo = equipo
        self.conn = conn
        self.cliente = cliente or ClienteModbus(equipo['host'], equipo['puerto'] or 502, equipo['unit_id'] or 1,
                                                (equipo['timeout_ms'] or 3000) / 1000)
        self.pausa_escritura = pausa_escritura
        self.ahora = ahora
        self.bandejas = {}                 # estación -> bandeja
        self._al_enviar = {}               # id de orden -> estaciones ocupadas de la boca al mandarla
        self._leds_guardado = {}           # estación -> LED que encendieron los guardados
        self._ultimo = None                # (registros, conectado, error, bandejas) guardado
        self._ultimo_latido = 0
        self._asegurar_fila()
        self._cargar_bandejas()

    # ── base de datos ──
    def _asegurar_fila(self):
        with self.conn.cursor() as c:
            c.execute("SELECT id_equipo FROM vlm_estado WHERE id_equipo = %s", (self.equipo['id'],))
            if not c.fetchone():
                c.execute("INSERT INTO vlm_estado (id_equipo, conectado, tenant_id) VALUES (%s, 0, %s)",
                          (self.equipo['id'], self.equipo['tenant_id']))
        self.conn.commit()

    def _cargar_bandejas(self):
        with self.conn.cursor() as c:
            c.execute("SELECT bandejas FROM vlm_estado WHERE id_equipo = %s", (self.equipo['id'],))
            fila = c.fetchone()
        try:
            self.bandejas = {int(k): v for k, v in json.loads((fila or {}).get('bandejas') or '{}').items()}
        except (TypeError, ValueError):
            self.bandejas = {}

    def _guardar_estado(self, registros, conectado, error, validaciones=None):
        clave = (tuple(registros or ()), conectado, error, tuple(sorted(self.bandejas.items())))
        ahora = time.monotonic()
        if clave == self._ultimo and not validaciones and ahora - self._ultimo_latido < LATIDO:
            return
        sets = ["conectado = %s", "registros = %s", "bandejas = %s", "error = %s", "controlador = %s",
                "fecha_lectura = %s"]
        params = [1 if conectado else 0, json.dumps(registros) if registros is not None else None,
                  json.dumps({str(k): v for k, v in self.bandejas.items()}), (error or None) and error[:500],
                  identificacion(), self.ahora()]
        for boca in validaciones or ():
            sets.append(f"validacion_b{boca} = %s")
            params.append(self.ahora())
        with self.conn.cursor() as c:
            c.execute(f"UPDATE vlm_estado SET {', '.join(sets)} WHERE id_equipo = %s", (*params, self.equipo['id']))
        self._ultimo, self._ultimo_latido = clave, ahora

    def _terminar(self, cursor, comando, estado, error=None):
        cursor.execute("UPDATE vlm_comandos SET estado = %s, error = %s, fecha_fin = %s WHERE id = %s",
                       (estado, (error or None) and error[:500], self.ahora(), comando['id']))
        if estado == 'error':
            logger.warning('VLM %s: orden %s %s falló: %s', self.equipo['codigo'], comando['id'], comando['tipo'], error)

    # ── ciclo ──
    def ciclo(self):
        """Una vuelta completa. Devuelve el estado leído (o None si no hay conexión)."""
        try:
            if not self.cliente.conectado:
                self.cliente.conectar()
            registros = self.cliente.leer(0, plc.CANTIDAD_REGISTROS)
            estado = plc.leer_estado(registros, self.equipo)
            validaciones = self._validaciones(estado)
            self._ordenes(estado, registros)
            self._sincronizar_bandejas(estado)
            self._guardados(estado, registros, validaciones)
            self._guardar_estado(registros, True, None, validaciones)
            self.conn.commit()
            return estado
        except ModbusError as e:
            self.cliente.cerrar()
            self.conn.rollback()
            self._guardar_estado(None, False, str(e))
            self.conn.commit()
            return None

    def _validaciones(self, estado):
        bocas = [b for b, d in estado['bocas'].items() if d['validacion']]
        for boca in bocas:
            self.cliente.escribir(plc.VALIDACION[boca], 0)
        return bocas

    def _ordenes(self, estado, registros):
        with self.conn.cursor() as c:
            c.execute("""SELECT * FROM vlm_comandos WHERE id_equipo = %s AND estado IN ('pendiente', 'enviado')
                         ORDER BY id FOR UPDATE""", (self.equipo['id'],))
            comandos = c.fetchall()
            enviado = next((x for x in comandos if x['estado'] == 'enviado'), None)
            if enviado:
                self._seguir(c, enviado, estado, registros)
                return
            for comando in comandos:
                if self._intentar(c, comando, estado):
                    return

    def _seguir(self, c, comando, estado, registros):
        boca = comando['boca']
        if estado['almacen'] == plc.EN_ALARMA:
            self._terminar(c, comando, 'error', 'El equipo entró en alarma.')
            return
        ocupadas = {e for e, o in estado['bocas'][boca]['estaciones'].items() if o}
        antes = self._al_enviar.get(comando['id'])          # None si el controlador se reinició en el medio
        quieto = estado['almacen'] != plc.EN_MOVIMIENTO
        if comando['tipo'] == 'traer' and registros[plc.ORDEN[boca]] == 0 and quieto                 and (antes is None or ocupadas - antes):
            nuevas = sorted(ocupadas - antes) if antes is not None else sorted(ocupadas - set(self.bandejas))
            if nuevas:
                self.bandejas[nuevas[0]] = comando['valor']
            self._al_enviar.pop(comando['id'], None)
            self._terminar(c, comando, 'hecho')
        elif comando['tipo'] == 'guardar' and registros[plc.GUARDAR[boca]] == 0 and quieto                 and (antes is None or antes - ocupadas):
            self._al_enviar.pop(comando['id'], None)
            self._terminar(c, comando, 'hecho')
        elif comando['fecha_envio'] and self.ahora() - comando['fecha_envio'] > timedelta(seconds=TIEMPO_ORDEN):
            self._terminar(c, comando, 'error', f'El equipo no terminó la orden en {TIEMPO_ORDEN} segundos.')

    def _intentar(self, c, comando, estado):
        """Manda la orden si se puede. True si la mandó (o la cerró) y hay que esperar al próximo ciclo."""
        boca, tipo, valor = comando['boca'], comando['tipo'], comando['valor']
        if tipo not in TIPOS or boca not in estado['bocas']:
            self._terminar(c, comando, 'error', 'Orden inválida para este equipo.')
            return False
        if tipo in ('led_origen', 'led_destino'):
            self.cliente.escribir(plc.registro_led(self.equipo, boca, tipo == 'led_destino'), valor or 0)
            c.execute("UPDATE vlm_comandos SET estado = 'hecho', fecha_envio = %s, fecha_fin = %s WHERE id = %s",
                      (self.ahora(), self.ahora(), comando['id']))
            return False
        motivo = plc.motivo_no_traer(estado, boca) if tipo == 'traer' else plc.motivo_no_guardar(estado, boca)
        if motivo:
            if self.ahora() - comando['fecha_creacion'] > timedelta(seconds=TIEMPO_PENDIENTE):
                self._terminar(c, comando, 'error', f'No se pudo enviar: {motivo}')
                return False
            return True                    # espera su turno: las que siguen no se adelantan
        self._al_enviar[comando['id']] = {e for e, o in estado['bocas'][boca]['estaciones'].items() if o}
        if tipo == 'traer':
            self.cliente.escribir(plc.BANDEJA[boca], valor)
            if self.pausa_escritura:
                time.sleep(self.pausa_escritura)
            self.cliente.escribir(plc.ORDEN[boca], 1)
        else:
            self.cliente.escribir(plc.GUARDAR[boca], 1)
        c.execute("UPDATE vlm_comandos SET estado = 'enviado', fecha_envio = %s WHERE id = %s",
                  (self.ahora(), comando['id']))
        return True

    def _guardados(self, estado, registros, validaciones):
        """Avanza los guardados con el PLC y deja encendidos sus LED (y apaga los que ya no van)."""
        with self.conn.cursor() as c:
            c.execute("SAVEPOINT vlm_guardados")
            try:
                leds = vlm_guardado_plc.coordinar(c, self.conn, self.equipo, estado, self.bandejas, validaciones,
                                                  self.ahora())
            except Exception:
                c.execute("ROLLBACK TO SAVEPOINT vlm_guardados")
                logger.exception('VLM %s: no se pudieron avanzar los guardados.', self.equipo['codigo'])
                return
        for estacion in set(self._leds_guardado) - set(leds):
            self.cliente.escribir(plc.LED_ORIGEN[estacion], 0)
        for estacion, led in leds.items():
            if registros[plc.LED_ORIGEN[estacion]] != led:
                self.cliente.escribir(plc.LED_ORIGEN[estacion], led)
        self._leds_guardado = leds

    def _sincronizar_bandejas(self, estado):
        """Una estación libre ya no tiene bandeja (guardado desde Taurus o desde la consola del equipo)."""
        for datos in estado['bocas'].values():
            for e, ocupada in datos['estaciones'].items():
                if not ocupada:
                    self.bandejas.pop(e, None)

    def cerrar(self):
        self.cliente.cerrar()
