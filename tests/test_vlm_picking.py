"""VLM fase 3: picking de pedidos desde un VLM (multipedido con cajones), a mano y con el PLC.

Crea una empresa propia (un VLM de 2 bandejas x 2 compartimentos, un muelle, un transporte, materiales
con stock en los compartimentos y pedidos en Trabajo) y la borra al final. Requisito: MySQL.
"""

import datetime
import time
import uuid
from decimal import Decimal

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules import vlm
from modules.db_config import _get_admin_connection, get_db_connection
from modules.vlm_controlador import Controlador
from modules.vlm_plc import LED_DESTINO, LED_ORIGEN
from modules.vlm_simulador import ServidorSimulado, SimuladorPLC

PASSWORD = 'Test@2024!'


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:5].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa picking VLM', 1)", ('TPV' + suf,))
    tid = ca.lastrowid
    username = 'tpv' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Preparador', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, soporte_picking, tenant_id) VALUES ('VLM', '', 1, %s)", (tid,))
    tipo_vlm = cw.lastrowid
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, soporte_picking, tenant_id) VALUES ('Muelle', 'S', 0, %s)", (tid,))
    salida = cw.lastrowid
    cw.execute("INSERT INTO tipos_almacenamiento (codigo, nombre, automatizado, activo, tenant_id) VALUES ('VLM', 'VLM', 1, 1, %s)",
               (tid,))
    almac = cw.lastrowid
    equipo = 'PV' + suf
    vlm.generar(cw, tid, {'equipo': equipo, 'bandejas': 2, 'compartimentos': 2, 'id_tipoubicacion': tipo_vlm,
                          'id_tipo_almacenamiento': almac})
    cw.execute("SELECT id, estante, posicion FROM ubicaciones WHERE pasillo = %s AND tenant_id = %s", (equipo, tid))
    comp = {f"{f['estante']}-{f['posicion']}": f['id'] for f in cw.fetchall()}
    for codigo, led in (('B01-C01', 11), ('B01-C02', 12), ('B02-C01', 21)):
        cw.execute("UPDATE ubicaciones SET indicador = %s WHERE id = %s", (led, comp[codigo]))
    cw.execute("INSERT INTO ubicaciones (codigo, descipcion, tipoubicacion, activo, tenant_id) VALUES ('PV-MUE', 'Muelle', %s, 1, %s)",
               (salida, tid))
    muelle = cw.lastrowid
    cw.execute("INSERT INTO transportes (codigo, razonsocial, id_muelle_salida, activo, tenant_id) "
               "VALUES ('PV-T', 'Transporte', %s, 1, %s)", (muelle, tid))
    transporte = cw.lastrowid
    cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES ('PV-C', 'Cliente', 1, %s)", (tid,))
    cliente = cw.lastrowid
    mat = {}
    for codigo, metodo in (('PV-A', 'fefo'), ('PV-B', 'libre'), ('PV-C', 'libre')):
        cw.execute("INSERT INTO materiales (codigo, nombre, metodo_picking, activo, tenant_id) VALUES (%s, %s, %s, 1, %s)",
                   (codigo, 'Material ' + codigo, metodo, tid))
        mat[codigo] = cw.lastrowid
    hoy = datetime.date.today()
    cont = {}
    for nombre, ubicacion, material, lote, venc, cantidad in (
            ('X1', 'B01-C01', 'PV-A', 'L1', hoy + datetime.timedelta(days=30), 10),
            ('X3', 'B01-C02', 'PV-B', 'UNICO', None, 20),
            ('X2', 'B02-C01', 'PV-A', 'L2', hoy + datetime.timedelta(days=10), 5)):
        cont[nombre] = nombre + suf
        cw.execute("INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal, "
                   "StockDisponible, FechaVencimiento, tenant_id) VALUES (%s, %s, %s, 'Libre Venta', %s, %s, %s, %s, %s)",
                   (comp[ubicacion], mat[material], lote, cont[nombre], cantidad, cantidad, venc, tid))
    pedidos = {}
    for nombre, lineas in (('P1', (('PV-A', 8), ('PV-B', 4))), ('P2', (('PV-B', 6),)), ('P3', (('PV-C', 1),))):
        cw.execute("INSERT INTO pedidos_cabecera (nro_pedido, id_cliente, fecha_pedido, estado, id_transporte, tenant_id) "
                   "VALUES (%s, %s, %s, 'Trabajo', %s, %s)", (f'PED-{nombre}{suf}', cliente, hoy, transporte, tid))
        pedidos[nombre] = cw.lastrowid
        for material, cantidad in lineas:
            cw.execute("INSERT INTO pedidos_detalle (id_pedido, id_material, cantidad, tipo_stock, tenant_id) "
                       "VALUES (%s, %s, %s, 'Libre Venta', %s)", (pedidos[nombre], mat[material], cantidad, tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username, 'equipo': equipo, 'comp': comp, 'muelle': muelle, 'mat': mat,
           'cont': cont, 'pedidos': pedidos, 'suf': suf, 'wms': wms}
    wms.rollback()
    cw.execute("DELETE FROM vlm_pickings WHERE tenant_id = %s", (tid,))
    cw.execute("DELETE FROM vlm_equipos WHERE tenant_id = %s", (tid,))
    for tabla in ('inventarios_cabecera', 'stock_movimientos', 'pedidos_picking', 'pedidos_detalle', 'pedidos_cabecera', 'stockcontable',
                  'clientes', 'transportes', 'materiales', 'ubicaciones', 'tipos_almacenamiento', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


@pytest.fixture
def web(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    return client


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', []) if not m.startswith('Bienvenido')]
        s['_flashes'] = []
    return mensajes


def _consulta(empresa, sql, params):
    conn = empresa['wms']
    conn.commit()
    cur = conn.cursor()
    cur.execute(sql, params)
    return cur.fetchall()


def _stock(empresa, nombre):
    filas = _consulta(empresa, "SELECT StockTotal, StockDisponible, StockSaliendo FROM stockcontable WHERE IDContenedor = %s",
                      (empresa['cont'][nombre],))
    return tuple(float(filas[0][k]) for k in ('StockTotal', 'StockDisponible', 'StockSaliendo')) if filas else None


def _crear(web, empresa, *nombres):
    r = web.post('/vlm/picking/crear', data={'equipo': empresa['equipo'],
                                             'pedidos': [empresa['pedidos'][n] for n in nombres]})
    mensajes = _flashes(web)
    filas = _consulta(empresa, "SELECT id_picking FROM vlm_pickings WHERE tenant_id = %s ORDER BY id_picking DESC LIMIT 1",
                      (empresa['tenant_id'],))
    return (filas[0]['id_picking'] if filas else None), mensajes, r


def _renglones(empresa, id_picking):
    return _consulta(empresa, """SELECT d.id, d.id_pedido, d.cajon, u.estante, u.posicion, d.id_contenedor,
                                        d.contenedor_destino, d.cantidad, d.estado
                                 FROM vlm_pickings_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                                 WHERE d.id_picking = %s ORDER BY d.id""", (id_picking,))


def _estado_pedido(empresa, nombre):
    return _consulta(empresa, "SELECT estado FROM pedidos_cabecera WHERE id_pedido = %s",
                     (empresa['pedidos'][nombre],))[0]['estado']


@requires_db
def test_multipedido_reserva_toma_a_mano_y_anula(web, empresa):
    html = web.get('/vlm/picking').get_data(as_text=True)
    assert empresa['equipo'] in html and f"PED-P1{empresa['suf']}" in html
    assert 'Picking en VLM' in web.get('/').get_data(as_text=True)                  # está en el menú

    id_picking, mensajes, _ = _crear(web, empresa, 'P2', 'P1', 'P3')
    assert mensajes[0].startswith('Picking PVL-') and 'PED-P3' in mensajes[1]       # P3 no tiene stock en el equipo
    p1, p2 = empresa['pedidos']['P1'], empresa['pedidos']['P2']
    cajones = {f['id_pedido']: f['cajon'] for f in _consulta(empresa, "SELECT id_pedido, cajon FROM vlm_pickings_pedidos "
                                                                      "WHERE id_picking = %s", (id_picking,))}
    assert cajones == {p2: 1, p1: 2}                                                # en el orden elegido
    renglones = _renglones(empresa, id_picking)
    # Orden de bandeja y compartimento; A por FEFO: primero el lote que vence antes (X2), el resto de X1
    vistos = [(f"{r['estante']}-{r['posicion']}", r['id_contenedor'][:2], r['cajon'], float(r['cantidad'])) for r in renglones]
    assert vistos == [('B01-C01', 'X1', 2, 3), ('B01-C02', 'X3', 1, 6), ('B01-C02', 'X3', 2, 4), ('B02-C01', 'X2', 2, 5)]
    # Dos lotes de A para el mismo pedido: contenedores de salida distintos
    salida_l1, salida_l2 = renglones[0]['contenedor_destino'], renglones[3]['contenedor_destino']
    assert salida_l2 == salida_l1 + 'A'
    # Reservado
    assert _stock(empresa, 'X1') == (10, 7, 3) and _stock(empresa, 'X3') == (20, 10, 10) and _stock(empresa, 'X2') == (5, 0, 5)
    # La preparación común ya no ofrece lo reservado; no se anula ni se suma a otro picking
    html = web.get(f'/pedidos/preparacion/{p1}').get_data(as_text=True)
    assert 'PV-A' in html
    web.post(f'/pedidos/eliminar/{p1}')
    assert _estado_pedido(empresa, 'P1') == 'Trabajo'
    _, mensajes, _ = _crear(web, empresa, 'P1')
    assert any('ya está en el picking' in m for m in mensajes)

    url = f'/vlm/picking/tomar/{id_picking}'
    pagina = web.get(f'/vlm/picking/ver/{id_picking}').get_data(as_text=True)
    assert 'Bandeja B01' in pagina and 'Usar el equipo' not in pagina               # equipo sin PLC: a mano
    r = web.post(url, json={'id_detalle': renglones[0]['id'], 'cantidad': ''}).get_json()
    assert r['ok'] and r['tomado'] == 3 and r['pendientes'] == 3
    assert _stock(empresa, 'X1') == (7, 7, 0)
    muelle = _consulta(empresa, "SELECT StockTotal FROM stockcontable WHERE Ubicacion = %s AND IDContenedor = %s",
                       (empresa['muelle'], salida_l1))
    assert float(muelle[0]['StockTotal']) == 3
    assert web.post(url, json={'id_detalle': renglones[1]['id'], 'cantidad': '7'}).get_json()['msg'].startswith('Se reservaron 6')
    r = web.post(url, json={'id_detalle': renglones[1]['id'], 'cantidad': '4'}).get_json()     # faltan 2
    assert r['ok'] and not r['preparado'] and _estado_pedido(empresa, 'P2') == 'Trabajo'
    assert _stock(empresa, 'X3') == (16, 12, 4)                                     # lo no tomado vuelve a disponible
    repetido = web.post(url, json={'id_detalle': renglones[1]['id']}).get_json()
    assert not repetido['ok'] and 'ya se tomó' in repetido['msg']

    # Anular libera lo que falta tomar
    web.post(f'/vlm/picking/anular/{id_picking}')
    assert 'anulado' in _flashes(web)[0]
    assert _stock(empresa, 'X3') == (16, 16, 0) and _stock(empresa, 'X2') == (5, 5, 0)
    assert [r['estado'] for r in _renglones(empresa, id_picking)] == ['Tomado', 'Tomado', 'Anulado', 'Anulado']
    prep = _consulta(empresa, "SELECT id_pedido, Cantidad_preparada FROM pedidos_detalle WHERE id_pedido IN (%s, %s) ORDER BY id_detalle",
                     (p1, p2))
    assert [float(f['Cantidad_preparada'] or 0) for f in prep] == [3, 0, 4]
    movs = _consulta(empresa, "SELECT COUNT(*) AS n FROM stock_movimientos WHERE tenant_id = %s AND accion = 'PICKING'",
                     (empresa['tenant_id'],))
    assert movs[0]['n'] == 4                                                         # salida y entrada de cada toma


@requires_db
def test_picking_con_el_plc(web, empresa):
    """El controlador trae las bandejas, enciende el compartimento (origen) y el cajón (destino) y toma con Validar."""
    simulador = SimuladorPLC({1: [1]}, duracion=0.05)
    servidor = ServidorSimulado(simulador)
    puerto = servidor.iniciar()
    controlador = None
    try:
        cur = empresa['wms'].cursor()
        cur.execute("""INSERT INTO vlm_equipos (codigo, nombre, bocas, estaciones_boca1, indicador, indicador_max, protocolo,
                                                host, puerto, unit_id, timeout_ms, intervalo_ms, activo, tenant_id)
                       VALUES (%s, 'VLM picking', 1, '1', 'led', 32, 'modbus_tcp', '127.0.0.1', %s, 1, 1000, 500, 1, %s)""",
                    (empresa['equipo'], puerto, empresa['tenant_id']))
        empresa['wms'].commit()
        cur.execute("SELECT * FROM vlm_equipos WHERE codigo = %s AND tenant_id = %s", (empresa['equipo'], empresa['tenant_id']))
        fila_equipo = cur.fetchone()
        id_picking, _, _ = _crear(web, empresa, 'P1')                              # P1 solo: cajón 1
        assert 'Usar el equipo' in web.get(f'/vlm/picking/ver/{id_picking}').get_data(as_text=True)
        assert web.post(f'/vlm/picking/equipo/{id_picking}', json={'accion': 'iniciar', 'boca': 1}).get_json()['ok']

        conn = get_db_connection()
        controlador = Controlador(fila_equipo, conn, pausa_escritura=0)

        def girar_hasta(condicion, vueltas=60):
            for _ in range(vueltas):
                controlador.ciclo()
                if condicion():
                    return True
                time.sleep(0.06)
            return False

        def leds():
            return simulador.registros[LED_ORIGEN[1]], simulador.registros[LED_DESTINO[1]]

        assert girar_hasta(lambda: leds() == (11, 1))                              # B01-C01 (A, lote L1) al cajón 1
        e = web.get(f'/vlm/picking/ver/{id_picking}/estado').get_json()
        assert e['en_curso'] and e['bandejas']['B01'] == 'En la estación 1'
        simulador.validar(1)
        assert girar_hasta(lambda: leds() == (12, 1))                              # B01-C02 (B)
        simulador.validar(1)
        assert girar_hasta(lambda: leds() == (21, 1))                              # vuelve la 1, viene la 2
        simulador.validar(1)
        assert girar_hasta(lambda: leds() == (0, 0) and not simulador.registros[13])
        assert _estado_pedido(empresa, 'P1') == 'Preparado'
        assert _consulta(empresa, "SELECT estado FROM vlm_pickings WHERE id_picking = %s", (id_picking,))[0]['estado'] == 'Terminado'
        assert _stock(empresa, 'X1') == (7, 7, 0) and _stock(empresa, 'X2') is None and _stock(empresa, 'X3') == (16, 16, 0)
        ordenes = _consulta(empresa, "SELECT tipo, valor, estado FROM vlm_comandos WHERE id_equipo = %s ORDER BY id",
                            (fila_equipo['id'],))
        assert [(o['tipo'], o['valor'], o['estado']) for o in ordenes] == [
            ('traer', 1, 'hecho'), ('guardar', None, 'hecho'), ('traer', 2, 'hecho'), ('guardar', None, 'hecho')]
        preparado = _consulta(empresa, "SELECT SUM(Cantidad_preparada) AS q FROM pedidos_detalle WHERE id_pedido = %s",
                              (empresa['pedidos']['P1'],))[0]['q']
        assert preparado == Decimal('12.0000')
    finally:
        if controlador:
            controlador.cerrar()
            controlador.conn.close()
        servidor.detener()
