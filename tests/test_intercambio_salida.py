"""Intercambio de salida: el WMS publica recepciones cerradas, eventos de pedidos y ajustes de stock.

Requisito: MySQL con las tres bases (y las migraciones de salida aplicadas). Todo lo
creado se borra al final.
"""

import datetime
import json
import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

import modules.intercambio as intercambio
from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio_salida import publicar_salida

PASSWORD = 'Test@2024!'
TABLAS_SALIDA = ('intercambio_salida_recepciones', 'intercambio_salida_pedidos', 'intercambio_salida_stock')


@pytest.fixture
def entorno():
    """Dos empresas temporales con proveedor, cliente, material y ubicación; usuario en la A."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    wms = get_db_connection()
    cw = wms.cursor()
    datos = {}
    for k in ('A', 'B'):
        codigo = f'TIS{k}{suf}'
        ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", (codigo, 'Empresa ' + codigo))
        tid = ca.lastrowid
        d = {'codigo': codigo, 'tenant_id': tid, 'username': f'tis{k.lower()}{suf.lower()}'}
        ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                   "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (d['username'], generate_password_hash(PASSWORD), tid))
        cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TIS', 'R', %s)", (tid,))
        cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) "
                   "VALUES ('TIS-UB', 'TIS', %s, 1, %s)", (cw.lastrowid, tid))
        d['id_ubicacion'] = cw.lastrowid
        cw.execute("INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES ('TIS-PROV', 'P', 1, %s)",
                   (tid,))
        d['id_proveedor'] = cw.lastrowid
        cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES ('TIS-CLI', 'C', 1, %s)",
                   (tid,))
        d['id_cliente'] = cw.lastrowid
        cw.execute("INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id) "
                   "VALUES ('TIS-MAT', 'M', 'lote', 'fifo', 1, %s)", (tid,))
        d['id_material'] = cw.lastrowid
        datos[k] = d
    admin.commit()
    wms.commit()
    yield datos
    ids = [d['tenant_id'] for d in datos.values()]
    codigos = [d['codigo'] for d in datos.values()]
    inter = get_intercambio_connection()
    ci = inter.cursor()
    for tabla in (*TABLAS_SALIDA, 'intercambio_log', 'intercambio_rutas'):
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s)", codigos)
    inter.commit()
    inter.close()
    wms.rollback()
    for tabla in ('omc', 'pedidos_detalle', 'pedidos_cabecera', 'recepciones_detalle', 'recepciones_cabecera',
                  'stock_movimientos', 'clientes', 'materiales', 'proveedores', 'ubicaciones', 'tipoubicacion', 'rutas'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN (%s, %s)", ids)
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id IN (%s, %s)", ids)
    ca.execute("DELETE FROM tenants WHERE id IN (%s, %s)", ids)
    admin.commit()
    admin.close()


def _wms(sql, params=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(sql, params)
    nuevo = cur.lastrowid
    filas = cur.fetchall() if cur.description else None
    conn.commit()
    conn.close()
    return filas if filas is not None else nuevo


def _salida(tabla, d):
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute(f"SELECT * FROM {tabla} WHERE tenant_codigo = %s ORDER BY id", (d['codigo'],))
    filas = cur.fetchall()
    conn.close()
    return filas


def _recepcion(d, numero, estado):
    id_rec = _wms("""INSERT INTO recepciones_cabecera (numero, id_proveedor, referencia_externa, estado, id_contenedor,
                     id_ubicacion_recep, usuario_creacion, fecha_cierre, usuario_cierre, tenant_id)
                     VALUES (%s, %s, 'REM-1', %s, 'RC00001', %s, 'test', %s, 'cerrador', %s)""",
                  (numero, d['id_proveedor'], estado, d['id_ubicacion'], datetime.datetime(2026, 12, 18, 10, 0),
                   d['tenant_id']))
    for contenedor, lote, esperada, recibida in (('', 'L-1', 10, 9), ('RC00002', 'UNICO', 5, 5)):
        _wms("""INSERT INTO recepciones_detalle (id_recepcion, id_material, id_contenedor, lote, cantidad_esperada,
                cantidad_recibida, tipo_stock, tenant_id) VALUES (%s, %s, %s, %s, %s, %s, 'Libre Venta', %s)""",
             (id_rec, d['id_material'], contenedor, lote, esperada, recibida, d['tenant_id']))
    return id_rec


def _pedido(d, nro, estado):
    id_ped = _wms("""INSERT INTO pedidos_cabecera (nro_pedido, id_cliente, fecha_pedido, estado, fecha_despacho,
                     usuario_despacho, tenant_id) VALUES (%s, %s, '2026-12-18', %s, %s, %s, %s)""",
                  (nro, d['id_cliente'], estado,
                   datetime.datetime(2026, 12, 18, 18, 0) if estado == 'Despachado' else None,
                   'despachante' if estado == 'Despachado' else None, d['tenant_id']))
    _wms("""INSERT INTO pedidos_detalle (id_pedido, id_material, cantidad, Cantidad_preparada, tipo_stock, tenant_id)
            VALUES (%s, %s, 8, 8, 'Libre Venta', %s)""", (id_ped, d['id_material'], d['tenant_id']))
    _wms("""INSERT INTO omc (numero, id_ubicacion_destino, id_pedido, estado, fecha_confirmacion, usuario_confirmacion,
            usuario_creacion, tenant_id) VALUES (%s, %s, %s, 'Confirmada', %s, 'preparador', 'test', %s)""",
         ('OMC-' + nro, d['id_ubicacion'], id_ped, datetime.datetime(2026, 12, 18, 15, 0), d['tenant_id']))
    return id_ped


def _movimiento(d, accion, cantidad):
    return _wms("""INSERT INTO stock_movimientos (tenant_id, fecha, usuario, accion, modulo, id_ubicacion, id_material,
                   id_contenedor, lote, tipo_stock, cantidad, detalle)
                   VALUES (%s, %s, 'ajustador', %s, 'test', %s, %s, 'RC00009', 'L-9', 'Libre Venta', %s, 'detalle')""",
                (d['tenant_id'], datetime.datetime(2026, 12, 18, 12, 0), accion, d['id_ubicacion'], d['id_material'],
                 cantidad))


@requires_db
def test_recepcion_cerrada_sale_una_vez_con_sus_items(entorno):
    a = entorno['A']
    id_rec = _recepcion(a, 'TIS-REC-1', 'Confirmada')
    _recepcion(a, 'TIS-REC-ABIERTA', 'Abierta')
    publicar_salida(tenant_id=a['tenant_id'])
    publicar_salida(tenant_id=a['tenant_id'])  # la segunda corrida no repite

    filas = _salida('intercambio_salida_recepciones', a)
    assert [f['numero_recepcion'] for f in filas] == ['TIS-REC-1']
    fila = filas[0]
    assert (fila['id_recepcion_wms'], fila['proveedor_codigo'], fila['referencia_externa'], fila['usuario_cierre'],
            fila['estado']) == (id_rec, 'TIS-PROV', 'REM-1', 'cerrador', 'pendiente')
    items = json.loads(fila['items_json'])
    assert items == [
        {'material_codigo': 'TIS-MAT', 'contenedor': 'RC00001', 'lote': 'L-1', 'fecha_vencimiento': None,
         'tipo_stock': 'Libre Venta', 'cantidad_esperada': 10.0, 'cantidad_recibida': 9.0},
        {'material_codigo': 'TIS-MAT', 'contenedor': 'RC00002', 'lote': None, 'fecha_vencimiento': None,
         'tipo_stock': 'Libre Venta', 'cantidad_esperada': 5.0, 'cantidad_recibida': 5.0},
    ]
    assert _wms("SELECT salida_publicada FROM recepciones_cabecera WHERE id_recepcion = %s",
                (id_rec,))[0]['salida_publicada'] == 1


@requires_db
def test_eventos_del_pedido(entorno):
    a = entorno['A']
    id_prep = _pedido(a, 'TIS-P-1', 'Preparado')
    id_desp = _pedido(a, 'TIS-P-2', 'Despachado')   # despachado sin haberse publicado antes: sale preparado y despachado
    id_anul = _pedido(a, 'TIS-P-3', 'Anulado')
    _pedido(a, 'TIS-P-4', 'Trabajo')                # en curso: no sale nada
    publicar_salida(tenant_id=a['tenant_id'])

    eventos = {(f['nro_pedido'], f['evento']): f for f in _salida('intercambio_salida_pedidos', a)}
    assert set(eventos) == {('TIS-P-1', 'preparado'), ('TIS-P-2', 'preparado'), ('TIS-P-2', 'despachado'),
                            ('TIS-P-3', 'anulado')}
    preparado = eventos[('TIS-P-1', 'preparado')]
    assert (preparado['usuario'], preparado['fecha_evento'], preparado['cliente_codigo']) == \
        ('preparador', datetime.datetime(2026, 12, 18, 15, 0), 'TIS-CLI')
    assert json.loads(preparado['items_json']) == [
        {'material_codigo': 'TIS-MAT', 'tipo_stock': 'Libre Venta', 'cantidad_pedida': 8.0, 'cantidad_preparada': 8.0}]
    despachado = eventos[('TIS-P-2', 'despachado')]
    assert (despachado['usuario'], despachado['fecha_evento']) == ('despachante', datetime.datetime(2026, 12, 18, 18, 0))

    # El preparado ya publicado se despacha: sale solo el despacho
    _wms("UPDATE pedidos_cabecera SET estado = 'Despachado', fecha_despacho = NOW() WHERE id_pedido = %s", (id_prep,))
    publicar_salida(tenant_id=a['tenant_id'])
    nuevos = [(f['nro_pedido'], f['evento']) for f in _salida('intercambio_salida_pedidos', a)]
    assert nuevos.count(('TIS-P-1', 'preparado')) == 1 and ('TIS-P-1', 'despachado') in nuevos
    estados = {f['id_pedido']: f['salida_estado'] for f in _wms(
        "SELECT id_pedido, salida_estado FROM pedidos_cabecera WHERE id_pedido IN (%s, %s, %s)",
        (id_prep, id_desp, id_anul))}
    assert estados == {id_prep: 'Despachado', id_desp: 'Despachado', id_anul: 'Anulado'}


@requires_db
def test_despachado_informa_lotes_y_contenedores(entorno):
    a = entorno['A']
    id_ped = _pedido(a, 'TIS-P-9', 'Despachado')
    for contenedor, lote, cantidad in (('RC00011', 'L-A', 5), ('RC00012', 'UNICO', 3)):
        _wms("""INSERT INTO stock_movimientos (tenant_id, fecha, usuario, accion, modulo, id_ubicacion, id_material,
                id_contenedor, lote, tipo_stock, cantidad, detalle, documento)
                VALUES (%s, NOW(), 'despachante', 'DESPACHO', 'despacho', %s, %s, %s, %s, 'Libre Venta', %s,
                        'Salida por despacho del pedido TIS-P-9', 'TIS-P-9')""",
             (a['tenant_id'], a['id_ubicacion'], a['id_material'], contenedor, lote, -cantidad))
    publicar_salida(tenant_id=a['tenant_id'])
    eventos = {f['evento']: json.loads(f['items_json']) for f in _salida('intercambio_salida_pedidos', a)
               if f['id_pedido_wms'] == id_ped}
    assert 'partidas' not in eventos['preparado'][0]
    assert eventos['despachado'] == [{
        'material_codigo': 'TIS-MAT', 'tipo_stock': 'Libre Venta', 'cantidad_pedida': 8.0, 'cantidad_preparada': 8.0,
        'partidas': [
            {'contenedor': 'RC00011', 'lote': 'L-A', 'ubicacion_codigo': 'TIS-UB', 'cantidad': 5.0},
            {'contenedor': 'RC00012', 'lote': None, 'ubicacion_codigo': 'TIS-UB', 'cantidad': 3.0},
        ]}]


@requires_db
def test_ajustes_de_stock(entorno):
    a = entorno['A']
    ajuste = _movimiento(a, 'AJUSTE', -3)
    inventario = _movimiento(a, 'AJUSTE_INVENTARIO', 2)
    recepcion = _movimiento(a, 'RECEPCION', 50)      # no es un ajuste: no sale
    cero = _movimiento(a, 'AJUSTE', None)            # ajuste de 0: se marca y no sale
    publicar_salida(tenant_id=a['tenant_id'])

    filas = _salida('intercambio_salida_stock', a)
    assert [(f['id_movimiento_wms'], f['tipo'], float(f['cantidad'])) for f in filas] == \
        [(ajuste, 'AJUSTE', -3.0), (inventario, 'AJUSTE_INVENTARIO', 2.0)]
    assert (filas[0]['material_codigo'], filas[0]['ubicacion_codigo'], filas[0]['contenedor'], filas[0]['lote'],
            filas[0]['usuario']) == ('TIS-MAT', 'TIS-UB', 'RC00009', 'L-9', 'ajustador')
    marcas = {f['id']: f['salida_publicada'] for f in _wms(
        "SELECT id, salida_publicada FROM stock_movimientos WHERE id IN (%s, %s, %s, %s)",
        (ajuste, inventario, recepcion, cero))}
    assert marcas == {ajuste: 1, inventario: 1, recepcion: 0, cero: 1}


@requires_db
def test_corrida_cortada_no_duplica(entorno):
    """Si se publicó en intercambio pero no llegó a marcarse en el WMS, la próxima corrida no lo repite."""
    a = entorno['A']
    id_rec = _recepcion(a, 'TIS-REC-2', 'Cerrada')
    ajuste = _movimiento(a, 'AJUSTE', 4)
    publicar_salida(tenant_id=a['tenant_id'])
    _wms("UPDATE recepciones_cabecera SET salida_publicada = FALSE WHERE id_recepcion = %s", (id_rec,))
    _wms("UPDATE stock_movimientos SET salida_publicada = FALSE WHERE id = %s", (ajuste,))
    res = publicar_salida(tenant_id=a['tenant_id'])
    assert res.errores == 0
    assert len(_salida('intercambio_salida_recepciones', a)) == 1
    assert len(_salida('intercambio_salida_stock', a)) == 1
    assert _wms("SELECT salida_publicada FROM recepciones_cabecera WHERE id_recepcion = %s",
                (id_rec,))[0]['salida_publicada'] == 1


@requires_db
def test_cada_empresa_publica_lo_suyo(client, entorno):
    a, b = entorno['A'], entorno['B']
    _recepcion(a, 'TIS-REC-A', 'Confirmada')
    _recepcion(b, 'TIS-REC-B', 'Confirmada')
    publicar_salida(tenant_id=a['tenant_id'])
    assert [f['numero_recepcion'] for f in _salida('intercambio_salida_recepciones', a)] == ['TIS-REC-A']
    assert not _salida('intercambio_salida_recepciones', b)

    publicar_salida()  # proceso general: todas las empresas
    assert [f['numero_recepcion'] for f in _salida('intercambio_salida_recepciones', b)] == ['TIS-REC-B']

    client.post('/login', data={'username': a['username'], 'password': PASSWORD})
    html = client.get('/intercambio').get_data(as_text=True)
    assert 'Salida hacia el sistema de gestión' in html
    assert 'TIS-REC-A' in html and 'TIS-REC-B' not in html


@requires_db
def test_procesar_intercambio_publica_y_registra_historial(entorno):
    a = entorno['A']
    _recepcion(a, 'TIS-REC-3', 'Confirmada')
    total = intercambio.procesar_intercambio(tenant_id=a['tenant_id'], usuario='test')
    assert total['salida_publicados'] == 1 and total['salida_errores'] == 0
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute("SELECT registros_procesados FROM intercambio_log WHERE tenant_codigo = %s "
                "AND modulo = 'salida_recepciones'", (a['codigo'],))
    assert [f['registros_procesados'] for f in cur.fetchall()] == [1]
    conn.close()


@requires_db
def test_si_la_salida_falla_lo_recibido_se_aplica_igual(entorno, monkeypatch):
    a = entorno['A']
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO intercambio_rutas (tenant_codigo, nombre_ruta, accion) VALUES (%s, 'TIS-RUTA', 'alta')",
                (a['codigo'],))
    conn.commit()
    conn.close()

    def falla(*args, **kwargs):
        raise RuntimeError("Table 'intercambio_salida_recepciones' doesn't exist")

    monkeypatch.setattr(intercambio, 'publicar_salida', falla)
    total = intercambio.procesar_intercambio(tenant_id=a['tenant_id'], usuario='test')
    assert total['procesados'] == 1
    assert 'No se pudo publicar la salida' in total['aviso_salida']
    assert intercambio.mensajes_salida(total)[0][0] == 'danger'
