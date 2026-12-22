"""VLM fases 4 y 5: consultas, mover entre compartimentos, inventario (con el PLC), migración desde VICS y
puesta en marcha. Usa la empresa de prueba de test_vlm_picking (VLM de 2 bandejas x 2 compartimentos con
stock en B01-C01, B01-C02 y B02-C01). Requisito: MySQL.
"""

import io
import time

from conftest import requires_db
from test_vlm_picking import _consulta, _flashes, _stock, empresa, web  # noqa: F401  (fixtures)

from modules.db_config import get_db_connection
from modules.vlm_controlador import Controlador
from modules.vlm_plc import LED_ORIGEN
from modules.vlm_simulador import ServidorSimulado, SimuladorPLC


def _movimientos(datos, accion):
    return _consulta(datos, "SELECT id_ubicacion, id_contenedor, cantidad FROM stock_movimientos WHERE tenant_id = %s "
                     "AND accion = %s ORDER BY id", (datos['tenant_id'], accion))


@requires_db
def test_consultas_y_mover_dentro_del_equipo(web, empresa):  # noqa: F811
    equipo, comp = empresa['equipo'], empresa['comp']
    base = f'/vlm/consultas/{equipo}'
    html = web.get(base).get_data(as_text=True)
    assert 'Bandeja 1' in html and 'Bandeja 2' in html
    assert empresa['cont']['X1'] in web.get(base + '?tab=contenido').get_data(as_text=True)
    assert empresa['cont']['X2'] not in web.get(base + '?tab=contenido&bandeja=1').get_data(as_text=True)
    assert web.get(base + '?tab=movimientos').status_code == 200
    assert 'PV-A' in web.get(base + '?tab=rotacion').get_data(as_text=True)
    assert 'Consultas' in web.get('/vlm').get_data(as_text=True)

    mover = f'/vlm/mover/{equipo}'
    # Unidades: al contenedor del compartimento destino
    web.post(mover, data={'id_ubicacion': comp['B01-C01'], 'id_contenedor': empresa['cont']['X1'], 'id_material': empresa['mat']['PV-A'],
                          'id_destino': comp['B02-C02'], 'modo': 'unidades', 'cantidad': '4'})
    assert 'movido(s)' in _flashes(web)[0]
    vc = f"VC{comp['B02-C02']:08d}"
    destino = _consulta(empresa, "SELECT Lote, StockTotal FROM stockcontable WHERE IDContenedor = %s", (vc,))
    assert (destino[0]['Lote'], float(destino[0]['StockTotal'])) == ('L1', 4) and _stock(empresa, 'X1') == (6, 6, 0)
    # Otro lote del mismo material no se mezcla; no se mueve más de lo disponible
    for datos, error in (({'id_contenedor': empresa['cont']['X2'], 'id_ubicacion': comp['B02-C01'], 'cantidad': '1'}, 'ya tiene este material'),
                         ({'id_contenedor': empresa['cont']['X1'], 'id_ubicacion': comp['B01-C01'], 'cantidad': '50'}, 'disponible'),
                         ({'id_contenedor': empresa['cont']['X1'], 'id_ubicacion': comp['B01-C01'], 'cantidad': '1',
                           'id_destino': comp['B01-C01']}, 'distinto del origen')):
        web.post(mover, data={'id_material': empresa['mat']['PV-A'], 'id_destino': comp['B02-C02'], 'modo': 'unidades', **datos})
        assert error in _flashes(web)[0], datos
    # Caja entera: conserva el contenedor
    web.post(mover, data={'id_ubicacion': comp['B01-C02'], 'id_contenedor': empresa['cont']['X3'], 'id_destino': comp['B02-C02'],
                          'modo': 'caja'})
    assert 'Caja' in _flashes(web)[0]
    caja = _consulta(empresa, "SELECT Ubicacion FROM stockcontable WHERE IDContenedor = %s", (empresa['cont']['X3'],))
    assert caja[0]['Ubicacion'] == comp['B02-C02']
    assert [float(m['cantidad']) for m in _movimientos(empresa, 'MOVIMIENTO_VLM')] == [-4, 4, -20, 20]
    assert 'MOVIMIENTO_VLM' in web.get(base + '?tab=movimientos&bandeja=2').get_data(as_text=True)


@requires_db
def test_inventario_del_vlm_a_mano_y_con_el_plc(web, empresa):  # noqa: F811
    simulador = SimuladorPLC({1: [1]}, duracion=0.05)
    servidor = ServidorSimulado(simulador)
    puerto = servidor.iniciar()
    controlador = None
    try:
        cur = empresa['wms'].cursor()
        cur.execute("""INSERT INTO vlm_equipos (codigo, nombre, bocas, estaciones_boca1, indicador, protocolo, host, puerto,
                                                unit_id, timeout_ms, intervalo_ms, activo, tenant_id)
                       VALUES (%s, 'VLM', 1, '1', 'led', 'modbus_tcp', '127.0.0.1', %s, 1, 1000, 500, 1, %s)""",
                    (empresa['equipo'], puerto, empresa['tenant_id']))
        empresa['wms'].commit()
        cur.execute("SELECT * FROM vlm_equipos WHERE codigo = %s AND tenant_id = %s", (empresa['equipo'], empresa['tenant_id']))
        fila_equipo = cur.fetchone()

        assert empresa['equipo'] in web.get('/vlm/inventario').get_data(as_text=True)
        web.post('/vlm/inventario/crear', data={'equipo': empresa['equipo'], 'bandeja_desde': '3', 'bandeja_hasta': '4'})
        assert 'No hay compartimentos' in _flashes(web)[0]
        web.post('/vlm/inventario/crear', data={'equipo': empresa['equipo'], 'bandeja_desde': '1', 'bandeja_hasta': '1'})
        assert '2 posición(es)' in _flashes(web)[0]
        vinv = _consulta(empresa, "SELECT id_vlm_inventario, id_inventario FROM vlm_inventarios WHERE tenant_id = %s",
                         (empresa['tenant_id'],))[0]
        lineas = _consulta(empresa, "SELECT id, id_contenedor FROM inventarios_detalle WHERE id_inventario = %s",
                           (vinv['id_inventario'],))
        por_contenedor = {l['id_contenedor']: l['id'] for l in lineas}
        assert set(por_contenedor) == {empresa['cont']['X1'], empresa['cont']['X3']}
        url = f"/vlm/inventario/ver/{vinv['id_vlm_inventario']}"
        assert 'Usar el equipo' in web.get(url).get_data(as_text=True)
        # A mano, con diferencia
        r = web.post(f"/inventario/linea/{por_contenedor[empresa['cont']['X3']]}/contar", json={'cantidad': 18}).get_json()
        assert r['ok'] and r['diferencia'] == -2
        # Con el equipo: trae la bandeja 1, enciende B01-C01 y Validar registra que coincide
        assert web.post(f"/vlm/inventario/equipo/{vinv['id_vlm_inventario']}", json={'accion': 'iniciar'}).get_json()['ok']
        controlador = Controlador(fila_equipo, get_db_connection(), pausa_escritura=0)

        def girar_hasta(condicion, vueltas=60):
            for _ in range(vueltas):
                controlador.ciclo()
                if condicion():
                    return True
                time.sleep(0.06)
            return False

        assert girar_hasta(lambda: simulador.registros[LED_ORIGEN[1]] == 11)
        simulador.validar(1)
        assert girar_hasta(lambda: simulador.registros[LED_ORIGEN[1]] == 0 and not simulador.registros[13])
        estado = _consulta(empresa, "SELECT estado, boca FROM vlm_inventarios WHERE id_vlm_inventario = %s",
                           (vinv['id_vlm_inventario'],))[0]
        assert (estado['estado'], estado['boca']) == ('Terminado', None)
        contado = _consulta(empresa, "SELECT stock_sistema, stock_contado, usuario_conteo FROM inventarios_detalle WHERE id = %s",
                            (por_contenedor[empresa['cont']['X1']],))[0]
        assert contado['stock_contado'] == contado['stock_sistema']
    finally:
        if controlador:
            controlador.cerrar()
            controlador.conn.close()
        servidor.detener()


def _archivo(texto):
    return (io.BytesIO(texto.encode('utf-8')), 'vics.csv')


@requires_db
def test_migracion_desde_vics_y_puesta_en_marcha(web, empresa):  # noqa: F811
    equipo, comp = empresa['equipo'], empresa['comp']
    url = f'/vlm/migracion/{equipo}'
    html = web.get(url).get_data(as_text=True)
    assert 'Configurar el equipo' in html and 'Migración desde VICS' in html
    malo = ('bandeja,compartimento,material,lote,vencimiento,tipo_stock,cantidad,indicador\n'
            '1,1,PV-A,L1,,,3,\n'          # ya tiene stock
            '9,1,PV-A,,,,1,\n'            # no existe
            '2,2,NOEXISTE,,,,1,\n'
            '2,2,PV-C,,31/02/2030,,1,\n')
    html = web.post(url, data={'accion': 'revisar', 'archivo': _archivo(malo)},
                    content_type='multipart/form-data').get_data(as_text=True)
    for error in ('ya tiene stock', 'no tiene la bandeja 9', 'NOEXISTE', 'vencimiento'):
        assert error in html, error
    bueno = ('bandeja,compartimento,material,lote,vencimiento,tipo_stock,cantidad,indicador\n'
             '2,2,pv-c,l9,2030-12-31,,7,22\n'
             '2,2,PV-C,L9,2030-12-31,,3,\n'
             '1,2,,,,,,15\n')
    html = web.post(url, data={'accion': 'revisar', 'archivo': _archivo(bueno)},
                    content_type='multipart/form-data').get_data(as_text=True)
    assert 'Está todo bien' in html
    assert not _consulta(empresa, "SELECT 1 FROM stockcontable WHERE Ubicacion = %s", (comp['B02-C02'],))
    web.post(url, data={'accion': 'importar', 'archivo': _archivo(bueno)}, content_type='multipart/form-data')
    assert 'Migración aplicada: 1 posición(es)' in _flashes(web)[0]
    fila = _consulta(empresa, "SELECT IDContenedor, Lote, StockTotal, FechaVencimiento FROM stockcontable WHERE Ubicacion = %s",
                     (comp['B02-C02'],))[0]
    assert (fila['IDContenedor'], fila['Lote'], float(fila['StockTotal'])) == (f"VC{comp['B02-C02']:08d}", 'L9', 10)
    leds = {f['id']: f['indicador'] for f in _consulta(empresa, "SELECT id, indicador FROM ubicaciones WHERE id IN (%s, %s)",
                                                         (comp['B02-C02'], comp['B01-C02']))}
    assert leds == {comp['B02-C02']: 22, comp['B01-C02']: 15}
    assert [float(m['cantidad']) for m in _movimientos(empresa, 'MIGRACION_VLM')] == [10]
    # Repetir la importación no duplica: el compartimento ya tiene stock
    html = web.post(url, data={'accion': 'importar', 'archivo': _archivo(bueno)},
                    content_type='multipart/form-data').get_data(as_text=True)
    assert 'ya tiene stock' in html and 'No se importó nada' in html
    assert '4 compartimento(s) con stock' in web.get(url).get_data(as_text=True)
