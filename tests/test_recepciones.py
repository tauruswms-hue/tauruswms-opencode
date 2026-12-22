"""Recepciones: cabecera, renglones, cierre, confirmación por OMC, numeración por empresa e importación."""

import io
import json
import re
import uuid
from pathlib import Path

import pytest

from modules.vlm_simulador import ServidorSimulado, SimuladorPLC
from tests.conftest import requires_db

PREFIJO = 'ZZQ'   # los códigos de prueba empiezan así, para poder limpiarlos


def _codigo():
    return PREFIJO + uuid.uuid4().hex[:8].upper()


@pytest.fixture
def wms(usuario_wms):
    """Conexión al WMS; al terminar borra lo que los tests hayan creado."""
    from modules.db_config import get_db_connection
    conn = get_db_connection()
    yield conn
    conn.commit()
    cur = conn.cursor()
    patron = PREFIJO + '%'
    cur.execute("SELECT id FROM materiales WHERE codigo LIKE %s", (patron,))
    for m in cur.fetchall():
        cur.execute("DELETE FROM stock_movimientos WHERE id_material = %s", (m['id'],))
        cur.execute("DELETE FROM stockcontable WHERE Material = %s", (m['id'],))
    cur.execute("""SELECT id_recepcion FROM recepciones_cabecera
                   WHERE id_proveedor IN (SELECT id FROM proveedores WHERE codigo LIKE %s)""", (patron,))
    for r in cur.fetchall():
        cur.execute("DELETE FROM omc_contenedores WHERE id_omc IN (SELECT id_omc FROM omc WHERE id_recepcion = %s)", (r['id_recepcion'],))
        cur.execute("DELETE FROM omc WHERE id_recepcion = %s", (r['id_recepcion'],))
        cur.execute("DELETE FROM vlm_guardados WHERE id_recepcion = %s", (r['id_recepcion'],))         # arrastra el detalle
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (r['id_recepcion'],))   # arrastra el detalle
    cur.execute("DELETE FROM materiales WHERE codigo LIKE %s", (patron,))                               # arrastra material_proveedor
    cur.execute("DELETE FROM proveedores WHERE codigo LIKE %s", (patron,))
    cur.execute("DELETE FROM ubicaciones WHERE codigo LIKE %s", (patron,))
    cur.execute("DELETE FROM vlm_equipos WHERE codigo LIKE %s", (patron,))
    cur.execute("DELETE FROM tipoubicacion WHERE descripcion LIKE %s", (patron,))
    conn.commit()
    conn.close()


def _flashes(client):
    with client.session_transaction() as s:
        # sin el saludo que deja el login
        mensajes = [m for _, m in s.get('_flashes', []) if not m.startswith('Bienvenido')]
        s['_flashes'] = []
    return mensajes


def _insertar(conn, sql, parametros, tabla, columna_id, codigo_col, codigo):
    cur = conn.cursor()
    cur.execute(sql, parametros)
    conn.commit()
    cur.execute(f"SELECT {columna_id} AS id FROM {tabla} WHERE {codigo_col} = %s ORDER BY {columna_id} DESC", (codigo,))
    return cur.fetchone()['id']


@pytest.fixture
def datos(wms, usuario_wms):
    """Proveedor, ubicaciones (recepción, destino y otras) y materiales del tenant de prueba."""
    tenant = usuario_wms['tenant_id']
    d = {'tenant': tenant}

    def tipo(operacion):
        nombre = _codigo()
        return _insertar(wms, "INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, %s, %s)",
                         (nombre, operacion, tenant), 'tipoubicacion', 'id', 'descripcion', nombre)

    def ubicacion(id_tipo, activo=1, de=None):
        codigo = _codigo()
        d.setdefault('codigos', {})
        id_ubi = _insertar(wms, """INSERT INTO ubicaciones (codigo, descipcion, tipoubicacion, capacidad_maxima, ocupado,
                                                            orden_picking, activo, tenant_id)
                                   VALUES (%s, 'Ubicación de prueba', %s, 0, 0, 0, %s, %s)""",
                           (codigo, id_tipo, activo, de or tenant), 'ubicaciones', 'id', 'codigo', codigo)
        d['codigos'][id_ubi] = codigo
        return id_ubi

    def proveedor(activo=1):
        codigo = _codigo()
        d.setdefault('prov_codigos', {})
        id_prov = _insertar(wms, "INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES (%s, 'Proveedor de prueba', %s, %s)",
                            (codigo, activo, tenant), 'proveedores', 'id', 'codigo', codigo)
        d['prov_codigos'][id_prov] = codigo
        return id_prov

    def material(trazabilidad='ninguna', activo=1, del_proveedor=True, nombre='Material de prueba'):
        codigo = _codigo()
        d.setdefault('mat_codigos', {})
        id_mat = _insertar(wms, """INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id)
                                   VALUES (%s, %s, %s, 'libre', %s, %s)""",
                           (codigo, nombre, trazabilidad, activo, tenant), 'materiales', 'id', 'codigo', codigo)
        if del_proveedor:
            cur = wms.cursor()
            cur.execute("INSERT INTO material_proveedor (id_material, id_proveedor, es_habitual, tenant_id) VALUES (%s, %s, 1, %s)",
                        (id_mat, d['proveedor'], tenant))
            wms.commit()
        d['mat_codigos'][id_mat] = codigo
        return id_mat

    tipo_r, tipo_a = tipo('R'), tipo(None)
    d['recep'], d['destino'] = ubicacion(tipo_r), ubicacion(tipo_a)
    d['destino2'] = ubicacion(tipo_a)            # segundo destino de almacenamiento (un contenedor a cada uno)
    d['otra_recep'] = ubicacion(tipo_r)          # activa y del tenant, pero de recepción: no sirve de destino
    d['recep_inactiva'], d['recep_ajena'] = ubicacion(tipo_r, activo=0), ubicacion(tipo_r, de=tenant + 100000)
    d['proveedor'], d['proveedor_inactivo'] = proveedor(), proveedor(activo=0)
    d['material'], d['material_lote'] = material(), material('lote')
    d['material_serie'] = material('serie')
    d['material_comillas'] = material('lote', nombre='Tornillo 1/4" x 2"')
    d['material_ajeno_al_proveedor'], d['material_inactivo'] = material(del_proveedor=False), material(activo=0)
    return d


def _nueva(client, datos, **cambios):
    """Crea una recepción; devuelve (id o None, mensajes)."""
    form = {'id_proveedor': datos['proveedor'], 'id_ubicacion_recep': datos['recep'], **cambios}
    r = client.post('/recepciones/guardar', data=form)
    m = re.search(r'/recepciones/ver/(\d+)', r.headers.get('Location', ''))
    return (int(m.group(1)) if m else None), _flashes(client)


def _item(client, id_recepcion, id_material, **cambios):
    # Un lote lleva su vencimiento (obligatorio para los materiales por lote)
    if str(cambios.get('lote') or '').strip() and 'fecha_vencimiento' not in cambios:
        cambios['fecha_vencimiento'] = '2030-12-31'
    r = client.post('/recepciones/guardar_item', json={
        'id_recepcion': id_recepcion, 'id_material': id_material, 'cantidad_esperada': 10, 'cantidad_recibida': 10,
        'tipo_stock': 'Libre Venta', **cambios})
    assert r.status_code == 200, r.get_data(as_text=True)[:200]
    return r.get_json()


def _stock(conn, datos, id_material):
    """Stock del material: {RECEP|DEST: (lote, total, disponible, entrando, saliendo)}."""
    conn.commit()
    cur = conn.cursor()
    cur.execute("""SELECT Ubicacion, Lote, StockTotal, StockDisponible, StockEntrando, StockSaliendo
                   FROM stockcontable WHERE Material = %s""", (id_material,))
    nombres = {datos['recep']: 'RECEP', datos['destino']: 'DEST'}
    return {nombres.get(r['Ubicacion'], r['Ubicacion']): (r['Lote'], float(r['StockTotal']), float(r['StockDisponible']),
                                                         float(r['StockEntrando']), float(r['StockSaliendo']))
            for r in cur.fetchall()}


def _recepcion(conn, id_recepcion):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT * FROM recepciones_cabecera WHERE id_recepcion = %s", (id_recepcion,))
    return cur.fetchone()


def _omc(conn, id_recepcion):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT id_omc, numero, estado FROM omc WHERE id_recepcion = %s ORDER BY id_omc DESC", (id_recepcion,))
    return cur.fetchone()


def _cerrar(client, id_recepcion, id_destino, modo='almacenamiento'):
    client.post(f'/recepciones/cerrar/{id_recepcion}',
                data={'modo': modo, 'id_ubicacion_destino': id_destino})
    return _flashes(client)


# --- Cabecera ---

@requires_db
def test_alta(logged_client, wms, datos):
    id_recepcion, mensajes = _nueva(logged_client, datos, id_ubicacion_destino=datos['destino'], observaciones='  Remito 123  ')
    assert id_recepcion and 'creada' in mensajes[0]
    r = _recepcion(wms, id_recepcion)
    assert re.fullmatch(r'REC-\d{4}-\d{5}', r['numero']) and r['id_contenedor'] == f'RC{id_recepcion:05d}'
    assert (r['id_proveedor'], r['id_ubicacion_recep'], r['id_ubicacion_destino'], r['observaciones']) == (
        datos['proveedor'], datos['recep'], datos['destino'], 'Remito 123')
    assert r['estado'].capitalize() == 'Abierta' and r['tenant_id'] == datos['tenant']


@requires_db
@pytest.mark.parametrize('cambio, mensaje', [
    ({'id_proveedor': ''}, 'Debe seleccionar un proveedor.'),
    ({'id_proveedor': '999999999'}, 'El proveedor elegido no existe.'),
    ({'id_proveedor': 'proveedor_inactivo'}, 'El proveedor "Proveedor de prueba" está inactivo.'),
    ({'id_ubicacion_recep': ''}, 'Debe seleccionar la ubicación de recepción.'),
    ({'id_ubicacion_recep': '999999999'}, 'La ubicación de recepción elegida no existe.'),
    ({'id_ubicacion_recep': 'recep_ajena'}, 'La ubicación de recepción elegida no existe.'),
    ({'id_ubicacion_recep': 'recep_inactiva'}, 'está inactiva.'),
    ({'id_ubicacion_recep': 'destino'}, 'no es de recepción: su tipo tiene que tener esa operación.'),
    ({'id_ubicacion_destino': 'recep'}, 'La ubicación destino tiene que ser distinta de la ubicación de recepción.'),
    ({'id_ubicacion_destino': '999999999'}, 'La ubicación destino elegida no existe.'),
])
def test_cabecera_invalida_no_se_crea(logged_client, wms, datos, cambio, mensaje):
    """Antes salía el error de la base (foreign key constraint fails) o se aceptaba una ubicación cualquiera."""
    cambio = {k: datos.get(v, v) for k, v in cambio.items()}
    id_recepcion, mensajes = _nueva(logged_client, datos, **cambio)
    assert id_recepcion is None and len(mensajes) == 1 and mensaje in mensajes[0]


@requires_db
def test_el_numero_es_por_empresa(logged_client, wms, datos):
    """El número se arma por empresa pero era único entre todas: si otra ya lo tenía, no se podía crear."""
    primera, _ = _nueva(logged_client, datos)
    numero = _recepcion(wms, primera)['numero']
    prefijo, seq = numero.rsplit('-', 1)
    proximo = f'{prefijo}-{int(seq) + 1:05d}'
    cur = wms.cursor()
    cur.execute("""INSERT INTO recepciones_cabecera (numero, id_proveedor, id_ubicacion_recep, id_contenedor, usuario_creacion, tenant_id)
                   VALUES (%s, %s, %s, '', 'test', %s)""", (proximo, datos['proveedor'], datos['recep'], datos['tenant'] + 100000))
    wms.commit()
    segunda, mensajes = _nueva(logged_client, datos)
    assert segunda and _recepcion(wms, segunda)['numero'] == proximo, mensajes


@requires_db
def test_la_referencia_externa_no_se_repite_para_el_proveedor(logged_client, wms, datos):
    primera, _ = _nueva(logged_client, datos, referencia_externa='  R-0001-00012345 ')
    assert _recepcion(wms, primera)['referencia_externa'] == 'R-0001-00012345'
    numero = _recepcion(wms, primera)['numero']

    segunda, mensajes = _nueva(logged_client, datos, referencia_externa='R-0001-00012345')
    assert segunda is None and f'ya está en la recepción {numero}' in mensajes[0]
    _, mensajes = _nueva(logged_client, datos, referencia_externa='X' * 51)
    assert 'admite hasta 50 caracteres' in mensajes[0]

    # Se ve en la ficha y en el listado
    assert 'R-0001-00012345' in logged_client.get(f'/recepciones/ver/{primera}').get_data(as_text=True)
    assert 'R-0001-00012345' in logged_client.get('/recepciones').get_data(as_text=True)

    # Anulada la primera, la referencia vuelve a estar libre
    cur = wms.cursor()
    cur.execute("UPDATE recepciones_cabecera SET estado = 'Anulada' WHERE id_recepcion = %s", (primera,))
    wms.commit()
    tercera, mensajes = _nueva(logged_client, datos, referencia_externa='R-0001-00012345')
    assert tercera, mensajes


@requires_db
def test_importar_con_referencia_externa(logged_client, wms, datos):
    prov, recep = datos['prov_codigos'][datos['proveedor']], datos['codigos'][datos['recep']]
    mat = datos['mat_codigos'][datos['material']]
    resultado = _importar(logged_client, '\n'.join([
        'agrupador,proveedor_codigo,referencia_externa,ubicacion_recep,material_codigo,cantidad',
        f'A,{prov},REM-9,{recep},{mat},5',
        f'B,{prov},REM-9,{recep},{mat},5',      # misma referencia del mismo proveedor: no se crea
    ]))
    assert resultado['insertados'] == 1
    assert [(e['codigo'], 'ya está en la recepción' in e['razon']) for e in resultado['errores']] == [('B', True)]
    creadas = _recepciones_del_proveedor(wms, datos)
    assert len(creadas) == 1 and _recepcion(wms, creadas[0]['id_recepcion'])['referencia_externa'] == 'REM-9'


def test_los_numeros_de_documentos_son_unicos_por_tenant():
    from modules.schema_generator import WMS_TABLES
    tablas = {t['name']: t for t in WMS_TABLES}
    for tabla, columna in (('recepciones_cabecera', 'numero'), ('omc', 'numero'), ('pedidos_cabecera', 'nro_pedido')):
        unicos = [i['columns'] for i in tablas[tabla]['indexes'] if i.get('unique') and columna in i['columns']]
        assert unicos == [[columna, 'tenant_id']], tabla


# --- Renglones ---

@requires_db
@pytest.mark.parametrize('cambio, mensaje', [
    ({'cantidad_recibida': 'abc'}, 'Cantidad recibida: "abc" no es un número válido.'),
    ({'cantidad_recibida': 'nan'}, 'Cantidad recibida: "nan" no es un número válido.'),
    ({'cantidad_recibida': -5}, 'Cantidad recibida: no puede ser negativa.'),
    ({'cantidad_esperada': -1}, 'Cantidad esperada: no puede ser negativa.'),
    ({'cantidad_recibida': 1e15}, 'Cantidad recibida: el valor es demasiado grande.'),
    ({'tipo_stock': 'Inventado'}, 'Tipo de stock: "Inventado" no es válido.'),
    ({'fecha_vencimiento': '31/12/2026'}, 'Fecha de vencimiento: "31/12/2026" no es una fecha válida'),
    ({'lote': 'x' * 101}, 'Lote: admite hasta 100 caracteres.'),
    ({'id_material': 999999999}, 'El material elegido no existe.'),
    ({'id_material': 'material_ajeno_al_proveedor'}, 'no está asignado al proveedor de la recepción.'),
    ({'id_material': 'material_inactivo'}, 'está inactivo.'),
    ({'id_material': 'material_lote'}, 'lleva trazabilidad por lote: hay que indicar el lote.'),
    ({'id_material': 'material_lote', 'lote': 'unico'}, 'lleva trazabilidad por lote: hay que indicar el lote.'),
])
def test_renglon_invalido_no_se_guarda(logged_client, wms, datos, cambio, mensaje):
    """Antes: error 500 con una cantidad no numérica, cantidades negativas aceptadas y errores crudos de la base."""
    id_recepcion, _ = _nueva(logged_client, datos)
    cambio = {k: datos.get(v, v) if isinstance(v, str) else v for k, v in cambio.items()}
    id_material = cambio.pop('id_material', datos['material'])
    respuesta = _item(logged_client, id_recepcion, id_material, **cambio)
    assert respuesta['ok'] is False and mensaje in respuesta['msg']
    cur = wms.cursor()
    wms.commit()
    cur.execute("SELECT COUNT(*) AS n FROM recepciones_detalle WHERE id_recepcion = %s", (id_recepcion,))
    assert cur.fetchone()['n'] == 0


@requires_db
@pytest.mark.parametrize('material, cambio, codigo', [
    # Sin trazabilidad: ni lote ni vencimiento
    ('material', {'lote': 'L-1', 'fecha_vencimiento': ''}, 'no lleva trazabilidad: no se indica lote ni número de serie'),
    ('material', {'fecha_vencimiento': '2030-01-31'}, 'no lleva trazabilidad por lote: no se indica fecha de vencimiento'),
    # Por lote: el vencimiento es obligatorio
    ('material_lote', {'lote': 'L-1', 'fecha_vencimiento': ''}, 'hay que indicar la fecha de vencimiento'),
    # Por serie: la serie, sin vencimiento y una unidad
    ('material_serie', {}, 'hay que indicar el número de serie'),
    ('material_serie', {'lote': 'S-1', 'cantidad_recibida': 2, 'cantidad_esperada': 0, 'fecha_vencimiento': ''},
     'cada serie es una unidad'),
    ('material_serie', {'lote': 'S-1', 'cantidad_recibida': 1, 'cantidad_esperada': 0}, 'no lleva fecha de vencimiento'),
])
def test_la_trazabilidad_del_material_define_lote_serie_y_vencimiento(logged_client, wms, datos, material, cambio, codigo):
    id_recepcion, _ = _nueva(logged_client, datos)
    respuesta = _item(logged_client, id_recepcion, datos[material], **cambio)
    assert respuesta['ok'] is False and codigo in respuesta['msg'], respuesta


@requires_db
def test_un_numero_de_serie_es_una_unidad_y_no_se_repite(logged_client, wms, datos):
    serie = 'SN-' + uuid.uuid4().hex[:8].upper()
    primera, _ = _nueva(logged_client, datos)
    alta = _item(logged_client, primera, datos['material_serie'], lote=serie, cantidad_recibida=1, cantidad_esperada=0,
                 fecha_vencimiento='')
    assert alta['ok'] is True
    # Se puede volver a guardar el mismo renglón (no cuenta como repetida)
    assert _item(logged_client, primera, datos['material_serie'], id_detalle=alta['id_detalle'], lote=serie,
                 cantidad_recibida=1, cantidad_esperada=0, fecha_vencimiento='')['ok'] is True
    # En otro contenedor u otra recepción abierta, no
    otro = _item(logged_client, primera, datos['material_serie'], lote=serie.lower(), cantidad_recibida=1,
                 cantidad_esperada=0, fecha_vencimiento='', id_contenedor='S' + uuid.uuid4().hex[:7].upper())
    assert otro['ok'] is False and 'ya está cargado en la recepción' in otro['msg']
    segunda, _ = _nueva(logged_client, datos)
    otra = _item(logged_client, segunda, datos['material_serie'], lote=serie, cantidad_recibida=1, cantidad_esperada=0,
                 fecha_vencimiento='')
    assert otra['ok'] is False and 'ya está cargado en la recepción' in otra['msg']
    # Una vez en el stock, tampoco
    assert _cerrar(logged_client, primera, None, modo='recepcion')
    otra = _item(logged_client, segunda, datos['material_serie'], lote=serie, cantidad_recibida=1, cantidad_esperada=0,
                 fecha_vencimiento='')
    assert otra['ok'] is False and 'ya está en el stock' in otra['msg']


@requires_db
def test_sin_trazabilidad_el_lote_queda_unico(logged_client, wms, datos):
    id_recepcion, _ = _nueva(logged_client, datos)
    alta = _item(logged_client, id_recepcion, datos['material'], lote='unico', fecha_vencimiento='')
    assert alta['ok'] is True
    wms.commit()
    cur = wms.cursor()
    cur.execute("SELECT lote, fecha_vencimiento FROM recepciones_detalle WHERE id_detalle = %s", (alta['id_detalle'],))
    assert cur.fetchone() == {'lote': 'UNICO', 'fecha_vencimiento': None}


@requires_db
def test_renglon_valido_y_edicion(logged_client, wms, datos):
    id_recepcion, _ = _nueva(logged_client, datos)
    alta = _item(logged_client, id_recepcion, datos['material_lote'], lote='  L-2026  ', cantidad_recibida='7,5',
                 fecha_vencimiento='2027-01-31')
    assert alta['ok'] is True
    cur = wms.cursor()
    wms.commit()
    cur.execute("SELECT * FROM recepciones_detalle WHERE id_detalle = %s", (alta['id_detalle'],))
    det = cur.fetchone()
    assert (det['lote'], float(det['cantidad_recibida']), str(det['fecha_vencimiento'])) == ('L-2026', 7.5, '2027-01-31')

    edicion = _item(logged_client, id_recepcion, datos['material_lote'], id_detalle=alta['id_detalle'], lote='L-2026',
                    cantidad_recibida=9, tipo_stock='Calidad')
    assert edicion['ok'] is True
    wms.commit()
    cur.execute("SELECT cantidad_recibida, tipo_stock FROM recepciones_detalle WHERE id_detalle = %s", (alta['id_detalle'],))
    det = cur.fetchone()
    assert (float(det['cantidad_recibida']), det['tipo_stock'].lower()) == (9.0, 'calidad')
    # Al editar tampoco se le puede quitar el lote a un material que lo lleva
    sin_lote = _item(logged_client, id_recepcion, datos['material_lote'], id_detalle=alta['id_detalle'], lote='')
    assert sin_lote['ok'] is False and 'hay que indicar el lote' in sin_lote['msg']


@requires_db
def test_el_mismo_material_no_se_carga_dos_veces(logged_client, wms, datos):
    """Con dos lotes del mismo material, al cerrar el segundo se fundía con el primero en el stock."""
    id_recepcion, _ = _nueva(logged_client, datos)
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-A')['ok'] is True
    segundo = _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-B')
    assert segundo['ok'] is False and 'ya está cargado en el contenedor' in segundo['msg']
    assert _item(logged_client, id_recepcion, datos['material'])['ok'] is True      # otro material sí
    # En otro contenedor sí: es otra fila de stock
    otro = 'C' + uuid.uuid4().hex[:8].upper()
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-B', id_contenedor=otro)['ok'] is True
    wms.commit()
    cur = wms.cursor()
    cur.execute("SELECT id_contenedor FROM recepciones_detalle WHERE id_recepcion = %s AND id_material = %s ORDER BY id_detalle",
                (id_recepcion, datos['material_lote']))
    assert [r['id_contenedor'] for r in cur.fetchall()][1] == otro


@requires_db
def test_el_contenedor_de_un_renglon_no_puede_ser_de_otra_recepcion(logged_client, wms, datos):
    """Reusar un contenedor ajeno mezclaba stocks al cerrar y confirmaba stock que no era de la recepción."""
    primera, _ = _nueva(logged_client, datos)
    segunda, _ = _nueva(logged_client, datos)
    contenedor_primera = _recepcion(wms, primera)['id_contenedor']
    rechazado = _item(logged_client, segunda, datos['material'], id_contenedor=contenedor_primera)
    assert rechazado['ok'] is False and 'ya se usa en la recepción' in rechazado['msg']


# --- Cierre, OMC y stock ---

@requires_db
def test_ciclo_completo_cerrar_y_confirmar_la_omc(logged_client, wms, datos, usuario_wms):
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-A', cantidad_recibida=17)

    for destino, mensaje in ((datos['recep'], 'tiene que ser distinta de la ubicación de recepción'),
                             (999999999, 'La ubicación destino elegida no existe.'),
                             (datos['recep_ajena'], 'La ubicación destino elegida no existe.')):
        (aviso,) = _cerrar(logged_client, id_recepcion, destino)
        assert mensaje in aviso
    assert _recepcion(wms, id_recepcion)['estado'].capitalize() == 'Abierta' and _stock(wms, datos, datos['material_lote']) == {}

    (aviso,) = _cerrar(logged_client, id_recepcion, datos['destino'])
    assert 'cerrada' in aviso and 'OMC' in aviso
    assert _stock(wms, datos, datos['material_lote']) == {'RECEP': ('LOTE-A', 0, 0, 0, 17), 'DEST': ('LOTE-A', 0, 0, 17, 0)}
    omc = _omc(wms, id_recepcion)
    assert omc['estado'].capitalize() == 'Pendiente'
    cur = wms.cursor()                                                   # sus contenedores llevan la empresa
    cur.execute("SELECT tenant_id FROM omc_contenedores WHERE id_omc = %s", (omc['id_omc'],))
    assert [r['tenant_id'] for r in cur.fetchall()] == [datos['tenant']]

    # La recepción no confirma por su cuenta mientras la OMC está pendiente
    logged_client.post(f'/recepciones/confirmar_stock/{id_recepcion}')
    assert _flashes(logged_client) == [f'La entrada de esta recepción se confirma confirmando la OMC {omc["numero"]}.']
    assert _stock(wms, datos, datos['material_lote'])['DEST'] == ('LOTE-A', 0, 0, 17, 0)

    logged_client.post(f'/omc/confirmar/{omc["id_omc"]}', data={'password_admin': usuario_wms['password']})
    assert 'confirmada' in ' '.join(_flashes(logged_client)).lower()
    assert _stock(wms, datos, datos['material_lote']) == {'DEST': ('LOTE-A', 17, 17, 0, 0)}     # una sola vez, en el destino
    assert _recepcion(wms, id_recepcion)['estado'].capitalize() == 'Confirmada'


@requires_db
def test_cada_contenedor_va_a_su_destino_con_su_omc(logged_client, wms, datos, usuario_wms):
    """Dos contenedores con destinos distintos: una OMC por destino, y la recepción se confirma con la última."""
    id_recepcion, _ = _nueva(logged_client, datos)
    principal = _recepcion(wms, id_recepcion)['id_contenedor']
    otro = 'C' + uuid.uuid4().hex[:8].upper()
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-A', cantidad_recibida=5)['ok']
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-B', cantidad_recibida=7,
                 id_contenedor=otro)['ok']

    # Falta el destino de un contenedor: no se cierra
    logged_client.post(f'/recepciones/cerrar/{id_recepcion}',
                       data={'modo': 'almacenamiento', f'destino[{principal}]': datos['destino']})
    (aviso,) = _flashes(logged_client)
    assert f'contenedor {otro}' in aviso and _recepcion(wms, id_recepcion)['estado'] == 'Abierta'

    logged_client.post(f'/recepciones/cerrar/{id_recepcion}',
                       data={'modo': 'almacenamiento', f'destino[{principal}]': datos['destino'],
                             f'destino[{otro}]': datos['destino2']})
    (aviso,) = _flashes(logged_client)
    assert '2 OMCs generadas' in aviso
    wms.commit()
    cur = wms.cursor()
    cur.execute("""SELECT o.id_omc, o.id_ubicacion_destino, oc.id_contenedor, oc.id_contenedor_destino
                   FROM omc o JOIN omc_contenedores oc ON oc.id_omc = o.id_omc
                   WHERE o.id_recepcion = %s ORDER BY o.id_omc""", (id_recepcion,))
    omcs = cur.fetchall()
    assert [(o['id_ubicacion_destino'], o['id_contenedor'], o['id_contenedor_destino']) for o in omcs] == [
        (datos['destino'], principal, None), (datos['destino2'], otro, None)]
    # La ficha enlaza las dos OMC (antes sólo la última), cada una con su destino
    html = logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
    for o, destino in zip(omcs, (datos['destino'], datos['destino2']), strict=True):
        assert f'/omc/ver/{o["id_omc"]}' in html
        assert f'→ {datos["codigos"][destino]}' in html
    cur.execute("SELECT Ubicacion, IDContenedor, StockEntrando FROM stockcontable WHERE Material = %s AND StockEntrando > 0",
                (datos['material_lote'],))
    assert {(r['Ubicacion'], r['IDContenedor'], float(r['StockEntrando'])) for r in cur.fetchall()} == {
        (datos['destino'], principal, 5.0), (datos['destino2'], otro, 7.0)}

    logged_client.post(f'/omc/confirmar/{omcs[0]["id_omc"]}', data={'password_admin': usuario_wms['password']})
    _flashes(logged_client)
    assert _recepcion(wms, id_recepcion)['estado'] == 'Cerrada'          # queda la otra OMC pendiente
    logged_client.post(f'/omc/confirmar/{omcs[1]["id_omc"]}', data={'password_admin': usuario_wms['password']})
    _flashes(logged_client)
    assert _recepcion(wms, id_recepcion)['estado'] == 'Confirmada'


@requires_db
def test_todos_los_contenedores_a_la_misma_ubicacion(logged_client, wms, datos):
    """Con varios contenedores también se puede elegir un solo destino: una única OMC con todos."""
    id_recepcion, _ = _nueva(logged_client, datos)
    principal = _recepcion(wms, id_recepcion)['id_contenedor']
    otro = 'C' + uuid.uuid4().hex[:8].upper()
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-A', cantidad_recibida=5)['ok']
    assert _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-B', cantidad_recibida=7,
                 id_contenedor=otro)['ok']

    html = logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
    assert 'id="chk_mismo_destino"' in html and 'name="id_ubicacion_destino"' in html
    assert f'name="destino[{principal}]"' in html and f'name="destino[{otro}]"' in html

    (aviso,) = _cerrar(logged_client, id_recepcion, datos['destino'])      # sólo el destino común
    assert 'OMC' in aviso and 'OMCs' not in aviso
    wms.commit()
    cur = wms.cursor()
    cur.execute("""SELECT o.id_ubicacion_destino, oc.id_contenedor
                   FROM omc o JOIN omc_contenedores oc ON oc.id_omc = o.id_omc
                   WHERE o.id_recepcion = %s ORDER BY oc.id""", (id_recepcion,))
    assert [(r['id_ubicacion_destino'], r['id_contenedor']) for r in cur.fetchall()] == [
        (datos['destino'], principal), (datos['destino'], otro)]
    assert _recepcion(wms, id_recepcion)['id_ubicacion_destino'] == datos['destino']


@requires_db
def test_cerrar_dejando_el_material_en_la_ubicacion_de_recepcion(logged_client, wms, datos):
    """Opción 'mantener en recepción': el stock queda Disponible ahí, sin OMC."""
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material_lote'], lote='LOTE-R', cantidad_recibida=9)

    (aviso,) = _cerrar(logged_client, id_recepcion, '', modo='recepcion')
    assert 'cerrada' in aviso.lower() and 'Disponible' in aviso
    assert _stock(wms, datos, datos['material_lote']) == {'RECEP': ('LOTE-R', 9, 9, 0, 0)}
    assert _omc(wms, id_recepcion) is None
    r = _recepcion(wms, id_recepcion)
    assert r['estado'].capitalize() == 'Confirmada' and r['id_ubicacion_destino'] == datos['recep']


@requires_db
def test_el_destino_del_traslado_tiene_que_ser_de_almacenamiento(logged_client, wms, datos):
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=3)

    (aviso,) = _cerrar(logged_client, id_recepcion, datos['otra_recep'])
    assert 'debe ser de almacenamiento' in aviso
    assert _recepcion(wms, id_recepcion)['estado'].capitalize() == 'Abierta'
    assert _stock(wms, datos, datos['material']) == {}


@requires_db
def test_el_cierre_exige_elegir_que_hacer_con_el_material(logged_client, wms, datos):
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=3)

    (aviso,) = _cerrar(logged_client, id_recepcion, datos['destino'], modo='')
    assert 'Debe elegir' in aviso
    assert _recepcion(wms, id_recepcion)['estado'].capitalize() == 'Abierta'


@requires_db
def test_anular_la_omc_no_duplica_stock_y_confirma_la_recepcion(logged_client, wms, datos):
    """Se podía confirmar desde la recepción y después anular la OMC: el stock quedaba en las dos ubicaciones.
    Y al anular la OMC la recepción quedaba Cerrada para siempre."""
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=17)
    _cerrar(logged_client, id_recepcion, datos['destino'])
    omc = _omc(wms, id_recepcion)
    logged_client.post(f'/recepciones/confirmar_stock/{id_recepcion}')     # rechazado: la OMC está pendiente
    _flashes(logged_client)

    logged_client.post(f'/omc/anular/{omc["id_omc"]}')
    assert 'anulada' in ' '.join(_flashes(logged_client)).lower()
    stock = _stock(wms, datos, datos['material'])
    assert stock['RECEP'] == ('UNICO', 17, 17, 0, 0)                       # disponible en la ubicación de recepción
    assert stock.get('DEST', ('UNICO', 0, 0, 0, 0))[1:] == (0, 0, 0, 0)    # y nada en el destino
    r = _recepcion(wms, id_recepcion)
    assert r['estado'].capitalize() == 'Confirmada' and r['id_ubicacion_destino'] == datos['recep']


@requires_db
def test_recepcion_cerrada_sin_omc_se_confirma_desde_la_recepcion(logged_client, wms, datos):
    """Recepciones cerradas antes de que existiera la OMC: confirmar pasa el stock al destino y limpia el origen."""
    id_recepcion, _ = _nueva(logged_client, datos)
    _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=5)
    _cerrar(logged_client, id_recepcion, datos['destino'])
    cur = wms.cursor()
    cur.execute("DELETE FROM omc_contenedores WHERE id_omc IN (SELECT id_omc FROM omc WHERE id_recepcion = %s)", (id_recepcion,))
    cur.execute("DELETE FROM omc WHERE id_recepcion = %s", (id_recepcion,))
    wms.commit()

    logged_client.post(f'/recepciones/confirmar_stock/{id_recepcion}')
    assert 'Entrada confirmada' in _flashes(logged_client)[0]
    assert _stock(wms, datos, datos['material']) == {'DEST': ('UNICO', 5, 5, 0, 0)}
    assert _recepcion(wms, id_recepcion)['estado'].capitalize() == 'Confirmada'


# --- Importación ---

def _importar(client, contenido):
    r = client.post('/recepciones/importar', data={
        'archivo': (io.BytesIO(contenido.encode('utf-8')), 'recepciones.csv')}, content_type='multipart/form-data')
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def _recepciones_del_proveedor(conn, datos):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT id_recepcion, id_ubicacion_destino FROM recepciones_cabecera WHERE id_proveedor = %s ORDER BY id_recepcion",
                (datos['proveedor'],))
    return cur.fetchall()


@requires_db
def test_importar(logged_client, wms, datos):
    prov, recep, destino = datos['prov_codigos'][datos['proveedor']], datos['codigos'][datos['recep']], datos['codigos'][datos['destino']]
    mat, mat_lote = datos['mat_codigos'][datos['material']], datos['mat_codigos'][datos['material_lote']]
    ajeno = datos['mat_codigos'][datos['material_ajeno_al_proveedor']]
    encabezado = 'agrupador,proveedor_codigo,ubicacion_recep,ubicacion_destino,material_codigo,lote,fecha_vencimiento,cantidad,tipo_stock'
    resultado = _importar(logged_client, '\n'.join([
        encabezado,
        f'BUENA,{prov},{recep},{destino},{mat},,,100,',
        f'BUENA,{prov},{recep},{destino},{mat_lote},L-1,2027-06-30,"12,5",Calidad',
        # Un grupo con una línea mala no se guarda ni en parte (antes quedaba la recepción a medias, o vacía)
        f'MALA,{prov},{recep},,{mat},,,5,',
        f'MALA,{prov},{recep},,NOEXISTE,,,5,',
        f'MALA,{prov},{recep},,{ajeno},,,5,',
        f'MALA,{prov},{recep},,{mat_lote},,,5,',
        f'MALA,{prov},{recep},,{mat},,,-1,',
        f'REPETIDO,{prov},{recep},,{mat_lote},L-1,2027-06-30,5,',
        f'REPETIDO,{prov},{recep},,{mat_lote},L-2,2027-06-30,5,',
        f'DESTINO,{prov},{recep},NOEXISTE,{mat},,,5,',
        f'UBICACION,{prov},{destino},,{mat},,,5,',
        f'PROVEEDOR,NOEXISTE,{recep},,{mat},,,5,',
    ]))
    assert resultado['insertados'] == 1
    razones = [(e['codigo'], e['fila'], e['razon']) for e in resultado['errores']]
    assert ('MALA', 4, 'Material "NOEXISTE" no encontrado') in razones
    assert any(c == 'MALA' and f == 5 and 'no está asignado al proveedor' in r for c, f, r in razones)
    assert any(c == 'MALA' and f == 6 and 'hay que indicar el lote' in r for c, f, r in razones)
    assert ('MALA', 7, 'Cantidad esperada: no puede ser negativa.') in razones
    assert any(c == 'REPETIDO' and f == 9 and 'está repetido en ese contenedor' in r for c, f, r in razones)
    assert ('DESTINO', 10, 'Ubicación destino "NOEXISTE" no encontrada') in razones
    assert any(c == 'UBICACION' and 'no es de recepción' in r for c, f, r in razones)
    assert ('PROVEEDOR', 12, 'Proveedor "NOEXISTE" no encontrado') in razones

    creadas = _recepciones_del_proveedor(wms, datos)
    assert len(creadas) == 1 and creadas[0]['id_ubicacion_destino'] == datos['destino']
    cur = wms.cursor()
    cur.execute("""SELECT id_material, lote, cantidad_esperada, cantidad_recibida, tipo_stock, fecha_vencimiento
                   FROM recepciones_detalle WHERE id_recepcion = %s ORDER BY id_detalle""", (creadas[0]['id_recepcion'],))
    lineas = [(r['id_material'], r['lote'], float(r['cantidad_esperada']), float(r['cantidad_recibida']), r['tipo_stock'].lower(),
               str(r['fecha_vencimiento'] or '')) for r in cur.fetchall()]
    assert lineas == [(datos['material'], 'UNICO', 100.0, 0.0, 'libre venta', ''),
                      (datos['material_lote'], 'L-1', 12.5, 0.0, 'calidad', '2027-06-30')]


# --- Los estados se guardan como los define el esquema ---

def test_los_enum_de_mysql_conservan_sus_valores():
    """El generador pasaba los valores a mayúsculas ('ABIERTA'): la base devolvía un texto que las
    pantallas, que comparan con 'Abierta', no reconocían."""
    from modules.schema_generator import ENGINE_MAP
    traducir = ENGINE_MAP['mysql']().translate_type
    assert traducir("enum('Abierta','Cerrada')") == "ENUM('Abierta','Cerrada')"
    assert traducir("enum('Libre Venta','Mal Estado')") == "ENUM('Libre Venta','Mal Estado')"


@requires_db
def test_la_ficha_de_una_recepcion_abierta_ofrece_cerrarla(logged_client, wms, datos):
    id_recepcion, _ = _nueva(logged_client, datos)
    assert _recepcion(wms, id_recepcion)['estado'] == 'Abierta'          # tal cual, no 'ABIERTA'
    html = logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
    assert f'/recepciones/cerrar/{id_recepcion}' in html and '>Abierta</span>' in html
    # Al cerrar se elige entre dejar el material en recepción o moverlo a almacenamiento
    assert 'name="modo" value="recepcion"' in html
    assert 'name="modo" value="almacenamiento"' in html
    # El buscador de destino sólo ofrece ubicaciones de almacenamiento (no las de recepción)
    url = f'/recepciones/buscar_destinos/{id_recepcion}?solo_con_lugar=0&q='
    for id_ubi, ofrecida in ((datos['destino'], True), (datos['recep'], False), (datos['otra_recep'], False)):
        ids = [u['id'] for u in logged_client.get(url + datos['codigos'][id_ubi]).get_json()['ubicaciones']]
        assert (id_ubi in ids) is ofrecida, id_ubi
    assert 'id="sel_ubicacion_destino"' in html and 'name="id_ubicacion_destino"' in html


@requires_db
def test_destino_sugerido_con_lugar_y_el_mismo_material(logged_client, wms, datos):
    """El buscador del cierre: solo las que tienen lugar, primero donde ya está el material, y la sugerida."""
    id_recepcion, _ = _nueva(logged_client, datos)
    assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=5)['ok']
    prefijo = 'DS' + uuid.uuid4().hex[:6].upper()
    cur = wms.cursor()
    cur.execute("SELECT tipoubicacion FROM ubicaciones WHERE id = %s", (datos['destino'],))
    tipo = cur.fetchone()['tipoubicacion']
    ids = {}
    for nombre, capacidad, entrada in (('CHICA', 3, 1), ('CONMAT', 100, 1), ('VACIA', 0, 1), ('SINENTRADA', 0, 0)):
        cur.execute("""INSERT INTO ubicaciones (codigo, descipcion, tipoubicacion, capacidad_maxima, ocupado, orden_picking,
                                                disponible_entrada, activo, tenant_id)
                       VALUES (%s, %s, %s, %s, 0, 0, %s, 1, %s)""",
                    (f'{prefijo}-{nombre}', nombre, tipo, capacidad, entrada, datos['tenant']))
        ids[nombre] = cur.lastrowid
    cur.execute("INSERT INTO stockcontable (Ubicacion, Material, StockTotal, StockDisponible, IDContenedor, tenant_id) "
                "VALUES (%s, %s, 10, 10, %s, %s)", (ids['CONMAT'], datos['material'], prefijo, datos['tenant']))
    wms.commit()
    try:
        url = f'/recepciones/buscar_destinos/{id_recepcion}?q={prefijo}'
        r = logged_client.get(url).get_json()
        assert r['carga']['unidades'] == 5
        # CHICA no tiene lugar (5 > 3) y SINENTRADA no admite entradas; primero la que ya tiene el material
        assert [(u['id'], u['motivo']) for u in r['ubicaciones']] == [
            (ids['CONMAT'], 'Ya tiene el material'), (ids['VACIA'], 'Vacía')]
        assert r['ubicaciones'][0]['materiales'] == [datos['mat_codigos'][datos['material']]]
        todas = logged_client.get(url + '&solo_con_lugar=0').get_json()['ubicaciones']
        assert [u['id'] for u in todas] == [ids['CONMAT'], ids['VACIA'], ids['CHICA']]
        assert todas[-1]['entra'] is False and todas[-1]['uso_despues'] == 167
        assert [u['id'] for u in logged_client.get(url + '&mismo_material=1').get_json()['ubicaciones']] == [ids['CONMAT']]
        # El cierre tampoco acepta una ubicación sin entrada
        mensajes = _cerrar(logged_client, id_recepcion, ids['SINENTRADA'])
        assert any('no admite entradas' in m for m in mensajes), mensajes
        assert _recepcion(wms, id_recepcion)['estado'] == 'Abierta'
    finally:
        cur.execute("DELETE FROM stockcontable WHERE IDContenedor = %s", (prefijo,))
        cur.execute("DELETE FROM ubicaciones WHERE codigo LIKE %s", (prefijo + '%',))
        wms.commit()


@requires_db
def test_los_nombres_con_comillas_no_rompen_el_buscador_ni_el_boton_editar(logged_client, wms, datos):
    """Un material como Tornillo 1/4" x 2" rompía el HTML de los resultados del buscador
    y del botón Editar: la comilla cerraba el atributo y el clic no hacía nada."""
    id_recepcion, _ = _nueva(logged_client, datos)
    assert _item(logged_client, id_recepcion, datos['material_comillas'], lote='LOTE"1',
                 observaciones='Dice "x"')['ok'] is True
    html = logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)

    # El botón de la grilla lleva los datos en un atributo JSON, no en un onclick con comillas
    assert 'class="btn-editar-item"' in html and 'onclick="editarItem(' not in html
    datos_item = json.loads(re.search(r"data-item='([^']*)'", html).group(1))
    assert (datos_item['material_nombre'], datos_item['lote'], datos_item['observaciones']) == (
        'Tornillo 1/4" x 2"', 'LOTE"1', 'Dice "x"')

    # El desplegable del buscador se arma con nodos del DOM, sin onclick interpolado
    plantilla = (Path(__file__).resolve().parents[1] / 'templates' / 'recepciones_ver.html').read_text(encoding='utf-8')
    assert 'onclick="seleccionarMaterial(' not in plantilla
    assert "document.createElement('div')" in plantilla and 'codigo.textContent' in plantilla


@requires_db
def test_buscar_material_por_codigo_exacto(logged_client, wms, datos):
    """Lector o Enter en el buscador: todos los códigos del material y, si no se puede recibir, el motivo."""
    import random
    barras = '779' + ''.join(random.choice('0123456789') for _ in range(9))       # 12 dígitos
    caja = '1779' + ''.join(random.choice('0123456789') for _ in range(9))
    cur = wms.cursor()
    cur.execute("UPDATE materiales SET codigo_barras = %s, codigo_alternativo = %s WHERE id = %s",
                ('0' + barras, 'ALT-' + barras, datos['material']))
    cur.execute("UPDATE material_proveedor SET codigo_referencia_prov = %s WHERE id_material = %s",
                ('PRV-' + barras, datos['material']))
    cur.execute("INSERT INTO material_presentaciones (id_material, nombre, codigo_barras, cantidad_unidades, activo, tenant_id) "
                "VALUES (%s, 'Caja', %s, 12, 1, %s)", (datos['material'], caja, datos['tenant']))
    cur.execute("UPDATE materiales SET codigo_barras = %s WHERE id = %s", ('8' + barras, datos['material_ajeno_al_proveedor']))
    cur.execute("UPDATE materiales SET codigo_barras = %s WHERE id = %s", ('9' + barras, datos['material_inactivo']))
    wms.commit()
    url = f"/recepciones/buscar_barcode/{datos['proveedor']}?barcode="
    try:
        codigo = datos['mat_codigos'][datos['material']]
        for valor in (codigo, '0' + barras, barras, 'PRV-' + barras, 'ALT-' + barras):   # sin el 0 inicial también
            assert logged_client.get(url + valor).get_json().get('id') == datos['material'], valor
        mat = logged_client.get(url + caja).get_json()
        assert mat['id'] == datos['material'] and mat['presentacion'] == 'Caja (12 u.)' and mat['presentacion_unidades'] == 12

        assert 'no está asignado a este proveedor' in logged_client.get(url + '8' + barras).get_json()['error']
        assert 'está inactivo' in logged_client.get(url + '9' + barras).get_json()['error']
        assert 'No hay ningún material' in logged_client.get(url + 'NO-EXISTE-' + barras).get_json()['error']

        # La búsqueda por texto también encuentra la caja, y lo exacto va primero
        lista = logged_client.get(f"/recepciones/buscar_materiales/{datos['proveedor']}?q={caja[:8]}").get_json()
        assert [m['id'] for m in lista] == [datos['material']]
        assert logged_client.get(f"/recepciones/buscar_materiales/{datos['proveedor']}?q=%25").get_json() == []
    finally:
        cur.execute("DELETE FROM material_presentaciones WHERE id_material = %s", (datos['material'],))
        wms.commit()


def test_la_ficha_busca_el_codigo_exacto_con_enter():
    """Enter en el buscador busca el código exacto sin esperar la lista (antes no hacía nada)."""
    html = (Path(__file__).resolve().parents[1] / 'templates' / 'recepciones_ver.html').read_text(encoding='utf-8')
    assert 'buscarPorCodigo(q)' in html and "(mat && mat.error)" in html


def test_la_ficha_no_muestra_la_cantidad_esperada():
    """Por ahora la cantidad esperada no se carga desde la ficha: el campo va oculto y un ítem nuevo la deja en 0."""
    html = (Path(__file__).resolve().parents[1] / 'templates' / 'recepciones_ver.html').read_text(encoding='utf-8')
    assert '<input type="hidden" id="inp_cant_esp" value="">' in html
    assert 'for="inp_cant_esp"' not in html
    assert "cantidad_esperada:  document.getElementById('inp_cant_esp').value || 0" in html
    assert '{% set mostrar_esperada = false %}' in html                 # tampoco la columna de la grilla


def test_tab_con_un_codigo_escrito_busca_el_material():
    """Tab con un código escrito busca igual que Enter (hay lectores que terminan con Tab), en la ficha y en el móvil."""
    raiz = Path(__file__).resolve().parents[1] / 'templates'
    ficha = (raiz / 'recepciones_ver.html').read_text(encoding='utf-8')
    assert "e.key === 'Tab' && !e.shiftKey" in ficha
    assert ficha.count('if (confirmaCodigo(e, this))') == 2          # buscador y lector
    movil = (raiz / 'movil_recepcion_detalle.html').read_text(encoding='utf-8')
    assert "e.key === 'Tab' && !e.shiftKey" in movil


# --- Guardado en VLM / carrusel (modules/vlm.py) ---

def _equipo_vlm(logged_client, wms, datos, bandejas=2, compartimentos=2, capacidad=10):
    """Un tipo de almacenamiento automatizado y los compartimentos de un equipo generados desde Ubicaciones."""
    cur = wms.cursor()
    codigo = _codigo()
    cur.execute("INSERT INTO tipos_almacenamiento (codigo, nombre, automatizado, activo, tenant_id) "
                "VALUES (%s, 'VLM de prueba', 1, 1, %s)", (codigo, datos['tenant']))
    id_almac = cur.lastrowid
    cur.execute("SELECT tipoubicacion FROM ubicaciones WHERE id = %s", (datos['destino'],))
    tipo = cur.fetchone()['tipoubicacion']
    wms.commit()
    equipo = PREFIJO + uuid.uuid4().hex[:6].upper()
    logged_client.post('/ubicaciones/generar', data={
        'equipo': equipo.lower(), 'bandejas': bandejas, 'compartimentos': compartimentos,
        'id_tipo_almacenamiento': id_almac, 'id_tipoubicacion': tipo, 'capacidad_maxima': capacidad})
    return equipo, id_almac, tipo, _flashes(logged_client)


@requires_db
def test_generar_compartimentos_de_un_vlm(logged_client, wms, datos):
    equipo, id_almac, tipo, mensajes = _equipo_vlm(logged_client, wms, datos, bandejas=3, compartimentos=2)
    try:
        assert mensajes == [f'{equipo}: 6 compartimento(s) creado(s).']
        wms.commit()
        cur = wms.cursor()
        cur.execute("""SELECT codigo, pasillo, estante, posicion, capacidad_maxima FROM ubicaciones
                       WHERE pasillo = %s ORDER BY orden_picking""", (equipo,))
        filas = cur.fetchall()
        assert [f['codigo'] for f in filas][:3] == [f'{equipo}-B01-C01', f'{equipo}-B01-C02', f'{equipo}-B02-C01']
        assert (filas[-1]['pasillo'], filas[-1]['estante'], filas[-1]['posicion'], float(filas[-1]['capacidad_maxima'])) == (
            equipo, 'B03', 'C02', 10.0)
        # Volver a generar con más bandejas solo agrega las nuevas
        logged_client.post('/ubicaciones/generar', data={'equipo': equipo, 'bandejas': 4, 'compartimentos': 2,
                                                         'id_tipo_almacenamiento': id_almac, 'id_tipoubicacion': tipo})
        assert _flashes(logged_client) == [f'{equipo}: 2 compartimento(s) creado(s); 6 ya existían y no se tocaron.']
        # El tipo de almacenamiento tiene que ser automatizado y el código del equipo, simple
        cur.execute("UPDATE tipos_almacenamiento SET automatizado = 0 WHERE id = %s", (id_almac,))
        wms.commit()
        for datos_malos, error in (({'id_tipo_almacenamiento': id_almac}, 'automatizado'),
                                   ({'equipo': 'VLM 1'}, 'sin espacios'), ({'bandejas': 0}, 'entre 1 y 999')):
            form = {'equipo': equipo, 'bandejas': 1, 'compartimentos': 1, 'id_tipoubicacion': tipo,
                    'id_tipo_almacenamiento': id_almac, **datos_malos}
            logged_client.post('/ubicaciones/generar', data=form)
            assert any(error in m for m in _flashes(logged_client)), datos_malos
    finally:
        cur = wms.cursor()
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_generar_bandejas_con_distinta_cantidad_de_compartimentos(logged_client, wms, datos):
    """Las bandejas van por grupos (desde, hasta, compartimentos); se pueden agregar compartimentos a una bandeja."""
    cur = wms.cursor()
    cur.execute("INSERT INTO tipos_almacenamiento (codigo, nombre, automatizado, activo, tenant_id) "
                "VALUES (%s, 'VLM de prueba', 1, 1, %s)", (_codigo(), datos['tenant']))
    id_almac = cur.lastrowid
    cur.execute("SELECT tipoubicacion FROM ubicaciones WHERE id = %s", (datos['destino'],))
    tipo = cur.fetchone()['tipoubicacion']
    wms.commit()
    equipo = PREFIJO + uuid.uuid4().hex[:6].upper()
    base = {'equipo': equipo, 'id_tipo_almacenamiento': id_almac, 'id_tipoubicacion': tipo, 'volver': 'vlm'}

    def generar(*grupos):
        logged_client.post('/ubicaciones/generar', data={
            **base, 'grupo_desde': [g[0] for g in grupos], 'grupo_hasta': [g[1] for g in grupos],
            'grupo_compartimentos': [g[2] for g in grupos]})
        return _flashes(logged_client)

    def por_bandeja():
        wms.commit()
        cur.execute("SELECT estante, COUNT(*) AS n FROM ubicaciones WHERE pasillo = %s GROUP BY estante ORDER BY estante",
                    (equipo,))
        return {f['estante']: f['n'] for f in cur.fetchall()}

    try:
        assert generar((1, 3, 4), (4, 5, 6)) == [f'{equipo}: 24 compartimento(s) creado(s).']
        assert por_bandeja() == {'B01': 4, 'B02': 4, 'B03': 4, 'B04': 6, 'B05': 6}
        # A la bandeja 2 se le agregan dos compartimentos; la 6 es nueva
        assert generar((2, 2, 6), (6, 6, 2)) == [f'{equipo}: 4 compartimento(s) creado(s); 4 ya existían y no se tocaron.']
        assert por_bandeja() == {'B01': 4, 'B02': 6, 'B03': 4, 'B04': 6, 'B05': 6, 'B06': 2}
        html = logged_client.get('/vlm').get_data(as_text=True)
        assert '6 bandeja(s) · 28 compartimento(s)' in html
        assert f'abrirGenerarVlm("{equipo}", "", 6)' in html.replace('&#34;', '"')     # sigue en la bandeja 7
        # Validaciones
        for grupos, error in ((((1, 3, 4), (3, 5, 6)), 'La bandeja 3 está en más de un grupo.'),
                              (((5, 2, 4),), 'la bandeja final (2) es menor que la inicial (5).'),
                              (((1, 2, 4), (3, 4, 100)), 'Grupo 2: Compartimentos por bandeja: entre 1 y 99.'),
                              (((1, 1000, 4),), 'entre 1 y 999')):
            mensajes = generar(*grupos)
            assert any(error in m for m in mensajes), (grupos, mensajes)
        logged_client.post('/ubicaciones/generar', data={**base, 'grupo_desde': [''], 'grupo_hasta': [''],
                                                         'grupo_compartimentos': ['']})
        assert _flashes(logged_client) == ['Indicá al menos un grupo de bandejas.']
        assert por_bandeja()['B02'] == 6
    finally:
        cur.execute("DELETE FROM ubicaciones WHERE pasillo = %s", (equipo,))
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_cerrar_en_un_vlm_y_guardar_bandeja_por_bandeja(logged_client, wms, datos):
    """Cada renglón va a un compartimento con lugar; se confirma con "caja" o "vaciar" y al final queda Confirmada."""
    equipo, id_almac, _, _ = _equipo_vlm(logged_client, wms, datos, bandejas=2, compartimentos=2, capacidad=10)
    try:
        id_recepcion, _ = _nueva(logged_client, datos)
        principal = _recepcion(wms, id_recepcion)['id_contenedor']
        otro = 'V' + uuid.uuid4().hex[:7].upper()
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=8)['ok']
        assert _item(logged_client, id_recepcion, datos['material_lote'], lote='L-1', cantidad_recibida=6)['ok']
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=2, id_contenedor=otro)['ok']

        # El buscador de la opción "mover" no ofrece compartimentos del equipo
        r = logged_client.get(f'/recepciones/buscar_destinos/{id_recepcion}?solo_con_lugar=0&q={equipo}').get_json()
        assert r['ubicaciones'] == []
        html = logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
        assert 'name="modo" value="vlm"' in html and f'<option value="{equipo}">' in html

        logged_client.post(f'/recepciones/cerrar/{id_recepcion}', data={'modo': 'vlm', 'equipo': equipo})
        assert any('Guardado GVL-' in m for m in _flashes(logged_client))
        assert _recepcion(wms, id_recepcion)['estado'] == 'Cerrada'
        wms.commit()
        cur = wms.cursor()
        cur.execute("SELECT id_guardado, numero, estado FROM vlm_guardados WHERE id_recepcion = %s", (id_recepcion,))
        guardado = cur.fetchone()
        cur.execute("""SELECT d.id, d.bandeja, u.codigo, d.id_material, d.cantidad, d.id_contenedor_origen
                       FROM vlm_guardados_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                       WHERE d.id_guardado = %s ORDER BY d.id""", (guardado['id_guardado'],))
        renglones = cur.fetchall()
        # 8 + 2 del mismo material: el segundo va al mismo compartimento (entra justo: 10); el lote, a otro
        asignados = {(r['id_material'], r['id_contenedor_origen']): r['codigo'] for r in renglones}
        assert asignados[(datos['material'], principal)] == asignados[(datos['material'], otro)] == f'{equipo}-B01-C01'
        assert asignados[(datos['material_lote'], principal)] == f'{equipo}-B01-C02'       # misma bandeja
        assert {r['bandeja'] for r in renglones} == {'B01'}
        # Saliendo en recepción y Entrando en el compartimento (con el contenedor original)
        cur.execute("""SELECT SUM(StockSaliendo) AS s FROM stockcontable WHERE Ubicacion = %s
                       AND Material IN (%s, %s)""", (datos['recep'], datos['material'], datos['material_lote']))
        assert float(cur.fetchone()['s']) == 16
        url = f'/recepciones/cerrar/{id_recepcion}/vlm/{guardado["id_guardado"]}'
        pagina = logged_client.get(url).get_data(as_text=True)
        assert 'Bandeja B01' in pagina and guardado['numero'] in pagina
        # Confirmar entrada directo no: se confirma guardando
        logged_client.post(f'/recepciones/confirmar_stock/{id_recepcion}')
        assert any('guardando en el VLM' in m for m in _flashes(logged_client))

        por_clave = {(r['id_material'], r['id_contenedor_origen']): r['id'] for r in renglones}
        caja = logged_client.post(url + '/guardar', json={'id_detalle': por_clave[(datos['material'], otro)], 'modo': 'caja'}).get_json()
        assert caja['ok'] and caja['destino'] == otro and caja['pendientes'] == 2
        repetido = logged_client.post(url + '/guardar', json={'id_detalle': por_clave[(datos['material'], otro)], 'modo': 'caja'}).get_json()
        assert repetido['ok'] is False and 'ya se guardó' in repetido['msg']
        vaciar = logged_client.post(url + '/guardar', json={'id_detalle': por_clave[(datos['material'], principal)],
                                                            'modo': 'vaciar'}).get_json()
        assert vaciar['ok'] and vaciar['destino'].startswith('VC') and len(vaciar['destino']) == 10
        assert _recepcion(wms, id_recepcion)['estado'] == 'Cerrada'
        ultimo = logged_client.post(url + '/guardar', json={'id_detalle': por_clave[(datos['material_lote'], principal)],
                                                            'modo': 'vaciar'}).get_json()
        assert ultimo['ok'] and ultimo['pendientes'] == 0
        assert _recepcion(wms, id_recepcion)['estado'] == 'Confirmada'
        wms.commit()
        cur.execute("SELECT estado FROM vlm_guardados WHERE id_guardado = %s", (guardado['id_guardado'],))
        assert cur.fetchone()['estado'] == 'Confirmado'
        # El stock: nada en recepción; en el compartimento C01, la caja (2) y lo vaciado (8); en C02, el lote
        cur.execute("""SELECT u.codigo, sc.IDContenedor, sc.Lote, sc.StockTotal, sc.StockDisponible, sc.StockEntrando,
                              sc.StockSaliendo
                       FROM stockcontable sc JOIN ubicaciones u ON u.id = sc.Ubicacion
                       WHERE sc.Material IN (%s, %s) ORDER BY u.codigo, sc.StockTotal""",
                    (datos['material'], datos['material_lote']))
        stock = [(f['codigo'], f['IDContenedor'], f['Lote'], float(f['StockTotal']), float(f['StockDisponible']),
                  float(f['StockEntrando']), float(f['StockSaliendo'])) for f in cur.fetchall()]
        assert stock == [(f'{equipo}-B01-C01', otro, 'UNICO', 2, 2, 0, 0),
                         (f'{equipo}-B01-C01', vaciar['destino'], 'UNICO', 8, 8, 0, 0),
                         (f'{equipo}-B01-C02', ultimo['destino'], 'L-1', 6, 6, 0, 0)]
    finally:
        cur = wms.cursor()
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_guardar_con_el_plc_del_vlm(logged_client, wms, datos):
    """Fase 2: el controlador trae las bandejas, enciende el LED del compartimento y Validar guarda el renglón."""
    import time

    from modules.vlm_controlador import Controlador
    from modules.vlm_plc import LED_ORIGEN

    equipo, id_almac, _, _ = _equipo_vlm(logged_client, wms, datos, bandejas=2, compartimentos=2, capacidad=10)
    simulador = SimuladorPLC({1: [1]}, duracion=0.05)
    servidor = ServidorSimulado(simulador)
    puerto = servidor.iniciar()
    controlador = None
    try:
        cur = wms.cursor()
        for codigo, led in (('B01-C01', 11), ('B01-C02', 12), ('B02-C01', 21)):
            cur.execute("UPDATE ubicaciones SET indicador = %s WHERE codigo = %s", (led, f'{equipo}-{codigo}'))
        cur.execute("""INSERT INTO vlm_equipos (codigo, nombre, tipo, bocas, estaciones_boca1, indicador, indicador_max,
                                                protocolo, host, puerto, unit_id, timeout_ms, intervalo_ms, activo, tenant_id)
                       VALUES (%s, 'VLM con PLC', 'VLM', 1, '1', 'led', 32, 'modbus_tcp', '127.0.0.1', %s, 1, 1000, 500, 1, %s)""",
                    (equipo, puerto, datos['tenant']))
        wms.commit()
        cur.execute("SELECT * FROM vlm_equipos WHERE codigo = %s", (equipo,))
        fila_equipo = cur.fetchone()

        id_recepcion, _ = _nueva(logged_client, datos)
        otro = 'V' + uuid.uuid4().hex[:7].upper()
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=8)['ok']
        assert _item(logged_client, id_recepcion, datos['material_lote'], lote='L-1', cantidad_recibida=6)['ok']
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=5, id_contenedor=otro)['ok']
        logged_client.post(f'/recepciones/cerrar/{id_recepcion}', data={'modo': 'vlm', 'equipo': equipo})
        _flashes(logged_client)
        wms.commit()
        cur.execute("SELECT id_guardado FROM vlm_guardados WHERE id_recepcion = %s", (id_recepcion,))
        id_guardado = cur.fetchone()['id_guardado']
        cur.execute("""SELECT d.id, u.codigo FROM vlm_guardados_detalle d JOIN ubicaciones u ON u.id = d.id_ubicacion
                       WHERE d.id_guardado = %s ORDER BY d.id""", (id_guardado,))
        renglones = [(r['id'], r['codigo'][len(equipo) + 1:]) for r in cur.fetchall()]
        assert [c for _, c in renglones] == ['B01-C01', 'B01-C02', 'B02-C01']      # el 5 no entra con el 8: otra bandeja

        url = f'/recepciones/cerrar/{id_recepcion}/vlm/{id_guardado}'
        pagina = logged_client.get(url).get_data(as_text=True)
        assert 'Usar el equipo' in pagina and 'VLM con PLC' in pagina
        mal = logged_client.post(url + '/equipo', json={'accion': 'iniciar', 'boca': 2, 'modo': 'vaciar'}).get_json()
        assert mal['ok'] is False and 'no tiene la boca 2' in mal['msg']
        assert logged_client.post(url + '/equipo', json={'accion': 'iniciar', 'boca': 1, 'modo': 'vaciar'}).get_json()['ok']

        conn = __import__('modules.db_config', fromlist=['x']).get_db_connection()
        controlador = Controlador(fila_equipo, conn, pausa_escritura=0)

        def girar_hasta(condicion, vueltas=60):
            for _ in range(vueltas):
                controlador.ciclo()
                if condicion():
                    return True
                time.sleep(0.06)
            return False

        def led():
            return simulador.registros[LED_ORIGEN[1]]

        def estado():
            return logged_client.get(url + '/estado').get_json()

        # Trae la bandeja 1 y enciende el LED del primer compartimento
        assert girar_hasta(lambda: led() == 11)
        e = estado()
        assert e['en_curso'] == renglones[0][0] and e['estacion'] == 1 and e['bandejas']['B01'] == 'En la estación 1'
        # Validar guarda el renglón (vaciando) y pasa al siguiente compartimento de la misma bandeja
        simulador.validar(1)
        assert girar_hasta(lambda: led() == 12)
        assert estado()['guardados'] == [renglones[0][0]]
        simulador.validar(1)
        # Bandeja 1 terminada: vuelve a su lugar y viene la 2
        assert girar_hasta(lambda: led() == 21)
        assert estado()['bandejas'] == {'B01': '', 'B02': 'En la estación 1'}
        simulador.validar(1)
        assert girar_hasta(lambda: led() == 0 and not simulador.registros[13])           # apaga y devuelve la bandeja
        assert _recepcion(wms, id_recepcion)['estado'] == 'Confirmada'
        wms.commit()
        cur.execute("SELECT estado, modo, id_contenedor_destino, usuario_guardado FROM vlm_guardados_detalle "
                    "WHERE id_guardado = %s", (id_guardado,))
        filas = cur.fetchall()
        assert {f['estado'] for f in filas} == {'Guardado'} and {f['modo'] for f in filas} == {'vaciar'}
        assert all(f['id_contenedor_destino'].startswith('VC') for f in filas)
        cur.execute("SELECT tipo, valor, estado FROM vlm_comandos WHERE id_equipo = %s ORDER BY id", (fila_equipo['id'],))
        assert [(c['tipo'], c['valor'], c['estado']) for c in cur.fetchall()] == [
            ('traer', 1, 'hecho'), ('guardar', None, 'hecho'), ('traer', 2, 'hecho'), ('guardar', None, 'hecho')]
    finally:
        if controlador:
            controlador.cerrar()
            controlador.conn.close()
        servidor.detener()
        cur = wms.cursor()
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_validar_que_no_puede_guardar_deja_el_aviso(logged_client, wms, datos):
    """Si Validar no puede guardar el renglón (vaciar mezclaría lotes), queda en curso con el motivo; dejar el
    equipo vuelve al modo manual y una boca la usa un guardado por vez."""
    from datetime import datetime

    from modules import vlm_guardado_plc
    from modules.vlm_plc import leer_estado

    equipo, id_almac, _, _ = _equipo_vlm(logged_client, wms, datos, bandejas=1, compartimentos=2, capacidad=50)
    try:
        cur = wms.cursor()
        cur.execute("""INSERT INTO vlm_equipos (codigo, nombre, bocas, estaciones_boca1, indicador, protocolo, host, puerto,
                                                activo, tenant_id)
                       VALUES (%s, 'VLM', 1, '1', 'led', 'modbus_tcp', '127.0.0.1', 5020, 1, %s)""",
                    (equipo, datos['tenant']))
        wms.commit()
        cur.execute("SELECT * FROM vlm_equipos WHERE codigo = %s", (equipo,))
        fila_equipo = cur.fetchone()
        guardados = []
        for material, lote in ((datos['material_lote'], 'L-1'), (datos['material'], '')):
            id_recepcion, _ = _nueva(logged_client, datos)
            assert _item(logged_client, id_recepcion, material, lote=lote, cantidad_recibida=2)['ok']
            logged_client.post(f'/recepciones/cerrar/{id_recepcion}', data={'modo': 'vlm', 'equipo': equipo})
            _flashes(logged_client)
            wms.commit()
            cur.execute("SELECT id_guardado FROM vlm_guardados WHERE id_recepcion = %s", (id_recepcion,))
            guardados.append((id_recepcion, cur.fetchone()['id_guardado']))
        (_, g1), (_, g2) = guardados
        # Mientras tanto, en el compartimento quedó el material con otro lote en su contenedor VC
        cur.execute("SELECT id_ubicacion FROM vlm_guardados_detalle WHERE id_guardado = %s", (g1,))
        comp = cur.fetchone()['id_ubicacion']
        cur.execute("""INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, IDContenedor, StockTotal,
                                                  StockDisponible, StockEntrando, StockSaliendo, tenant_id)
                       VALUES (%s, %s, 'L-VIEJO', 'Libre Venta', %s, 3, 3, 0, 0, %s)""",
                    (comp, datos['material_lote'], f'VC{comp:08d}', datos['tenant']))
        wms.commit()
        url1, url2 = (f'/recepciones/cerrar/{r}/vlm/{g}' for r, g in guardados)
        assert logged_client.post(url1 + '/equipo', json={'accion': 'iniciar', 'modo': 'vaciar'}).get_json()['ok']
        ocupada = logged_client.post(url2 + '/equipo', json={'accion': 'iniciar', 'modo': 'caja'}).get_json()
        assert ocupada['ok'] is False and 'la está usando el guardado' in ocupada['msg']

        registros = [0] * 23
        registros[21] = registros[13] = 1                    # boca 1 en modo PC con la bandeja 1 en la estación 1
        estado = leer_estado(registros, fila_equipo)
        with wms.cursor() as c:
            assert vlm_guardado_plc.coordinar(c, wms, fila_equipo, estado, {1: 1}, [], datetime.now()) == {}   # sin LED
            vlm_guardado_plc.coordinar(c, wms, fila_equipo, estado, {1: 1}, [1], datetime.now())
        wms.commit()
        cur.execute("SELECT id_detalle_en_curso, aviso FROM vlm_guardados WHERE id_guardado = %s", (g1,))
        g = cur.fetchone()
        assert g['id_detalle_en_curso'] and 'ya tiene este material con el lote L-VIEJO' in g['aviso']
        assert 'L-VIEJO' in logged_client.get(url1 + '/estado').get_json()['aviso']
        # A mano, con la caja entera, sí se guarda; el guardado queda confirmado
        r = logged_client.post(url1 + '/guardar', json={'id_detalle': g['id_detalle_en_curso'], 'modo': 'caja'}).get_json()
        assert r['ok'] and r['pendientes'] == 0
        # Liberada la boca, el otro guardado la puede usar y después dejarla
        assert logged_client.post(url2 + '/equipo', json={'accion': 'iniciar', 'modo': 'caja'}).get_json()['ok']
        assert logged_client.post(url2 + '/equipo', json={'accion': 'dejar'}).get_json()['ok']
        wms.commit()
        cur.execute("SELECT boca FROM vlm_guardados WHERE id_guardado = %s", (g2,))
        assert cur.fetchone()['boca'] is None
        assert 'Usar el equipo' in logged_client.get(url2).get_data(as_text=True)
    finally:
        cur = wms.cursor()
        cur.execute("DELETE FROM stockcontable WHERE Ubicacion IN (SELECT id FROM ubicaciones WHERE pasillo = %s)", (equipo,))
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_un_vlm_sin_lugar_no_cierra_la_recepcion(logged_client, wms, datos):
    equipo, id_almac, _, _ = _equipo_vlm(logged_client, wms, datos, bandejas=1, compartimentos=1, capacidad=5)
    try:
        id_recepcion, _ = _nueva(logged_client, datos)
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=6)['ok']
        logged_client.post(f'/recepciones/cerrar/{id_recepcion}', data={'modo': 'vlm', 'equipo': equipo})
        assert any('no tiene un compartimento libre con lugar' in m for m in _flashes(logged_client))
        assert _recepcion(wms, id_recepcion)['estado'] == 'Abierta'
        wms.commit()
        cur = wms.cursor()
        cur.execute("SELECT COUNT(*) AS n FROM vlm_guardados WHERE id_recepcion = %s", (id_recepcion,))
        assert cur.fetchone()['n'] == 0
    finally:
        cur = wms.cursor()
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()

def _equipo_config(wms, codigo):
    wms.commit()
    cur = wms.cursor()
    cur.execute("SELECT * FROM vlm_equipos WHERE codigo = %s", (codigo,))
    return cur.fetchone()


@requires_db
def test_configurar_un_vlm_desde_el_menu(logged_client, wms, datos):
    """VLM / Carruseles: lista el equipo sin configurar, guarda bocas, estaciones y la conexión Modbus, valida y lo inactiva."""
    equipo, id_almac, _, _ = _equipo_vlm(logged_client, wms, datos, bandejas=2, compartimentos=2)
    try:
        assert '/vlm' in logged_client.get('/').get_data(as_text=True)          # está en el menú
        html = logged_client.get('/vlm').get_data(as_text=True)
        assert equipo in html and 'Sin configurar' in html and '2 bandeja(s) · 4 compartimento(s), 4 libre(s)' in html

        form = {'codigo': equipo.lower(), 'nombre': 'VLM de la planta', 'tipo': 'VLM', 'marca': 'Marca X',
                'bocas': 2, 'estaciones_b1': ['2', '1'], 'estaciones_b2': ['3'],
                'indicador': 'led', 'indicador_max': '32', 'activo': '1', 'protocolo': 'modbus_tcp',
                'host': '192.168.1.50', 'puerto': '', 'unit_id': 3}
        logged_client.post('/vlm/guardar', data=form)
        assert _flashes(logged_client) == [f'Equipo {equipo} guardado.']
        fila = _equipo_config(wms, equipo)
        assert (fila['nombre'], fila['bocas'], fila['estaciones_boca1'], fila['estaciones_boca2'], fila['host'],
                fila['puerto'], fila['unit_id'], fila['timeout_ms'], fila['intervalo_ms']) == (
            'VLM de la planta', 2, '1,2', '3', '192.168.1.50', 502, 3, 3000, 500)
        assert 'VLM de la planta' in logged_client.get('/vlm').get_data(as_text=True)

        # Validaciones
        for cambio, error in (({'host': ''}, 'IP o nombre del PLC: es obligatorio'),
                              ({'host': 'plc; rm'}, 'solo letras, números'),
                              ({'estaciones_b2': ['2']}, 'está repetida'),
                              ({'estaciones_b2': [], 'estaciones_b2_enviado': '1'}, 'Boca 2: indicá al menos una estación'),
                              ({'estaciones_b1': ['5']}, 'entre 1 y 4'),
                              ({'bocas': '3'}, 'entre 1 y 2'),
                              ({'indicador_max': '0'}, 'entre 1 y 9999'),
                              ({'protocolo': 'modbus_rtu'}, 'Conexión')):
            logged_client.post('/vlm/guardar', data={**form, 'id': fila['id'], **cambio})
            assert any(error in m for m in _flashes(logged_client)), cambio
        # Las cuatro estaciones en una sola boca
        logged_client.post('/vlm/guardar', data={**form, 'id': fila['id'], 'bocas': 1, 'estaciones_b1': ['4', '3', '2', '1']})
        assert _flashes(logged_client) == [f'Equipo {equipo} guardado.']
        assert _equipo_config(wms, equipo)['estaciones_boca1'] == '1,2,3,4'
        assert 'Boca 1: estaciones 1, 2, 3 y 4' in logged_client.get('/vlm').get_data(as_text=True)
        logged_client.post('/vlm/guardar', data={**form, 'id': fila['id']})
        _flashes(logged_client)
        # Con compartimentos no se cambia el código
        logged_client.post('/vlm/guardar', data={**form, 'id': fila['id'], 'codigo': equipo + 'X'})
        assert any('No se puede cambiar el código' in m for m in _flashes(logged_client))

        # El cierre lo ofrece con su nombre; inactivo no se ofrece ni recibe
        id_recepcion, _ = _nueva(logged_client, datos)
        assert _item(logged_client, id_recepcion, datos['material'], cantidad_recibida=1)['ok']
        assert f'{equipo} (VLM de la planta)' in logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
        logged_client.post('/vlm/guardar', data={**form, 'id': fila['id'], 'activo': '0'})
        assert _flashes(logged_client) == [f'Equipo {equipo} guardado.',
                                           f'{equipo} quedó inactivo: no se ofrece al cerrar recepciones.']
        assert f'value="{equipo}"' not in logged_client.get(f'/recepciones/ver/{id_recepcion}').get_data(as_text=True)
        logged_client.post(f'/recepciones/cerrar/{id_recepcion}', data={'modo': 'vlm', 'equipo': equipo})
        assert any('está inactivo' in m for m in _flashes(logged_client))
        assert _recepcion(wms, id_recepcion)['estado'] == 'Abierta'
    finally:
        cur = wms.cursor()
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_equipo_nuevo_probar_conexion_generar_y_eliminar(logged_client, wms, datos):
    codigo = _codigo()
    logged_client.post('/vlm/guardar', data={'codigo': codigo, 'nombre': 'Carrusel 1', 'tipo': 'Carrusel'})
    fila = _equipo_config(wms, codigo)
    assert (fila['protocolo'], fila['host'], fila['activo']) == ('manual', None, 1)
    _flashes(logged_client)
    r = logged_client.post(f'/vlm/probar/{fila["id"]}').get_json()
    assert not r['ok'] and 'manual' in r['msg']

    # Sin el controlador corriendo, Probar conexión lee los registros del PLC (acá, el simulador)
    servidor = ServidorSimulado(SimuladorPLC({1: [1]}))
    puerto = servidor.iniciar()
    try:
        logged_client.post('/vlm/guardar', data={'id': fila['id'], 'codigo': codigo, 'nombre': 'Carrusel 1',
                                                 'protocolo': 'modbus_tcp', 'host': '127.0.0.1', 'puerto': puerto,
                                                 'estaciones_b1': '1', 'timeout_ms': '500'})
        r = logged_client.post(f'/vlm/probar/{fila["id"]}').get_json()
        assert r['ok'] and f'127.0.0.1:{puerto} respondió: equipo en reposo (boca 1: modo PC)' in r['msg'], r
    finally:
        servidor.detener()
    r = logged_client.post(f'/vlm/probar/{fila["id"]}').get_json()
    assert not r['ok']

    # Generar desde la pantalla vuelve a ella
    cur = wms.cursor()
    cur.execute("INSERT INTO tipos_almacenamiento (codigo, nombre, automatizado, activo, tenant_id) "
                "VALUES (%s, 'Carrusel de prueba', 1, 1, %s)", (_codigo(), datos['tenant']))
    id_almac = cur.lastrowid
    cur.execute("SELECT tipoubicacion FROM ubicaciones WHERE id = %s", (datos['destino'],))
    tipo = cur.fetchone()['tipoubicacion']
    wms.commit()
    try:
        r = logged_client.post('/ubicaciones/generar', data={
            'equipo': codigo, 'bandejas': 1, 'compartimentos': 1, 'id_tipo_almacenamiento': id_almac,
            'id_tipoubicacion': tipo, 'volver': 'vlm'})
        assert r.headers['Location'].endswith('/vlm')
        _flashes(logged_client)
        cur.execute("DELETE FROM ubicaciones WHERE pasillo = %s", (codigo,))
        wms.commit()
        # Sin compartimentos se elimina
        logged_client.post(f'/vlm/eliminar/{fila["id"]}')
        assert _flashes(logged_client) == [f'Equipo {codigo} eliminado.']
        assert _equipo_config(wms, codigo) is None
    finally:
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()


@requires_db
def test_eliminar_un_vlm_con_sus_compartimentos(logged_client, wms, datos):
    """Eliminar el equipo borra sus compartimentos; con stock no se puede; los que tienen historial quedan inactivos."""
    equipo, id_almac, tipo, _ = _equipo_vlm(logged_client, wms, datos, bandejas=2, compartimentos=2)
    cur = wms.cursor()
    try:
        logged_client.post('/vlm/guardar', data={'codigo': equipo, 'nombre': 'VLM a eliminar'})
        id_equipo = _equipo_config(wms, equipo)['id']
        _flashes(logged_client)
        cur.execute("SELECT id, codigo FROM ubicaciones WHERE pasillo = %s ORDER BY codigo", (equipo,))
        comp = [f['id'] for f in cur.fetchall()]
        assert len(comp) == 4
        # El primero figura en un movimiento; el segundo tiene stock
        cur.execute("INSERT INTO stock_movimientos (fecha, id_material, id_ubicacion, cantidad, accion, tenant_id) "
                    "VALUES (NOW(), %s, %s, 1, 'AJUSTE', %s)", (datos['material'], comp[0], datos['tenant']))
        cur.execute("INSERT INTO stockcontable (Ubicacion, Material, StockTotal, StockDisponible, IDContenedor, tenant_id) "
                    "VALUES (%s, %s, 3, 3, %s, %s)", (comp[1], datos['material'], _codigo()[:10], datos['tenant']))
        wms.commit()

        html = logged_client.get('/vlm').get_data(as_text=True)
        assert f"confirmarEliminar(&#34;{equipo}&#34;, 4)" in html or f'confirmarEliminar("{equipo}", 4)' in html
        logged_client.post(f'/vlm/eliminar/{id_equipo}')
        assert _flashes(logged_client) == [f'No se puede eliminar {equipo}: hay stock en 1 compartimento.']
        assert _equipo_config(wms, equipo) is not None

        cur.execute("UPDATE stockcontable SET StockTotal = 0, StockDisponible = 0 WHERE Ubicacion = %s", (comp[1],))
        wms.commit()
        logged_client.post(f'/vlm/eliminar/{id_equipo}')
        assert _flashes(logged_client) == [f'Equipo {equipo} eliminado: se borraron 3 compartimento(s) y '
                                           '1 compartimento(s) con historial quedaron inactivos.']
        assert _equipo_config(wms, equipo) is None
        cur.execute("SELECT id, activo FROM ubicaciones WHERE pasillo = %s", (equipo,))
        assert [(f['id'], f['activo']) for f in cur.fetchall()] == [(comp[0], 0)]
        cur.execute("SELECT COUNT(*) AS n FROM stockcontable WHERE Ubicacion = %s", (comp[1],))
        assert cur.fetchone()['n'] == 0
        assert equipo not in logged_client.get('/vlm').get_data(as_text=True)

        # Generarlo de nuevo reactiva el inactivo; sin configurar se elimina por código
        logged_client.post('/ubicaciones/generar', data={
            'equipo': equipo, 'bandejas': 2, 'compartimentos': 2, 'id_tipo_almacenamiento': id_almac,
            'id_tipoubicacion': tipo})
        assert _flashes(logged_client) == [f'{equipo}: 4 compartimento(s) creado(s).']
        wms.commit()
        cur.execute("SELECT COUNT(*) AS n FROM ubicaciones WHERE pasillo = %s AND activo = 1", (equipo,))
        assert cur.fetchone()['n'] == 4
        logged_client.post(f'/vlm/eliminar/codigo/{equipo}')
        assert _flashes(logged_client) == [f'Equipo {equipo} eliminado: se borraron 3 compartimento(s) y '
                                           '1 compartimento(s) con historial quedaron inactivos.']
        logged_client.post('/vlm/eliminar/codigo/NOEXISTE')
        assert _flashes(logged_client) == ['Equipo no encontrado.']
    finally:
        wms.commit()
        cur.execute("DELETE FROM stock_movimientos WHERE id_material = %s", (datos['material'],))
        cur.execute("DELETE FROM stockcontable WHERE Material = %s", (datos['material'],))
        cur.execute("DELETE FROM ubicaciones WHERE pasillo = %s", (equipo,))
        cur.execute("DELETE FROM vlm_equipos WHERE codigo = %s", (equipo,))
        cur.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id_almac,))
        wms.commit()
