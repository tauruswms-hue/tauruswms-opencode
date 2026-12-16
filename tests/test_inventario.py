"""Inventario: alta, conteo, cierre y ajuste de stock con las diferencias."""

import re
import uuid

import pytest

from tests.conftest import requires_db

PREFIJO = 'ZZI'   # los códigos de prueba empiezan así, para poder limpiarlos


def _codigo():
    return PREFIJO + uuid.uuid4().hex[:7].upper()


@pytest.fixture
def wms(usuario_wms):
    """Conexión al WMS; al terminar borra lo que los tests hayan creado."""
    from modules.db_config import get_db_connection
    conn = get_db_connection()
    creados = {'inventarios': []}
    yield conn, creados
    conn.commit()
    cur = conn.cursor()
    patron = PREFIJO + '%'
    for id_inv in creados['inventarios']:
        cur.execute("DELETE FROM inventarios_detalle WHERE id_inventario = %s", (id_inv,))
        cur.execute("DELETE FROM inventarios_cabecera WHERE id = %s", (id_inv,))
    cur.execute("DELETE FROM stock_movimientos WHERE id_contenedor LIKE %s", (patron,))
    cur.execute("DELETE FROM stockcontable WHERE IDContenedor LIKE %s", (patron,))
    cur.execute("DELETE FROM materiales WHERE codigo LIKE %s", (patron,))
    cur.execute("DELETE FROM ubicaciones WHERE codigo LIKE %s", (patron,))
    cur.execute("DELETE FROM tipoubicacion WHERE descripcion LIKE %s", (patron,))
    conn.commit()
    conn.close()


@pytest.fixture
def datos(wms, usuario_wms):
    """Una ubicación con tres contenedores del mismo material: 10, 20 y 30 unidades."""
    conn, _ = wms
    tenant = usuario_wms['tenant_id']
    cur = conn.cursor()
    nombre = _codigo()
    cur.execute("INSERT INTO tipoubicacion (descripcion, soporte_picking, tenant_id) VALUES (%s, 1, %s)", (nombre, tenant))
    tipo = cur.lastrowid
    ubicacion = _codigo()
    cur.execute("""INSERT INTO ubicaciones (codigo, tipoubicacion, capacidad_maxima, ocupado, orden_picking, activo, tenant_id)
                   VALUES (%s, %s, 0, 0, 0, 1, %s)""", (ubicacion, tipo, tenant))
    id_ubicacion = cur.lastrowid
    material = _codigo()
    cur.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES (%s, 'Material de prueba', 1, %s)",
                (material, tenant))
    id_material = cur.lastrowid
    contenedores = {}
    for clave, cantidad in (('a', 10), ('b', 20), ('c', 30)):
        contenedores[clave] = _codigo()[:10]
        cur.execute("""INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, StockTotal, StockDisponible,
                                                  IDContenedor, tenant_id)
                       VALUES (%s, %s, 'UNICO', 'Libre Venta', %s, %s, %s, %s)""",
                    (id_ubicacion, id_material, cantidad, cantidad, contenedores[clave], tenant))
    conn.commit()
    return {'ubicacion': id_ubicacion, 'material': id_material, 'cont': contenedores, 'tenant': tenant}


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', []) if not m.startswith('Bienvenido')]
        s['_flashes'] = []
    return mensajes


def _crear(client, wms, datos):
    conn, creados = wms
    r = client.post('/inventario/crear', data={'modo': 'ubicaciones', 'id_ubicaciones': [datos['ubicacion']],
                                               'descripcion': 'Prueba'})
    m = re.search(r'/inventario/ver/(\d+)', r.headers.get('Location', ''))
    assert m, _flashes(client)
    id_inv = int(m.group(1))
    creados['inventarios'].append(id_inv)
    _flashes(client)
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT id, id_contenedor FROM inventarios_detalle WHERE id_inventario = %s", (id_inv,))
    lineas = {r['id_contenedor']: r['id'] for r in cur.fetchall()}
    return id_inv, {clave: lineas[cont] for clave, cont in datos['cont'].items()}


def _contar(client, id_linea, cantidad):
    return client.post(f'/inventario/linea/{id_linea}/contar', json={'cantidad': cantidad})


def _stock(conn, datos):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT IDContenedor, StockTotal, StockDisponible FROM stockcontable WHERE Material = %s",
                (datos['material'],))
    inverso = {v: k for k, v in datos['cont'].items()}
    return {inverso[r['IDContenedor']]: (float(r['StockTotal']), float(r['StockDisponible'])) for r in cur.fetchall()}


def _inventario(conn, id_inv):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventarios_cabecera WHERE id = %s", (id_inv,))
    cab = cur.fetchone()
    cur.execute("SELECT id_contenedor, ajuste, resultado_ajuste FROM inventarios_detalle WHERE id_inventario = %s",
                (id_inv,))
    return cab, {r['id_contenedor']: r for r in cur.fetchall()}


@requires_db
def test_cerrar_no_toca_el_stock_y_ajustar_aplica_las_diferencias(logged_client, wms, datos, usuario_wms):
    conn, _ = wms
    id_inv, lineas = _crear(logged_client, wms, datos)
    assert _contar(logged_client, lineas['a'], 7).get_json()['diferencia'] == -3       # faltan 3
    assert _contar(logged_client, lineas['b'], 0).get_json()['ok']                      # no estaba
    # 'c' queda sin contar

    logged_client.post(f'/inventario/{id_inv}/cerrar')
    assert 'conteo quedó congelado' in _flashes(logged_client)[0]
    assert _stock(conn, datos) == {'a': (10, 10), 'b': (20, 20), 'c': (30, 30)}         # cerrar no ajusta
    r = _contar(logged_client, lineas['a'], 8)
    assert r.status_code == 400 and r.get_json()['error'] == 'El inventario está cerrado'

    pagina = logged_client.get(f'/inventario/ver/{id_inv}').get_data(as_text=True)
    assert 'Ajustar stock' in pagina

    logged_client.post(f'/inventario/{id_inv}/ajustar', data={'password_admin': 'otra-clave'})
    assert _flashes(logged_client) == ['Contraseña incorrecta.']
    assert _inventario(conn, id_inv)[0]['estado'] == 'Cerrado'

    logged_client.post(f'/inventario/{id_inv}/ajustar', data={'password_admin': usuario_wms['password']})
    assert _flashes(logged_client) == ['Stock ajustado: 2 línea(s) con diferencia aplicada.']
    # 'a' baja a 7, la posición de 'b' (contada en 0) desaparece, 'c' no se tocó
    assert _stock(conn, datos) == {'a': (7, 7), 'c': (30, 30)}
    cab, det = _inventario(conn, id_inv)
    assert cab['estado'] == 'Ajustado' and cab['usuario_ajuste'] and cab['fecha_ajuste']
    assert float(det[datos['cont']['a']]['ajuste']) == -3
    assert det[datos['cont']['b']]['resultado_ajuste'] == 'Ajustada: -20.'
    assert det[datos['cont']['c']]['ajuste'] is None
    assert det[datos['cont']['c']]['resultado_ajuste'] == 'No contada: no se ajustó.'

    cur = conn.cursor()
    cur.execute("""SELECT id_contenedor, cantidad, modulo FROM stock_movimientos
                   WHERE id_material = %s AND accion = 'AJUSTE_INVENTARIO' ORDER BY id""", (datos['material'],))
    assert sorted((r['id_contenedor'], float(r['cantidad']), r['modulo']) for r in cur.fetchall()) == sorted([
        (datos['cont']['a'], -3.0, 'inventario'), (datos['cont']['b'], -20.0, 'inventario')])

    # un segundo envío no vuelve a ajustar
    logged_client.post(f'/inventario/{id_inv}/ajustar', data={'password_admin': usuario_wms['password']})
    assert 'Solo se puede ajustar' in _flashes(logged_client)[0]
    assert _stock(conn, datos) == {'a': (7, 7), 'c': (30, 30)}
    assert 'Resultado' in logged_client.get(f'/inventario/ver/{id_inv}').get_data(as_text=True)


@requires_db
def test_la_linea_cuyo_stock_cambio_no_se_ajusta(logged_client, wms, datos, usuario_wms):
    conn, _ = wms
    id_inv, lineas = _crear(logged_client, wms, datos)
    _contar(logged_client, lineas['a'], 12)
    _contar(logged_client, lineas['b'], 25)
    logged_client.post(f'/inventario/{id_inv}/cerrar')
    _flashes(logged_client)
    # después de crear el inventario, a 'a' le entraron 5 y 'b' quedó reservado por una OMC
    cur = conn.cursor()
    cur.execute("UPDATE stockcontable SET StockTotal = 15, StockDisponible = 15 WHERE IDContenedor = %s",
                (datos['cont']['a'],))
    cur.execute("UPDATE stockcontable SET StockDisponible = 0, StockSaliendo = 20 WHERE IDContenedor = %s",
                (datos['cont']['b'],))
    conn.commit()

    logged_client.post(f'/inventario/{id_inv}/ajustar', data={'password_admin': usuario_wms['password']})
    mensajes = _flashes(logged_client)
    assert mensajes[0] == 'Stock ajustado: 0 línea(s) con diferencia aplicada.'
    assert '2 línea(s) con diferencia no se ajustaron' in mensajes[1]
    assert _stock(conn, datos) == {'a': (15, 15), 'b': (20, 0), 'c': (30, 30)}
    _, det = _inventario(conn, id_inv)
    assert det[datos['cont']['a']]['resultado_ajuste'] == (
        'No se ajustó: el stock cambió desde que se creó el inventario (era 10, ahora 15). Recontar.')
    assert det[datos['cont']['b']]['resultado_ajuste'] == 'No se ajustó: el contenedor tiene una OMC en curso. Recontar.'


@requires_db
def test_solo_un_administrador_ajusta(logged_client, wms, datos, usuario_wms):
    conn, _ = wms
    id_inv, lineas = _crear(logged_client, wms, datos)
    _contar(logged_client, lineas['a'], 1)
    logged_client.post(f'/inventario/{id_inv}/cerrar')
    _flashes(logged_client)
    with logged_client.session_transaction() as s:
        s['rol'] = 'OPERADOR'
    pagina = logged_client.get(f'/inventario/ver/{id_inv}').get_data(as_text=True)
    assert 'Un administrador tiene que revisar' in pagina and 'id="modalAjustar"' not in pagina
    logged_client.post(f'/inventario/{id_inv}/ajustar', data={'password_admin': usuario_wms['password']})
    assert _flashes(logged_client) == ['Solo un administrador puede ajustar el stock.']
    assert _stock(conn, datos)['a'] == (10, 10)


@requires_db
def test_anular_y_cerrar_solo_desde_abierto(logged_client, wms, datos):
    conn, _ = wms
    id_inv, _ = _crear(logged_client, wms, datos)
    logged_client.post(f'/inventario/{id_inv}/anular')
    assert _flashes(logged_client) == ['Inventario anulado.']
    logged_client.post(f'/inventario/{id_inv}/cerrar')
    assert _flashes(logged_client) == ['El inventario no existe o ya está cerrado.']
    logged_client.post(f'/inventario/{id_inv}/anular')
    assert _flashes(logged_client) == ['Solo se pueden anular inventarios en estado Abierto.']
    assert _inventario(conn, id_inv)[0]['estado'] == 'Anulado'


@requires_db
def test_el_listado_trae_el_rango_y_los_no_terminados(logged_client, wms, datos):
    """Fuera del rango de fechas solo aparecen los inventarios que siguen abiertos o sin ajustar."""
    conn, _ = wms
    viejo_abierto, _ = _crear(logged_client, wms, datos)
    viejo_anulado, _ = _crear(logged_client, wms, datos)
    nuevo_anulado, _ = _crear(logged_client, wms, datos)
    cur = conn.cursor()
    cur.execute("UPDATE inventarios_cabecera SET fecha_creacion = '2020-03-10 10:00:00' WHERE id IN (%s, %s)",
                (viejo_abierto, viejo_anulado))
    cur.execute("UPDATE inventarios_cabecera SET estado = 'Anulado' WHERE id IN (%s, %s)",
                (viejo_anulado, nuevo_anulado))
    conn.commit()
    numeros = {}
    cur.execute("SELECT id, numero FROM inventarios_cabecera WHERE id IN (%s, %s, %s)",
                (viejo_abierto, viejo_anulado, nuevo_anulado))
    for r in cur.fetchall():
        numeros[r['id']] = r['numero']

    pagina = logged_client.get('/inventario').get_data(as_text=True)
    assert f'>{numeros[viejo_abierto]}<' in pagina          # viejo pero abierto
    assert f'>{numeros[nuevo_anulado]}<' in pagina          # terminado, dentro del rango
    assert f'>{numeros[viejo_anulado]}<' not in pagina      # terminado y fuera del rango
    assert 'más los abiertos y los cerrados sin ajustar' in pagina

    pagina = logged_client.get('/inventario?desde=2020-03-01&hasta=2020-03-31').get_data(as_text=True)
    assert f'>{numeros[viejo_anulado]}<' in pagina and f'>{numeros[nuevo_anulado]}<' not in pagina
    assert 'value="2020-03-01"' in pagina and 'Del 01/03/2020 al 31/03/2020' in pagina
