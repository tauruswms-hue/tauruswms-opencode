"""Test de integración de la API REST /api/v1 (Fase 5.2).

Requiere MySQL. Genera un token Bearer por tenant (hash sha256 en
taurus_admin.tenants.api_token) y verifica autenticación, consultas y el
flujo completo de recepción -> stock -> confirmación de OMC.
"""

import re
import uuid

import pytest
from conftest import DB_OK, requires_db

from modules.api import _hash_token
from modules.db_config import _get_admin_connection, get_db_connection


@pytest.fixture(scope='module')
def tenant_api():
    """Tenant activo con un token API temporal en taurus_admin."""
    if not DB_OK:
        pytest.skip('MySQL no disponible')
    token = 'api-test-' + uuid.uuid4().hex
    conn = _get_admin_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tenants WHERE activo = 1 ORDER BY id LIMIT 1")
        tid = cur.fetchone()['id']
        cur.execute("UPDATE tenants SET api_token = %s WHERE id = %s",
                    (_hash_token(token), tid))
        conn.commit()
        yield {'tenant_id': tid, 'token': token}
    finally:
        cur = conn.cursor()
        cur.execute("UPDATE tenants SET api_token = NULL WHERE id = %s", (tid,))
        conn.commit()
        conn.close()


@pytest.fixture
def datos_api(tenant_api):
    """Material, proveedor, tipo de ubicación y 2 ubicaciones de prueba."""
    conn = get_db_connection()
    sufijo = uuid.uuid4().hex[:8]
    datos = {'sufijo': sufijo}
    try:
        cur = conn.cursor()
        tid = tenant_api['tenant_id']

        cur.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, 'R', %s)",
                    ('TEST-TIPO-API-' + sufijo, tid))
        datos['id_tipo'] = cur.lastrowid

        cur.execute("""
            INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, ('TEST-API-RECEP-' + sufijo, 'Recepcion api', datos['id_tipo'], tid))
        datos['id_ubic_recep'] = cur.lastrowid

        cur.execute("""
            INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, ('TEST-API-DEST-' + sufijo, 'Destino api', datos['id_tipo'], tid))
        datos['id_ubic_dest'] = cur.lastrowid

        cur.execute("""
            INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id)
            VALUES (%s, %s, 1, %s)
        """, ('TEST-API-PROV-' + sufijo, 'Proveedor api', tid))
        datos['id_proveedor'] = cur.lastrowid

        cur.execute("""
            INSERT INTO materiales (codigo, codigo_barras, nombre, trazabilidad,
                                    metodo_picking, activo, tenant_id)
            VALUES (%s, %s, %s, 'lote', 'fifo', 1, %s)
        """, ('TEST-API-MAT-' + sufijo, '899999999999' + sufijo[-4:],
              'Material api', tid))
        datos['id_material'] = cur.lastrowid
        datos['barcode'] = '899999999999' + sufijo[-4:]

        cur.execute("""
            INSERT INTO material_proveedor (id_material, id_proveedor, codigo_referencia_prov, es_habitual, tenant_id)
            VALUES (%s, %s, %s, 1, %s)
        """, (datos['id_material'], datos['id_proveedor'],
              'REF-API-' + sufijo, tid))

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
        conn.commit()
        conn.close()


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


@requires_db
def test_api_autenticacion(client, tenant_api):
    # Sin header -> 401
    resp = client.get('/api/v1/materiales')
    assert resp.status_code == 401

    # Token inválido -> 401
    resp = client.get('/api/v1/materiales', headers=_auth('token-invalido'))
    assert resp.status_code == 401

    # Token válido -> 200
    resp = client.get('/api/v1/materiales', headers=_auth(tenant_api['token']))
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True


@requires_db
def test_api_consultas(client, tenant_api, datos_api):
    headers = _auth(tenant_api['token'])

    resp = client.get('/api/v1/materiales', headers=headers)
    assert resp.status_code == 200
    codigos = [m['codigo'] for m in resp.get_json()['items']]
    assert datos_api['sufijo'] and any(c == 'TEST-API-MAT-' + datos_api['sufijo'] for c in codigos)

    resp = client.get('/api/v1/materiales/TEST-API-MAT-' + datos_api['sufijo'], headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()['material']['id'] == datos_api['id_material']

    # Por código de barras
    resp = client.get('/api/v1/materiales/' + datos_api['barcode'], headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()['material']['id'] == datos_api['id_material']

    # No encontrado
    resp = client.get('/api/v1/materiales/NO-EXISTE-' + datos_api['sufijo'], headers=headers)
    assert resp.status_code == 404

    resp = client.get('/api/v1/ubicaciones', headers=headers)
    assert resp.status_code == 200
    ubi_codigos = [u['codigo'] for u in resp.get_json()['items']]
    assert 'TEST-API-RECEP-' + datos_api['sufijo'] in ubi_codigos
    assert 'TEST-API-DEST-' + datos_api['sufijo'] in ubi_codigos
    # La API también informa la estructura física de la ubicación
    assert all('tipo_almacenamiento' in u and 'tipo_almacenamiento_nombre' in u
               for u in resp.get_json()['items'])

    resp = client.get('/api/v1/stock', headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True

    resp = client.get('/api/v1/recepciones', headers=headers)
    assert resp.status_code == 200
    resp = client.get('/api/v1/pedidos', headers=headers)
    assert resp.status_code == 200
    resp = client.get('/api/v1/omcs', headers=headers)
    assert resp.status_code == 200


@requires_db
def test_api_flujo_recepcion_stock(client, tenant_api, datos_api):
    headers = _auth(tenant_api['token'])
    suf = datos_api['sufijo']
    tid = tenant_api['tenant_id']

    # Alta de recepción con ítems
    resp = client.post('/api/v1/recepciones', headers=headers, json={
        'proveedor_codigo': 'TEST-API-PROV-' + suf,
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'ubicacion_destino_codigo': 'TEST-API-DEST-' + suf,
        'observaciones': 'creada por API',
        'items': [
            {'material_codigo': 'TEST-API-MAT-' + suf, 'lote': 'LOTE-API-1', 'fecha_vencimiento': '2030-12-31',
             'cantidad': 50, 'tipo_stock': 'Libre Venta'},
            # Mismo material en otro contenedor: en el mismo se fundiría con el lote anterior
            {'material_codigo': 'TEST-API-MAT-' + suf, 'lote': 'LOTE-API-2', 'fecha_vencimiento': '2030-12-31',
             'cantidad': 25, 'contenedor': 'TA' + suf[:8]},
        ],
    })
    assert resp.status_code == 200, resp.get_data(as_text=True)
    data = resp.get_json()
    assert data['ok'] is True
    numero = data['numero']
    assert numero.startswith('REC-')
    id_recepcion = data['id_recepcion']

    try:
        # Detalle
        resp = client.get(f'/api/v1/recepciones/{numero}', headers=headers)
        assert resp.status_code == 200
        rec = resp.get_json()['recepcion']
        assert rec['numero'] == numero
        assert len(rec['items']) == 2
        assert rec['proveedor_codigo'] == 'TEST-API-PROV-' + suf
        assert len({i['contenedor'] for i in rec['items']}) == 2

        # Agregar otro ítem en un tercer contenedor
        resp = client.post(f'/api/v1/recepciones/{numero}/items', headers=headers, json=[{
            'material_codigo': 'TEST-API-MAT-' + suf,
            'lote': 'LOTE-API-3', 'fecha_vencimiento': '2030-12-31',
            'cantidad': 10,
            'contenedor': 'TB' + suf[:8],
        }])
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert resp.get_json()['ok'] is True and resp.get_json()['items'][0]['accion'] == 'creado'

        # La forma anterior (un ítem por llamada) ya no existe
        resp = client.post(f'/api/v1/recepciones/{numero}/agregar-item', headers=headers, json={
            'material_codigo': 'TEST-API-MAT-' + suf, 'lote': 'LOTE-API-4', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1})
        assert resp.status_code == 404 and resp.get_json()['ok'] is False

        # Cerrar -> genera stock (Saliendo/Entrando) + OMC
        resp = client.post(f'/api/v1/recepciones/{numero}/cerrar', headers=headers, json={})
        assert resp.status_code == 200, resp.get_data(as_text=True)
        data = resp.get_json()
        assert data['ok'] is True
        numero_omc = data['numero_omc']
        assert numero_omc.startswith('OMC-')
        assert data['items'] == 3
        assert len(data['omcs']) == 1          # un único destino: una OMC con los tres contenedores

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT SUM(StockSaliendo) AS StockSaliendo FROM stockcontable
                WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s
            """, (datos_api['id_ubic_recep'], datos_api['id_material'], tid))
            assert cur.fetchone()['StockSaliendo'] == 85

            cur.execute("""
                SELECT SUM(StockEntrando) AS StockEntrando, COUNT(*) AS filas FROM stockcontable
                WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s
            """, (datos_api['id_ubic_dest'], datos_api['id_material'], tid))
            entrando = cur.fetchone()
            assert entrando['StockEntrando'] == 85 and entrando['filas'] == 3

            # OMC listada como Pendiente
            resp = client.get('/api/v1/omcs?estado=Pendiente', headers=headers)
            assert resp.status_code == 200
            nums = [o['numero'] for o in resp.get_json()['items']]
            assert numero_omc in nums

            # Confirmar OMC -> Entrando a Disponible
            resp = client.post(f'/api/v1/omcs/{numero_omc}/confirmar', headers=headers, json={})
            assert resp.status_code == 200, resp.get_data(as_text=True)
            assert resp.get_json()['filas_stock'] >= 1

            conn.commit()
            cur.execute("""
                SELECT SUM(StockDisponible) AS StockDisponible, SUM(StockEntrando) AS StockEntrando
                FROM stockcontable
                WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s
            """, (datos_api['id_ubic_dest'], datos_api['id_material'], tid))
            fila = cur.fetchone()
            assert fila['StockDisponible'] == 85
            assert fila['StockEntrando'] == 0
            # Todos los contenedores dejaron la ubicación de recepción
            cur.execute("SELECT COUNT(*) AS n FROM stockcontable WHERE Ubicacion = %s AND Material = %s AND tenant_id = %s",
                        (datos_api['id_ubic_recep'], datos_api['id_material'], tid))
            assert cur.fetchone()['n'] == 0
            cur.execute("SELECT estado FROM recepciones_cabecera WHERE id_recepcion = %s", (id_recepcion,))
            assert cur.fetchone()['estado'] == 'Confirmada'

            cur.execute("SELECT estado FROM omc WHERE numero = %s", (numero_omc,))
            assert cur.fetchone()['estado'].upper() == 'CONFIRMADA'
        finally:
            cur.close()
            conn.close()
    finally:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM stockcontable WHERE Material = %s AND tenant_id = %s",
                    (datos_api['id_material'], tid))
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
def test_api_items_de_recepcion_con_las_reglas_de_la_pantalla(client, tenant_api, datos_api):
    """Código del proveedor, esperada/recibida por separado y las validaciones de la web."""
    headers = _auth(tenant_api['token'])
    suf = datos_api['sufijo']
    tid = tenant_api['tenant_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id)
                   VALUES (%s, 'Material sin proveedor', 'ninguna', 'fifo', 1, %s)""",
                ('TEST-API-OTRO-' + suf, tid))
    id_otro = cur.lastrowid
    conn.commit()
    id_recepcion = None
    try:
        # Por el código del proveedor, con esperada y recibida distintas
        resp = client.post('/api/v1/recepciones', headers=headers, json={
            'proveedor_codigo': 'TEST-API-PROV-' + suf,
            'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
            'items': [
                {'material_codigo': 'REF-API-' + suf, 'lote': 'L1', 'fecha_vencimiento': '2030-12-31',
                 'cantidad_esperada': 100, 'cantidad_recibida': 98},
                {'material_codigo': 'TEST-API-MAT-' + suf, 'cantidad': 5},          # sin lote
                {'material_codigo': 'TEST-API-OTRO-' + suf, 'cantidad': 5},         # no es del proveedor
                {'material_codigo': 'TEST-API-MAT-' + suf, 'lote': 'L2', 'fecha_vencimiento': '2030-12-31', 'cantidad': 5,
                 'tipo_stock': 'Cualquiera', 'contenedor': 'TC' + suf[:8]},
            ],
        })
        assert resp.status_code == 200, resp.get_data(as_text=True)
        data = resp.get_json()
        id_recepcion, numero = data['id_recepcion'], data['numero']
        assert data['items_insertados'] == 1
        errores = {e['item']: e['error'] for e in data['errores']}
        assert set(errores) == {2, 3, 4}
        assert 'trazabilidad por lote' in errores[2]
        assert 'no está asignado al proveedor' in errores[3]
        assert 'Tipo de stock' in errores[4]

        rec = client.get(f'/api/v1/recepciones/{numero}', headers=headers).get_json()['recepcion']
        assert [(i['cantidad_esperada'], i['cantidad_recibida']) for i in rec['items']] == [(100, 98)]

        url = f'/api/v1/recepciones/{numero}/items'
        # Solo lo anunciado (todavía no llegó): recibida queda en 0
        resp = client.post(url, headers=headers, json=[{
            'material_codigo': datos_api['barcode'], 'lote': 'L3', 'fecha_vencimiento': '2030-12-31', 'cantidad_esperada': 30,
            'contenedor': 'TD' + suf[:8]}])
        assert resp.status_code == 200, resp.get_data(as_text=True)
        rec = client.get(f'/api/v1/recepciones/{numero}', headers=headers).get_json()['recepcion']
        assert [(i['cantidad_esperada'], i['cantidad_recibida']) for i in rec['items']
                if i['contenedor'] == ('TD' + suf[:8]).upper()] == [(30, 0)]

        # Datos inválidos: 422 sin tocar la base
        for cuerpo in ({'material_codigo': 'REF-API-' + suf, 'lote': 'L4', 'fecha_vencimiento': '2030-12-31', 'cantidad': 0},
                       {'material_codigo': 'REF-API-' + suf, 'lote': 'L4', 'fecha_vencimiento': '2030-12-31', 'cantidad': 'diez'},
                       {'material_codigo': 'REF-API-' + suf, 'lote': 'L4', 'cantidad': 1,
                        'fecha_vencimiento': '31/12/2027'}):
            assert client.post(url, headers=headers, json=[cuerpo]).status_code == 422, cuerpo
        # Reglas del material
        resp = client.post(url, headers=headers, json=[{'material_codigo': 'TEST-API-OTRO-' + suf,
                                                        'cantidad': 1, 'contenedor': 'TE' + suf[:8]}])
        assert resp.status_code == 422
        assert 'no está asignado al proveedor' in resp.get_json()['errores'][0]['mensaje']
    finally:
        if id_recepcion:
            cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s", (id_recepcion,))
            cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (id_recepcion,))
        cur.execute("DELETE FROM materiales WHERE id = %s", (id_otro,))
        conn.commit()
        cur.close()
        conn.close()


@requires_db
def test_api_items_en_lote(client, tenant_api, datos_api):
    """POST/PUT/DELETE /items: upsert por contenedor + material, todo o nada, validación en seco."""
    headers = _auth(tenant_api['token'])
    suf = datos_api['sufijo']
    mat, ref = 'TEST-API-MAT-' + suf, 'REF-API-' + suf
    resp = client.post('/api/v1/recepciones', headers=headers, json={
        'proveedor_codigo': 'TEST-API-PROV-' + suf,
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'items': [{'material_codigo': mat, 'lote': 'L1', 'fecha_vencimiento': '2030-12-31', 'cantidad': 10}],
    })
    assert resp.status_code == 200, resp.get_data(as_text=True)
    id_recepcion, numero, principal = (resp.get_json()[k] for k in ('id_recepcion', 'numero', 'contenedor'))
    url = f'/api/v1/recepciones/{numero}/items'

    def renglones():
        items = client.get(f'/api/v1/recepciones/{numero}', headers=headers).get_json()['recepcion']['items']
        return sorted((i['contenedor'], i['lote'], i['cantidad_esperada'], i['cantidad_recibida']) for i in items)

    try:
        # Reemplazar (por defecto): solo cambia lo que se manda; lote y esperada se conservan
        resp = client.post(url, headers=headers, json=[{'material_codigo': datos_api['barcode'],
                                                        'cantidad_recibida': 8}])
        assert resp.status_code == 200, resp.get_data(as_text=True)
        data = resp.get_json()
        assert data['grabado'] is True and data['items'][0]['accion'] == 'actualizado'
        assert renglones() == [(principal, 'L1', 10, 8)]

        # Sumar: el mismo renglón acumula
        resp = client.post(url, headers=headers, json={'modo': 'sumar',
                                                       'items': [{'material_codigo': ref, 'cantidad': 5}]})
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert renglones() == [(principal, 'L1', 15, 13)]
        assert len(resp.get_json()['renglones']) == 1

        # Sumar con otro lote no se puede
        resp = client.post(url, headers=headers, json={'modo': 'sumar', 'items': [
            {'material_codigo': mat, 'lote': 'OTRO', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}]})
        assert resp.status_code == 422
        assert resp.get_json()['errores'][0]['codigo'] == 'LOTE_DISTINTO'

        # Todo o nada: un ítem inválido deja todo como estaba, con el error estructurado
        resp = client.post(url, headers=headers, json={'items': [
            {'material_codigo': mat, 'lote': 'L2', 'fecha_vencimiento': '2030-12-31', 'cantidad': 3, 'contenedor': 'TF' + suf[:8]},
            {'material_codigo': mat, 'lote': 'L3', 'cantidad': 3, 'contenedor': 'TG' + suf[:8],
             'fecha_vencimiento': '31/12/2027'},
            {'material_codigo': 'NO-EXISTE-' + suf, 'cantidad': 1},
        ]})
        assert resp.status_code == 422
        errores = resp.get_json()['errores']
        assert [(e['item'], e['campo'], e['codigo']) for e in errores] == [
            (2, 'fecha_vencimiento', 'FECHA_INVALIDA'), (3, 'material_codigo', 'MATERIAL_NO_ENCONTRADO')]
        assert renglones() == [(principal, 'L1', 15, 13)]

        # Validación en seco: responde como si grabara, pero no graba
        resp = client.post(url + '?validar=1', headers=headers, json=[
            {'material_codigo': mat, 'lote': 'L2', 'fecha_vencimiento': '2030-12-31', 'cantidad': 3, 'contenedor': 'TF' + suf[:8]}])
        assert resp.status_code == 200
        assert resp.get_json()['grabado'] is False and resp.get_json()['items'][0]['accion'] == 'creado'
        assert renglones() == [(principal, 'L1', 15, 13)]

        assert client.post(url, headers=headers, json={'modo': 'pisar', 'items': [{}]}).status_code == 400
        resp = client.post(url, headers=headers, json=[{'material_codigo': mat, 'cantidad': 0,
                                                         'contenedor': 'TJ' + suf[:8]}])
        assert resp.status_code == 422 and resp.get_json()['errores'][0]['codigo'] == 'CANTIDAD_INVALIDA'

        # PUT reemplaza el detalle completo; un contenedor + material repetido es un error
        resp = client.put(url, headers=headers, json=[
            {'material_codigo': mat, 'lote': 'L4', 'fecha_vencimiento': '2030-12-31', 'cantidad': 7},
            {'material_codigo': ref, 'lote': 'L5', 'fecha_vencimiento': '2030-12-31', 'cantidad': 2, 'contenedor': 'TH' + suf[:8]}])
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert renglones() == [(principal, 'L4', 7, 7), ('TH' + suf[:8].upper(), 'L5', 2, 2)]
        resp = client.put(url, headers=headers, json=[
            {'material_codigo': mat, 'lote': 'L6', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1},
            {'material_codigo': ref, 'lote': 'L7', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}])
        assert resp.status_code == 422
        assert resp.get_json()['errores'][0]['codigo'] == 'MATERIAL_REPETIDO_EN_CONTENEDOR'
        assert len(renglones()) == 2

        # DELETE por contenedor + material
        resp = client.delete(f'{url}/TH{suf[:8]}/{ref}', headers=headers)
        assert resp.status_code == 200
        assert [r['contenedor'] for r in resp.get_json()['renglones']] == [principal]
        assert client.delete(f'{url}/TH{suf[:8]}/{ref}', headers=headers).status_code == 404
    finally:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s", (id_recepcion,))
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (id_recepcion,))
        conn.commit()
        conn.close()


@requires_db
def test_api_alta_con_referencia_externa_es_idempotente(client, tenant_api, datos_api):
    """Reintentar el alta con la misma referencia devuelve la recepción ya creada."""
    headers = _auth(tenant_api['token'])
    suf = datos_api['sufijo']
    cuerpo = {
        'proveedor_codigo': 'TEST-API-PROV-' + suf,
        'referencia_externa': 'REM-' + suf,
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'items': [{'material_codigo': 'TEST-API-MAT-' + suf, 'lote': 'L1', 'fecha_vencimiento': '2030-12-31', 'cantidad': 4}],
    }
    resp = client.post('/api/v1/recepciones', headers=headers, json=cuerpo)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    primera = resp.get_json()
    try:
        assert primera['existente'] is False and primera['referencia_externa'] == 'REM-' + suf

        resp = client.post('/api/v1/recepciones', headers=headers, json=cuerpo)
        assert resp.status_code == 200
        segunda = resp.get_json()
        assert segunda['existente'] is True and segunda['estado'] == 'Abierta'
        assert (segunda['numero'], segunda['id_recepcion']) == (primera['numero'], primera['id_recepcion'])

        rec = client.get(f'/api/v1/recepciones/{primera["numero"]}', headers=headers).get_json()['recepcion']
        assert rec['referencia_externa'] == 'REM-' + suf and len(rec['items']) == 1

        resp = client.get(f'/api/v1/recepciones?referencia=REM-{suf}', headers=headers)
        assert [r['numero'] for r in resp.get_json()['items']] == [primera['numero']]

        resp = client.post('/api/v1/recepciones', headers=headers, json={**cuerpo, 'referencia_externa': 'X' * 51})
        assert resp.status_code == 400
    finally:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s", (primera['id_recepcion'],))
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (primera['id_recepcion'],))
        conn.commit()
        conn.close()


@requires_db
def test_api_validaciones(client, tenant_api, datos_api):
    headers = _auth(tenant_api['token'])
    suf = datos_api['sufijo']

    # Falta proveedor
    resp = client.post('/api/v1/recepciones', headers=headers, json={
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'items': [],
    })
    assert resp.status_code == 400

    # Proveedor inexistente
    resp = client.post('/api/v1/recepciones', headers=headers, json={
        'proveedor_codigo': 'NO-EXISTE-' + suf,
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'items': [],
    })
    assert resp.status_code == 404

    # Material inexistente en los ítems
    resp = client.post('/api/v1/recepciones', headers=headers, json={
        'proveedor_codigo': 'TEST-API-PROV-' + suf,
        'ubicacion_recep_codigo': 'TEST-API-RECEP-' + suf,
        'items': [{'material_codigo': 'NO-EXISTE-' + suf, 'cantidad': 10}],
    })
    assert resp.status_code == 400

    # Cerrar recepción inexistente
    resp = client.post('/api/v1/recepciones/REC-9999-00000/cerrar', headers=headers, json={})
    assert resp.status_code == 404


@requires_db
def test_api_token_desde_admin(admin_client, client, tenant_api, usuario_panel):
    tid = tenant_api['tenant_id']

    resp = admin_client.post('/admin/login', data={
        'username': usuario_panel['username'], 'password': usuario_panel['password'],
    })
    assert resp.status_code in (302, 200)

    resp = admin_client.get(f'/admin/parametros/editar/{tid}')
    assert resp.status_code == 200

    resp = admin_client.post(f'/admin/parametros/{tid}/api-token', follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    m = re.search(r'Token:\s*([A-Za-z0-9_-]{20,})', html)
    assert m, 'No se encontro el token en el flash del panel admin'
    token = m.group(1)

    # El token generado en el admin funciona contra la API del WMS
    resp = client.get('/api/v1/materiales', headers=_auth(token))
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True
