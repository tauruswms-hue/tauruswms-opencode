"""Preparación de un pedido en Trabajo: registrar el picking hecho con el documento de picking (G2).

Crea una empresa propia (ubicaciones de picking, un muelle, un transporte, un material FEFO con
tres lotes, uno vencido) y la borra al final. Requisito: MySQL.
"""

import datetime
import uuid
from decimal import Decimal

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection

PASSWORD = 'Test@2024!'


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:5].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa preparación', 1)", ('TPR' + suf,))
    tid = ca.lastrowid
    username = 'tpr' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Preparador', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, soporte_picking, tenant_id) VALUES ('Picking', '', 1, %s)", (tid,))
    picking = cw.lastrowid
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, soporte_picking, tenant_id) VALUES ('Muelle', 'S', 0, %s)", (tid,))
    salida = cw.lastrowid
    ubic = {}
    for codigo, tipo, orden in (('PR-R1', picking, 1), ('PR-R2', picking, 2), ('PR-MUE', salida, 0)):
        cw.execute("INSERT INTO ubicaciones (codigo, descipcion, tipoubicacion, orden_picking, activo, tenant_id) "
                   "VALUES (%s, 'U', %s, %s, 1, %s)", (codigo, tipo, orden, tid))
        ubic[codigo] = cw.lastrowid
    cw.execute("INSERT INTO transportes (codigo, razonsocial, id_muelle_salida, activo, tenant_id) "
               "VALUES ('PR-T', 'Transporte', %s, 1, %s)", (ubic['PR-MUE'], tid))
    transporte = cw.lastrowid
    cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES ('PR-C', 'Cliente', 1, %s)", (tid,))
    cliente = cw.lastrowid
    cw.execute("INSERT INTO materiales (codigo, nombre, metodo_picking, activo, tenant_id) "
               "VALUES ('PR-M', 'Yerba', 'fefo', 1, %s)", (tid,))
    mat = cw.lastrowid
    hoy = datetime.date.today()
    cont = {}
    for nombre, ubicacion, lote, venc, cantidad in (('C1', 'PR-R1', 'L1', hoy + datetime.timedelta(days=30), 10),
                                                    ('C2', 'PR-R2', 'L2', hoy + datetime.timedelta(days=10), 10),
                                                    ('C3', 'PR-R1', 'L3', hoy - datetime.timedelta(days=1), 5)):
        cont[nombre] = nombre + suf
        cw.execute("INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal, "
                   "StockDisponible, FechaVencimiento, tenant_id) VALUES (%s, %s, %s, 'Libre Venta', %s, %s, %s, %s, %s)",
                   (ubic[ubicacion], mat, lote, cont[nombre], cantidad, cantidad, venc, tid))
    cw.execute("INSERT INTO pedidos_cabecera (nro_pedido, id_cliente, fecha_pedido, estado, id_transporte, tenant_id) "
               "VALUES (%s, %s, %s, 'Trabajo', %s, %s)", ('PED-PR' + suf, cliente, hoy, transporte, tid))
    pedido = cw.lastrowid
    cw.execute("INSERT INTO pedidos_detalle (id_pedido, id_material, cantidad, tipo_stock, tenant_id) "
               "VALUES (%s, %s, 12, 'Libre Venta', %s)", (pedido, mat, tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username, 'ubic': ubic, 'mat': mat, 'cont': cont, 'pedido': pedido,
           'suf': suf, 'wms': wms}
    for tabla in ('stock_movimientos', 'pedidos_picking', 'pedidos_detalle', 'pedidos_cabecera', 'stockcontable',
                  'clientes', 'transportes', 'materiales', 'ubicaciones', 'tipoubicacion'):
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


def _id_stock(empresa, contenedor):
    conn = empresa['wms']
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT ID FROM stockcontable WHERE IDContenedor = %s", (empresa['cont'][contenedor],))
    return cur.fetchone()['ID']


def _registrar(web, empresa, tomas, salida, terminar=False):
    web.post(f"/pedidos/preparacion/{empresa['pedido']}/registrar", data={
        'contenedor_salida': salida,
        'stock_id[]': [_id_stock(empresa, c) for c, _q, _d in tomas],
        'cantidad[]': [q for _c, q, _d in tomas],
        'destino[]': [d for _c, _q, d in tomas],
        'terminar': '1' if terminar else '0'})
    return _flashes(web)


def _consulta(empresa, sql, params):
    conn = empresa['wms']
    conn.commit()
    cur = conn.cursor()
    cur.execute(sql, params)
    return cur.fetchall()


def _estado(empresa):
    return _consulta(empresa, "SELECT estado FROM pedidos_cabecera WHERE id_pedido = %s", (empresa['pedido'],))[0]['estado']


@requires_db
def test_la_pantalla_sugiere_fefo_y_deja_afuera_lo_vencido(web, empresa):
    html = web.get(f"/pedidos/preparacion/{empresa['pedido']}").get_data(as_text=True)
    c1, c2 = empresa['cont']['C1'], empresa['cont']['C2']
    assert c2 in html and c1 in html and empresa['cont']['C3'] not in html
    # sugerido: 10 del lote que vence antes (C2) y 2 del otro
    fila_c2 = html[html.index(f'<code>{c2}</code>'):][:900]
    fila_c1 = html[html.index(f'<code>{c1}</code>'):][:900]
    assert 'value="10"' in fila_c2 and 'value="2"' in fila_c1
    assert '1 posición(es) con stock vencido' in html
    assert f"P{empresa['pedido']:07d}" in html                          # contenedor de salida propuesto
    # el detalle del pedido ofrece el botón
    assert 'Registrar picking' in web.get(f"/pedidos/ver/{empresa['pedido']}").get_data(as_text=True)


@requires_db
def test_picking_en_dos_veces_hasta_preparado_y_despacho(web, empresa):
    ubic, salida = empresa['ubic'], 'S1' + empresa['suf']
    mensajes = _registrar(web, empresa, [('C2', '10', '')], salida)
    assert 'sigue en Trabajo' in mensajes[0] and _estado(empresa) == 'Trabajo'
    # salió de C2 (la fila quedó en cero y se borró) y está en el muelle con su lote
    assert not _consulta(empresa, "SELECT 1 FROM stockcontable WHERE IDContenedor = %s", (empresa['cont']['C2'],))
    muelle = _consulta(empresa, "SELECT Lote, StockTotal, StockDisponible, Ubicacion FROM stockcontable WHERE IDContenedor = %s",
                       (salida,))
    assert [(m['Lote'], m['StockTotal'], m['Ubicacion']) for m in muelle] == [('L2', Decimal('10.0000'), ubic['PR-MUE'])]
    movs = _consulta(empresa, "SELECT cantidad, documento FROM stock_movimientos WHERE tenant_id = %s AND accion = 'PICKING' "
                     "ORDER BY id", (empresa['tenant_id'],))
    assert [float(m['cantidad']) for m in movs] == [-10, 10] and movs[0]['documento'].startswith('PED-PR')

    # Otro lote del mismo material no entra en el mismo contenedor: no se toca nada
    mensajes = _registrar(web, empresa, [('C1', '2', '')], salida)
    assert 'va en otro contenedor de salida' in mensajes[0]
    assert _consulta(empresa, "SELECT StockDisponible FROM stockcontable WHERE IDContenedor = %s",
                     (empresa['cont']['C1'],))[0]['StockDisponible'] == 10

    # la pantalla ya propone otro contenedor de salida para el otro lote
    html = web.get(f"/pedidos/preparacion/{empresa['pedido']}").get_data(as_text=True)
    assert f'value="{salida}A"' in html

    salida2 = 'S2' + empresa['suf']
    mensajes = _registrar(web, empresa, [('C1', '2', salida2)], salida)
    assert 'Preparado' in mensajes[0] and _estado(empresa) == 'Preparado'
    assert _consulta(empresa, "SELECT Cantidad_preparada FROM pedidos_detalle WHERE id_pedido = %s",
                     (empresa['pedido'],))[0]['Cantidad_preparada'] == 12
    html = web.get(f"/pedidos/preparacion/{empresa['pedido']}").get_data(as_text=True)
    assert 'Picking registrado' in html and 'está Preparado' in html

    # El despacho saca del muelle los dos contenedores de salida
    web.post(f"/despacho/despachar/{empresa['pedido']}")
    assert _estado(empresa) == 'Despachado'
    assert not _consulta(empresa, "SELECT 1 FROM stockcontable WHERE IDContenedor IN (%s, %s)", (salida, salida2))
    despachado = _consulta(empresa, "SELECT SUM(cantidad) AS q FROM stock_movimientos WHERE tenant_id = %s AND accion = 'DESPACHO'",
                           (empresa['tenant_id'],))[0]['q']
    assert float(despachado) == -12


@requires_db
def test_validaciones(web, empresa):
    salida = 'S1' + empresa['suf']
    assert 'más PR-M' in _registrar(web, empresa, [('C1', '13', '')], salida)[0]          # más de lo que falta
    assert 'hay 10 disponible' in _registrar(web, empresa, [('C2', '11', '')], salida)[0]   # más de lo que hay
    assert 'Falta el contenedor' in _registrar(web, empresa, [('C1', '1', '')], '')[0]
    # un contenedor que ya tiene stock en otra ubicación no sirve de salida
    assert 'ya tiene stock en otra ubicación' in _registrar(web, empresa, [('C1', '1', empresa['cont']['C2'])], salida)[0]
    # lo vencido no se puede tomar aunque se fuerce el id
    assert 'está vencido' in _registrar(web, empresa, [('C3', '1', '')], salida)[0]
    assert 'ninguna cantidad' in _registrar(web, empresa, [('C1', '', '')], salida)[0]
    # terminar sin nada preparado: hay que anularlo
    assert 'No hay nada preparado' in _registrar(web, empresa, [], salida, terminar=True)[0]
    assert _estado(empresa) == 'Trabajo'
    assert not _consulta(empresa, "SELECT 1 FROM pedidos_picking WHERE id_pedido = %s", (empresa['pedido'],))


@requires_db
def test_terminar_con_faltantes_y_no_se_anula_con_mercaderia_en_el_muelle(web, empresa):
    salida = 'S1' + empresa['suf']
    _registrar(web, empresa, [('C2', '4', '')], salida)
    web.post(f"/pedidos/eliminar/{empresa['pedido']}")
    assert 'mercadería ya preparada en el muelle' in _flashes(web)[0] and _estado(empresa) == 'Trabajo'
    mensajes = _registrar(web, empresa, [], salida, terminar=True)
    assert 'Preparado con faltantes' in mensajes[0] and _estado(empresa) == 'Preparado'
    # ya no se registra más picking
    assert 'solo se registra el picking' in _registrar(web, empresa, [('C1', '1', '')], salida)[0]
