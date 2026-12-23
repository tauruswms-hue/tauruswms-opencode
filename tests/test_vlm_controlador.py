"""VLM fase 1: cliente Modbus, perfil del PLC, controlador contra el simulador, consola y LED de compartimentos."""

import json
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta

import pytest

from modules import vlm
from modules import vlm_plc as plc
from modules.modbus import ClienteModbus, ModbusError
from modules.vlm_controlador import Controlador
from modules.vlm_simulador import ServidorSimulado, SimuladorPLC
from modules.vlm_simulador_web import ServidorWeb, cargar_compartimentos
from tests.conftest import requires_db

PREFIJO = 'ZZVC'


def _codigo():
    return PREFIJO + uuid.uuid4().hex[:6].upper()


def test_cliente_modbus_contra_el_simulador():
    simulador = SimuladorPLC({1: [1]})
    servidor = ServidorSimulado(simulador)
    puerto = servidor.iniciar()
    try:
        with ClienteModbus('127.0.0.1', puerto, timeout=2) as cliente:
            registros = cliente.leer(0, plc.CANTIDAD_REGISTROS)
            assert len(registros) == 23 and registros[plc.MODO_PC[1]] == 1
            cliente.escribir(plc.LED_ORIGEN[1], 12)
            assert cliente.leer(plc.LED_ORIGEN[1], 1) == [12]
            with pytest.raises(ModbusError, match='dirección de registro inválida'):
                cliente.leer(20, 10)
    finally:
        servidor.detener()
    with pytest.raises(ModbusError, match='No se pudo conectar'):
        ClienteModbus('127.0.0.1', puerto, timeout=0.5).conectar()


def test_reglas_del_perfil():
    equipo = {'bocas': 2, 'estaciones_boca1': '1,2', 'estaciones_boca2': '3'}
    r = [0] * 23
    r[plc.MODO_PC[1]] = 1
    estado = plc.leer_estado(r, equipo)
    assert plc.motivo_no_traer(estado, 1) is None
    assert 'modo PLC' in plc.motivo_no_traer(estado, 2)
    assert 'No hay bandeja' in plc.motivo_no_guardar(estado, 1)
    r[plc.ESTADO_ESTACION[1]] = r[plc.ESTADO_ESTACION[2]] = 1
    r[plc.ESTADO_ALMACEN] = plc.ELEVADOR_OCUPADO
    estado = plc.leer_estado(r, equipo)
    assert 'elevador ocupado' in plc.motivo_no_traer(estado, 1)
    assert plc.motivo_no_guardar(estado, 1) is None                    # con el elevador ocupado se puede guardar
    assert plc.registro_led(equipo, 2) == plc.LED_ORIGEN[3] and plc.registro_led(equipo, 1, True) == plc.LED_DESTINO[1]
    assert vlm.numero_bandeja('B07') == 7 and vlm.numero_bandeja('') is None


@pytest.fixture
def equipo_vlm(usuario_wms):
    """Un VLM de 3 bandejas x 2 compartimentos, una boca con dos estaciones, conectado al simulador."""
    from modules.db_config import get_db_connection
    tenant = usuario_wms['tenant_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, '', %s)", (_codigo(), tenant))
    id_tipo = cur.lastrowid
    cur.execute("INSERT INTO tipos_almacenamiento (codigo, nombre, automatizado, activo, tenant_id) VALUES (%s, 'VLM', 1, 1, %s)",
                (_codigo(), tenant))
    id_almac = cur.lastrowid
    codigo = _codigo()
    vlm.generar(cur, tenant, {'equipo': codigo, 'bandejas': 3, 'compartimentos': 2,
                              'id_tipoubicacion': id_tipo, 'id_tipo_almacenamiento': id_almac})
    simulador = SimuladorPLC({1: [1, 2]}, duracion=0.05)
    servidor = ServidorSimulado(simulador)
    puerto = servidor.iniciar()
    cur.execute("""INSERT INTO vlm_equipos (codigo, nombre, tipo, bocas, estaciones_boca1, indicador, indicador_max,
                                            protocolo, host, puerto, unit_id, timeout_ms, intervalo_ms, activo, tenant_id)
                   VALUES (%s, 'VLM de prueba', 'VLM', 1, '1,2', 'led', 32, 'modbus_tcp', '127.0.0.1', %s, 1, 1000, 500, 1, %s)""",
                (codigo, puerto, tenant))
    id_equipo = cur.lastrowid
    conn.commit()
    datos = {'id': id_equipo, 'codigo': codigo, 'tenant': tenant, 'simulador': simulador, 'servidor': servidor,
             'conn': conn}
    try:
        yield datos
    finally:
        servidor.detener()
        conn.rollback()
        cur = conn.cursor()
        cur.execute("DELETE FROM vlm_equipos WHERE codigo LIKE %s", (PREFIJO + '%',))      # arrastra estado y órdenes
        cur.execute("DELETE FROM ubicaciones WHERE pasillo LIKE %s", (PREFIJO + '%',))
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        cur.execute("DELETE FROM tipoubicacion WHERE id = %s", (id_tipo,))
        conn.commit()
        conn.close()


def _controlador(equipo_vlm):
    from modules.db_config import get_db_connection
    conn = get_db_connection()
    with conn.cursor() as c:
        c.execute("SELECT * FROM vlm_equipos WHERE id = %s", (equipo_vlm['id'],))
        fila = c.fetchone()
    return Controlador(fila, conn, pausa_escritura=0), conn


def _girar(controlador, veces=1):
    estado = None
    for _ in range(veces):
        estado = controlador.ciclo()
        time.sleep(0.08)
    return estado


def _ordenes(equipo_vlm):
    conn = equipo_vlm['conn']
    conn.commit()
    with conn.cursor() as c:
        c.execute("SELECT * FROM vlm_comandos WHERE id_equipo = %s ORDER BY id", (equipo_vlm['id'],))
        return c.fetchall()


def _mandar(client, equipo_vlm, tipo, valor=None, boca=1):
    return client.post(f'/vlm/comando/{equipo_vlm["id"]}', json={'tipo': tipo, 'boca': boca, 'valor': valor})


@requires_db
def test_una_boca_con_cuatro_estaciones(logged_client, equipo_vlm):
    """Las 4 estaciones en la misma boca: trae cuatro bandejas antes de pedir que se guarde una."""
    conn = equipo_vlm['conn']
    with conn.cursor() as c:
        c.execute("UPDATE vlm_equipos SET estaciones_boca1 = '1,2,3,4' WHERE id = %s", (equipo_vlm['id'],))
    conn.commit()
    equipo_vlm['simulador'].estaciones = {1: [1, 2, 3, 4]}
    controlador, _ = _controlador(equipo_vlm)
    try:
        for bandeja in (1, 2, 3, 1):
            assert _mandar(logged_client, equipo_vlm, 'traer', bandeja).get_json()['ok']
            _girar(controlador, 3)
        assert [o['estado'] for o in _ordenes(equipo_vlm)] == ['hecho'] * 4
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert estado['bandejas'] == {'1': 1, '2': 2, '3': 3, '4': 1}
        assert estado['estado']['bocas']['1']['estaciones'] == {'1': True, '2': True, '3': True, '4': True}
        assert 'No hay estación libre' in plc.motivo_no_traer(controlador.ciclo(), 1)
        html = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}').get_data(as_text=True)
        assert all(f'data-estacion="{e}"' in html for e in (1, 2, 3, 4))
    finally:
        controlador.cerrar()


@requires_db
def test_traer_guardar_led_y_validar_por_el_controlador(logged_client, equipo_vlm):
    sim = equipo_vlm['simulador']
    estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
    assert estado['conexion']['texto'] == 'El controlador no está corriendo'

    controlador, conn = _controlador(equipo_vlm)
    try:
        assert _mandar(logged_client, equipo_vlm, 'traer', 2).get_json()['ok']
        _girar(controlador)
        assert [o['estado'] for o in _ordenes(equipo_vlm)] == ['enviado']
        assert sim.registros[plc.BANDEJA[1]] == 2
        _girar(controlador, 2)
        assert [o['estado'] for o in _ordenes(equipo_vlm)] == ['hecho']

        # La segunda bandeja va a la otra estación de la boca
        assert _mandar(logged_client, equipo_vlm, 'traer', 3).get_json()['ok']
        _girar(controlador, 3)
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert estado['conexion']['conectado'] and estado['bandejas'] == {'1': 2, '2': 3}
        assert estado['estado']['bocas']['1']['estaciones'] == {'1': True, '2': True}

        # Sin estación libre la orden espera; vencido el plazo queda en error con el motivo
        assert _mandar(logged_client, equipo_vlm, 'traer', 1).get_json()['ok']
        _girar(controlador)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'pendiente'
        with conn.cursor() as c:
            c.execute("UPDATE vlm_comandos SET fecha_creacion = %s WHERE id = %s",
                      (datetime.now() - timedelta(minutes=5), _ordenes(equipo_vlm)[-1]['id']))
        conn.commit()
        _girar(controlador)
        ultima = _ordenes(equipo_vlm)[-1]
        assert ultima['estado'] == 'error' and 'No hay estación libre' in ultima['error']

        # Guardar libera la estación con la bandeja más vieja
        assert _mandar(logged_client, equipo_vlm, 'guardar').get_json()['ok']
        _girar(controlador, 3)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'hecho'
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert estado['bandejas'] == {'2': 3}

        # LED de origen y de destino (los de la primera estación de la boca)
        assert _mandar(logged_client, equipo_vlm, 'led_origen', 7).get_json()['ok']
        assert _mandar(logged_client, equipo_vlm, 'led_destino', 4).get_json()['ok']
        _girar(controlador, 2)
        assert (sim.registros[plc.LED_ORIGEN[1]], sim.registros[plc.LED_DESTINO[1]]) == (7, 4)
        assert [o['estado'] for o in _ordenes(equipo_vlm)[-2:]] == ['hecho', 'hecho']

        # El botón Validar del equipo: se registra y el registro vuelve a 0
        sim.validar(1)
        _girar(controlador)
        assert sim.registros[plc.VALIDACION[1]] == 0
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert estado['validaciones']['1']
        assert 'Consola ' + equipo_vlm['codigo'] in logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}').get_data(as_text=True)
    finally:
        controlador.cerrar()
        conn.close()


@requires_db
def test_modo_plc_alarma_y_corte_de_conexion(logged_client, equipo_vlm):
    sim = equipo_vlm['simulador']
    controlador, conn = _controlador(equipo_vlm)
    try:
        sim.modo_pc(1, False)
        _girar(controlador)
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert 'modo PLC' in estado['estado']['bocas']['1']['puede_traer']
        assert _mandar(logged_client, equipo_vlm, 'traer', 1).get_json()['ok']
        _girar(controlador, 2)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'pendiente'          # espera a que pasen a modo PC
        sim.modo_pc(1, True)
        _girar(controlador)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'enviado'

        _girar(controlador, 2)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'hecho'

        # Alarma con una orden en curso: queda en error
        sim.duracion = 5
        assert _mandar(logged_client, equipo_vlm, 'traer', 2).get_json()['ok']
        _girar(controlador, 2)
        sim.alarma()
        _girar(controlador)
        assert _ordenes(equipo_vlm)[-1]['estado'] == 'error'
        assert 'alarma' in _ordenes(equipo_vlm)[-1]['error']

        # Sin conexión: el estado lo dice y la consola también
        equipo_vlm['servidor'].detener()
        assert controlador.ciclo() is None
        conn.commit()
        estado = logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()
        assert not estado['conexion']['conectado'] and estado['conexion']['texto'] == 'Sin conexión con el PLC'
        assert estado['error']
    finally:
        controlador.cerrar()
        conn.close()


@requires_db
def test_validaciones_de_las_ordenes_y_led_de_los_compartimentos(logged_client, equipo_vlm):
    for tipo, valor, boca, error in (('traer', 99, 1, 'no tiene la bandeja 99'), ('traer', 1, 2, 'entre 1 y 1'),
                                     ('led_origen', 40, 1, 'entre 0 y 32'), ('otra', 1, 1, 'Orden inválida')):
        r = _mandar(logged_client, equipo_vlm, tipo, valor, boca)
        assert r.status_code == 400 and error in r.get_json()['msg'], (tipo, valor, boca)

    conn = equipo_vlm['conn']
    with conn.cursor() as c:
        c.execute("SELECT id, estante FROM ubicaciones WHERE pasillo = %s ORDER BY codigo", (equipo_vlm['codigo'],))
        compartimentos = c.fetchall()
        c.execute("SELECT id FROM ubicaciones WHERE pasillo IS NULL OR pasillo <> %s LIMIT 1", (equipo_vlm['codigo'],))
        ajena = c.fetchone()
    url = f'/vlm/indicador/{equipo_vlm["id"]}'
    assert logged_client.post(url, json={'id_ubicacion': compartimentos[0]['id'], 'valor': '5'}).get_json() == {'ok': True, 'valor': 5}
    r = logged_client.post(url, json={'id_ubicacion': compartimentos[0]['id'], 'valor': '33'})
    assert r.status_code == 400 and 'entre 1 y 32' in r.get_json()['msg']
    if ajena:
        r = logged_client.post(url, json={'id_ubicacion': ajena['id'], 'valor': '1'})
        assert r.status_code == 400 and 'no es de este equipo' in r.get_json()['msg']
    conn.commit()
    with conn.cursor() as c:
        c.execute("SELECT indicador FROM ubicaciones WHERE id = %s", (compartimentos[0]['id'],))
        assert c.fetchone()['indicador'] == 5
    assert logged_client.post(url, json={'id_ubicacion': compartimentos[0]['id'], 'valor': ''}).get_json()['valor'] is None

    # Tope de órdenes en espera
    for _ in range(10):
        assert _mandar(logged_client, equipo_vlm, 'guardar').get_json()['ok']
    r = _mandar(logged_client, equipo_vlm, 'guardar')
    assert r.status_code == 400 and 'órdenes esperando' in r.get_json()['msg']

    # Un equipo manual no recibe órdenes
    with conn.cursor() as c:
        c.execute("UPDATE vlm_equipos SET protocolo = 'manual' WHERE id = %s", (equipo_vlm['id'],))
    conn.commit()
    r = _mandar(logged_client, equipo_vlm, 'guardar')
    assert r.status_code == 400 and 'manual' in r.get_json()['msg']


def _web(puerto, ruta, datos=None, tipo='application/json'):
    """GET (sin datos) o POST al VLM virtual; devuelve (status, JSON o texto)."""
    pedido = urllib.request.Request(f'http://127.0.0.1:{puerto}{ruta}', method='POST' if datos is not None else 'GET',
                                    data=None if datos is None else json.dumps(datos).encode(),
                                    headers={'Content-Type': tipo} if datos is not None else {})
    try:
        with urllib.request.urlopen(pedido, timeout=3) as r:
            cuerpo, status = r.read().decode(), r.status
    except urllib.error.HTTPError as e:
        cuerpo, status = e.read().decode(), e.code
    try:
        return status, json.loads(cuerpo)
    except ValueError:
        return status, cuerpo


def test_vlm_virtual_en_el_navegador():
    """La página, el estado (movimiento, estación, LED con el compartimento encendido, historial) y los botones."""
    sim = SimuladorPLC({1: [1, 2], 2: [3]}, duracion=0.05)
    mapa = {4: [{'numero': 1, 'codigo': 'V-B04-C01', 'indicador': 41}, {'numero': 2, 'codigo': 'V-B04-C02', 'indicador': 42}]}
    web = ServidorWeb(sim, compartimentos=mapa, titulo='V')
    puerto = web.iniciar()
    try:
        status, html = _web(puerto, '/')
        assert status == 200 and 'VLM virtual' in html
        sim.escribir(plc.BANDEJA[1], 4)
        sim.escribir(plc.ORDEN[1], 1)
        estado = _web(puerto, '/estado')[1]
        assert estado['almacen'] == plc.EN_MOVIMIENTO and estado['accion'] == {**estado['accion'], 'tipo': 'traer', 'bandeja': 4}
        time.sleep(0.08)
        sim.avanzar()
        sim.escribir(plc.LED_ORIGEN[1], 42)
        sim.escribir(plc.LED_DESTINO[1], 3)
        estado = _web(puerto, '/estado')[1]
        e1 = estado['bocas'][0]['estaciones'][0]
        assert (e1['bandeja'], e1['led_origen_codigo'], e1['led_destino']) == (4, 'V-B04-C02', 3)
        assert [c['encendido'] for c in e1['compartimentos']] == [False, True]
        assert estado['bocas'][0]['estaciones'][1]['bandeja'] is None and estado['titulo'] == 'V'
        textos = [h['texto'] for h in estado['historial']]
        assert textos[:2] == ['LED de destino de la estación 1: cajón 3', 'LED de origen de la estación 1: 42']
        assert 'Bandeja 4 en la estación 1 (boca 1)' in textos and 'Traer la bandeja a la boca 1' in textos

        # Botones del operario
        status, r = _web(puerto, '/accion', {'accion': 'validar', 'boca': 2})
        assert status == 200 and r['ok'] and sim.registros[plc.VALIDACION[2]] == 1
        assert _web(puerto, '/accion', {'accion': 'modo', 'boca': 1, 'activo': False})[1]['ok']
        assert sim.registros[plc.MODO_PC[1]] == 0
        assert _web(puerto, '/accion', {'accion': 'alarma'})[1]['estado']['almacen'] == plc.EN_ALARMA
        assert _web(puerto, '/accion', {'accion': 'reponer'})[1]['estado']['almacen'] == plc.REPOSO
        assert _web(puerto, '/accion', {'accion': 'validar', 'boca': 9}) == (400, {'ok': False, 'error': 'El simulador no tiene la boca 9'})
        assert _web(puerto, '/accion', {'accion': 'nada'})[0] == 400
        # Un formulario de otro sitio no puede mandar JSON: se rechaza
        assert _web(puerto, '/accion', {'accion': 'alarma'}, tipo='application/x-www-form-urlencoded')[0] == 415
        assert sim.registros[plc.ESTADO_ALMACEN] == plc.REPOSO
    finally:
        web.detener()


@requires_db
def test_vlm_virtual_con_el_controlador(logged_client, equipo_vlm):
    """Los compartimentos del equipo salen de la base; Validar desde la página lo registra el controlador."""
    sim, conn = equipo_vlm['simulador'], equipo_vlm['conn']
    with conn.cursor() as c:
        c.execute("UPDATE ubicaciones SET indicador = 17 WHERE pasillo = %s AND codigo LIKE %s",
                  (equipo_vlm['codigo'], '%-B02-C02'))
        conn.commit()
        mapa = cargar_compartimentos(c, equipo_vlm['codigo'], equipo_vlm['tenant'])
        with pytest.raises(ValueError, match='No hay compartimentos'):
            cargar_compartimentos(c, equipo_vlm['codigo'] + 'X')
    assert sorted(mapa) == [1, 2, 3] and [x['indicador'] for x in mapa[2]] == [0, 17]
    web = ServidorWeb(sim, compartimentos=mapa, titulo=equipo_vlm['codigo'])
    puerto = web.iniciar()
    controlador, conn_ctl = _controlador(equipo_vlm)
    try:
        assert _mandar(logged_client, equipo_vlm, 'traer', 2).get_json()['ok']
        assert _mandar(logged_client, equipo_vlm, 'led_origen', 17).get_json()['ok']
        _girar(controlador, 4)
        e1 = _web(puerto, '/estado')[1]['bocas'][0]['estaciones'][0]
        assert (e1['bandeja'], e1['led_origen_codigo']) == (2, f"{equipo_vlm['codigo']}-B02-C02")
        assert _web(puerto, '/accion', {'accion': 'validar', 'boca': 1})[1]['ok']
        _girar(controlador)
        assert sim.registros[plc.VALIDACION[1]] == 0
        assert logged_client.get(f'/vlm/consola/{equipo_vlm["id"]}/estado').get_json()['validaciones']['1']
        assert 'Validar de la boca 1 leído' in [h['texto'] for h in _web(puerto, '/estado')[1]['historial']]
    finally:
        controlador.cerrar()
        conn_ctl.close()
        web.detener()
