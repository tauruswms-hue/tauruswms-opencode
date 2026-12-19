"""Test de integración del módulo móvil (Fase 5.1).

Flujo HTTP móvil: login ADMIN -> /movil (hub) -> crear recepción -> detalle ->
buscar por código -> agregar ítem -> cerrar (genera OMC) -> picking ->
confirmar OMC (stock disponible). Requiere MySQL. Crea y limpia los datos.
"""

import re
import uuid

import pytest
from conftest import DB_OK, requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection


@pytest.fixture(scope='module')
def usuario_admin_movil():
    """Usuario ADMIN temporal en taurus_admin (rol ADMIN = acceso total)."""
    if not DB_OK:
        pytest.skip('MySQL no disponible')
    username = 'testmovil' + uuid.uuid4().hex[:8]
    conn = _get_admin_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tenants WHERE activo = 1 ORDER BY id LIMIT 1")
        tid = cur.fetchone()['id']
        cur.execute("""
            INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo)
            VALUES (%s, %s, %s, 'ADMIN', %s, 1)
        """, (username, generate_password_hash('Test@2024!'), 'Test movil', tid))
        conn.commit()
        yield {'username': username, 'password': 'Test@2024!', 'tenant_id': tid}
    finally:
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE username = %s", (username,))
        conn.commit()
        conn.close()


@pytest.fixture
def datos_movil(usuario_admin_movil):
    """Material, proveedor, tipo de ubicación y 2 ubicaciones de prueba."""
    conn = get_db_connection()
    sufijo = uuid.uuid4().hex[:8]
    datos = {'sufijo': sufijo}
    try:
        cur = conn.cursor()
        tid = usuario_admin_movil['tenant_id']

        cur.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, 'R', %s)",
                    ('TEST-TIPO-MOVIL-' + sufijo, tid))
        datos['id_tipo'] = cur.lastrowid

        # El destino del traslado tiene que ser una ubicación de almacenamiento
        cur.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, NULL, %s)",
                    ('TEST-TIPO-MOVIL-ALM-' + sufijo, tid))
        datos['id_tipo_alm'] = cur.lastrowid

        cur.execute("""
            INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, ('TEST-MOVIL-RECEP-' + sufijo, 'Recepcion movil', datos['id_tipo'], tid))
        datos['id_ubic_recep'] = cur.lastrowid

        cur.execute("""
            INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, ('TEST-MOVIL-DEST-' + sufijo, 'Destino movil', datos['id_tipo_alm'], tid))
        datos['id_ubic_dest'] = cur.lastrowid

        cur.execute("""
            INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id)
            VALUES (%s, %s, 1, %s)
        """, ('TEST-MOVIL-PROV-' + sufijo, 'Proveedor movil', tid))
        datos['id_proveedor'] = cur.lastrowid

        cur.execute("""
            INSERT INTO materiales (codigo, codigo_barras, nombre, trazabilidad,
                                    metodo_picking, activo, tenant_id)
            VALUES (%s, %s, %s, 'lote', 'fifo', 1, %s)
        """, ('TEST-MOVIL-MAT-' + sufijo, '890000000000' + sufijo[-4:],
              'Material movil', tid))
        datos['id_material'] = cur.lastrowid
        datos['barcode'] = '890000000000' + sufijo[-4:]

        cur.execute("""
            INSERT INTO material_proveedor (id_material, id_proveedor, codigo_referencia_prov, es_habitual, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, (datos['id_material'], datos['id_proveedor'],
              'REF-' + sufijo, tid))

        datos['tenant_id'] = tid
        conn.commit()
        yield datos
    finally:
        cur = conn.cursor()
        tid = datos.get('tenant_id')
        if datos.get('id_material'):
            cur.execute("DELETE FROM material_proveedor WHERE id_material = %s", (datos['id_material'],))
            cur.execute("DELETE FROM materiales WHERE id = %s", (datos['id_material'],))
        if datos.get('id_proveedor'):
            cur.execute("DELETE FROM proveedores WHERE id = %s", (datos['id_proveedor'],))
        for k in ('id_ubic_recep', 'id_ubic_dest'):
            if datos.get(k):
                cur.execute("DELETE FROM ubicaciones WHERE id = %s", (datos[k],))
        if datos.get('id_tipo'):
            cur.execute("DELETE FROM tipoubicacion WHERE id = %s", (datos['id_tipo'],))
        if datos.get('id_tipo_alm'):
            cur.execute("DELETE FROM tipoubicacion WHERE id = %s", (datos['id_tipo_alm'],))
        conn.commit()
        conn.close()


def _crear_recepcion_movil(client, datos):
    resp = client.post('/movil/recepcion/guardar', data={
        'id_proveedor': datos['id_proveedor'],
        'id_ubicacion_recep': datos['id_ubic_recep'],
        'observaciones': 'test movil',
    }, follow_redirects=True)
    assert resp.status_code == 200
    for h in resp.history:
        mm = re.search(r'/movil/recepcion/(\d+)$', h.headers.get('Location', ''))
        if mm:
            return int(mm.group(1))
    raise AssertionError('No se encontro id_recepcion en la redireccion')


@requires_db
def test_movil_hub_y_recepcion(client, usuario_admin_movil, datos_movil):
    resp = client.post('/login', data={
        'username': usuario_admin_movil['username'],
        'password': usuario_admin_movil['password'],
    })
    assert resp.status_code in (302, 200)

    # Hub
    resp = client.get('/movil')
    assert resp.status_code == 200

    # Lista de recepciones
    resp = client.get('/movil/recepcion')
    assert resp.status_code == 200

    # Crear recepción desde el módulo móvil
    id_recepcion = _crear_recepcion_movil(client, datos_movil)

    try:
        # Detalle
        resp = client.get(f'/movil/recepcion/{id_recepcion}')
        assert resp.status_code == 200

        # Búsqueda por código de barras (código del material)
        resp = client.get(
            f'/movil/recepcion/{id_recepcion}/buscar',
            query_string={'barcode': datos_movil['barcode']},
        )
        assert resp.status_code == 200
        mat = resp.get_json()
        assert mat and mat.get('id') == datos_movil['id_material'] and mat['trazabilidad'] == 'lote'

        # Mismas reglas que la ficha: un material por lote exige el vencimiento (antes el móvil no validaba)
        resp = client.post(f'/movil/recepcion/{id_recepcion}/agregar', json={
            'id_material': datos_movil['id_material'], 'lote': 'LOTE-MOVIL', 'cantidad': 50})
        assert resp.get_json()['ok'] is False and 'fecha de vencimiento' in resp.get_json()['msg']

        # Agregar ítem
        resp = client.post(f'/movil/recepcion/{id_recepcion}/agregar', json={
            'id_material': datos_movil['id_material'],
            'lote': 'LOTE-MOVIL', 'fecha_vencimiento': '2030-12-31',
            'cantidad': 50,
            'tipo_stock': 'Libre Venta',
        })
        assert resp.get_json()['ok'] is True
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:       # la cantidad esperada por ahora no se carga: queda en 0
                cur.execute("SELECT cantidad_esperada, cantidad_recibida FROM recepciones_detalle WHERE id_recepcion = %s",
                            (id_recepcion,))
                assert [(float(r['cantidad_esperada']), float(r['cantidad_recibida'])) for r in cur.fetchall()] == [(0, 50)]
        finally:
            conn.close()

        # Inventario móvil
        resp = client.get('/movil/inventario')
        assert resp.status_code == 200
        resp = client.get('/movil/inventario/buscar', query_string={'q': datos_movil['barcode']})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['ok'] is True and data['material']['id'] == datos_movil['id_material']

        # Cerrar recepción -> OMC
        resp = client.post(f'/movil/recepcion/{id_recepcion}/cerrar', data={
            'id_ubicacion_destino': datos_movil['id_ubic_dest'],
        }, follow_redirects=True)
        assert resp.status_code == 200

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT id_omc FROM omc WHERE id_recepcion = %s AND tenant_id = %s",
                        (id_recepcion, datos_movil['tenant_id']))
            omc = cur.fetchone()
            assert omc, 'No se genero OMC al cerrar desde movil'
            id_omc = omc['id_omc']

            # Picking: lista y detalle
            resp = client.get('/movil/picking')
            assert resp.status_code == 200
            resp = client.get(f'/movil/picking/{id_omc}')
            assert resp.status_code == 200

            # Confirmar OMC con contraseña incorrecta -> sigue Pendiente
            resp = client.post(f'/movil/picking/{id_omc}/confirmar', data={
                'password_admin': 'password-incorrecta',
            }, follow_redirects=True)
            assert resp.status_code == 200
            cur.execute("SELECT estado FROM omc WHERE id_omc = %s", (id_omc,))
            assert cur.fetchone()['estado'].upper() == 'PENDIENTE'

            # Confirmar OMC con la contraseña correcta
            resp = client.post(f'/movil/picking/{id_omc}/confirmar', data={
                'password_admin': usuario_admin_movil['password'],
            }, follow_redirects=True)
            assert resp.status_code == 200
            conn.commit()
            cur.execute("SELECT estado FROM omc WHERE id_omc = %s", (id_omc,))
            assert cur.fetchone()['estado'].upper() == 'CONFIRMADA'

            # Stock disponible en destino
            cur.execute("""
                SELECT StockDisponible, StockEntrando FROM stockcontable
                WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s
            """, (datos_movil['id_ubic_dest'], datos_movil['id_material'],
                  datos_movil['tenant_id']))
            fila = cur.fetchone()
            assert fila, 'No hay stock en destino tras confirmar OMC movil'
            assert fila['StockDisponible'] == 50
            assert fila['StockEntrando'] == 0
        finally:
            cur.close()
            conn.close()
    finally:
        conn = get_db_connection()
        cur = conn.cursor()
        tid = datos_movil['tenant_id']
        cur.execute("DELETE FROM stockcontable WHERE Material = %s AND tenant_id = %s",
                    (datos_movil['id_material'], tid))
        cur.execute("SELECT id_omc FROM omc WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        for omc in cur.fetchall():
            cur.execute("DELETE FROM omc_contenedores WHERE id_omc = %s", (omc['id_omc'],))
        cur.execute("DELETE FROM omc WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        conn.commit()
        cur.close()
        conn.close()


@requires_db
def test_movil_cerrar_dejando_el_material_en_recepcion(client, usuario_admin_movil, datos_movil):
    """El cierre móvil también puede dejar el material disponible en la ubicación de recepción."""
    client.post('/login', data={
        'username': usuario_admin_movil['username'],
        'password': usuario_admin_movil['password'],
    })
    id_recepcion = _crear_recepcion_movil(client, datos_movil)

    resp = client.get(f'/movil/recepcion/{id_recepcion}')
    html = resp.get_data(as_text=True)
    assert 'name="modo" value="recepcion"' in html and 'name="modo" value="almacenamiento"' in html

    client.post(f'/movil/recepcion/{id_recepcion}/agregar', json={
        'id_material': datos_movil['id_material'], 'lote': 'LOTE-RECEP', 'fecha_vencimiento': '2030-12-31', 'cantidad': 7,
        'tipo_stock': 'Libre Venta',
    })
    resp = client.post(f'/movil/recepcion/{id_recepcion}/cerrar',
                       data={'modo': 'recepcion'}, follow_redirects=True)
    assert resp.status_code == 200

    tid = datos_movil['tenant_id']
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT StockTotal, StockDisponible, StockEntrando, StockSaliendo
            FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s
        """, (datos_movil['id_ubic_recep'], datos_movil['id_material'], tid))
        fila = cur.fetchone()
        assert fila, 'No hay stock en la ubicación de recepción tras cerrar'
        valores = (fila['StockTotal'], fila['StockDisponible'], fila['StockEntrando'], fila['StockSaliendo'])
        assert valores == (7, 7, 0, 0)

        cur.execute("SELECT estado, id_ubicacion_destino FROM recepciones_cabecera WHERE id_recepcion = %s",
                    (id_recepcion,))
        rec = cur.fetchone()
        assert rec['estado'].upper() == 'CONFIRMADA'
        assert rec['id_ubicacion_destino'] == datos_movil['id_ubic_recep']

        cur.execute("SELECT COUNT(*) AS n FROM omc WHERE id_recepcion = %s", (id_recepcion,))
        assert cur.fetchone()['n'] == 0, 'Dejar el material en recepción no genera OMC'
    finally:
        cur.execute("DELETE FROM stockcontable WHERE Material = %s AND tenant_id = %s",
                    (datos_movil['id_material'], tid))
        cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s AND tenant_id = %s",
                    (id_recepcion, tid))
        conn.commit()
        cur.close()
        conn.close()


@requires_db
def test_movil_confirma_omc_con_contenedor_destino(client, usuario_admin_movil, datos_movil):
    """Una OMC que unifica en otro contenedor deja el stock Disponible en el contenedor destino."""
    tid = datos_movil['tenant_id']
    sufijo = datos_movil['sufijo']
    cont_origen, cont_destino = 'TA' + sufijo[:6], 'TB' + sufijo[:6]
    id_omc = None

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        sql_stock = """
            INSERT INTO stockcontable
                (Ubicacion, Material, Lote, TipoStock, IDContenedor,
                 StockTotal, StockDisponible, StockEntrando, StockSaliendo, tenant_id)
            VALUES (%s, %s, 'LOTE-MOVIL', 'Libre Venta', %s, 0, 0, %s, %s, %s)
        """
        cur.execute(sql_stock, (datos_movil['id_ubic_recep'], datos_movil['id_material'], cont_origen, 0, 30, tid))
        cur.execute(sql_stock, (datos_movil['id_ubic_dest'], datos_movil['id_material'], cont_destino, 30, 0, tid))
        cur.execute("""
            INSERT INTO omc (numero, id_contenedor_destino, id_ubicacion_destino, estado,
                             usuario_creacion, fecha_creacion, tenant_id)
            VALUES (%s, %s, %s, 'Pendiente', 'test', NOW(), %s)
        """, ('T' + sufijo + '-0', cont_destino, datos_movil['id_ubic_dest'], tid))
        id_omc = cur.lastrowid
        cur.execute("""
            INSERT INTO omc_contenedores (id_omc, id_contenedor, id_contenedor_destino, id_ubicacion_origen, tenant_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (id_omc, cont_origen, cont_destino, datos_movil['id_ubic_recep'], tid))
        conn.commit()

        client.post('/login', data={
            'username': usuario_admin_movil['username'],
            'password': usuario_admin_movil['password'],
        })
        resp = client.post(f'/movil/picking/{id_omc}/confirmar', data={
            'password_admin': usuario_admin_movil['password'],
        }, follow_redirects=True)
        assert resp.status_code == 200
        conn.commit()

        cur.execute("SELECT estado FROM omc WHERE id_omc = %s", (id_omc,))
        assert cur.fetchone()['estado'].upper() == 'CONFIRMADA'
        cur.execute("""
            SELECT StockDisponible, StockEntrando FROM stockcontable
            WHERE Ubicacion = %s AND IDContenedor = %s AND tenant_id = %s
        """, (datos_movil['id_ubic_dest'], cont_destino, tid))
        fila = cur.fetchone()
        assert fila['StockDisponible'] == 30
        assert fila['StockEntrando'] == 0
        cur.execute("SELECT COUNT(*) AS total FROM stockcontable WHERE IDContenedor = %s AND tenant_id = %s",
                    (cont_origen, tid))
        assert cur.fetchone()['total'] == 0
    finally:
        cur.execute("DELETE FROM stockcontable WHERE Material = %s AND tenant_id = %s",
                    (datos_movil['id_material'], tid))
        if id_omc:
            cur.execute("DELETE FROM omc_contenedores WHERE id_omc = %s", (id_omc,))
            cur.execute("DELETE FROM omc WHERE id_omc = %s", (id_omc,))
        conn.commit()
        cur.close()
        conn.close()
