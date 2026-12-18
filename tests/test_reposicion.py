"""Sugerencia de reposición (Reportes > Reposición).

Cuenta el stock Libre Venta disponible + entrando + por recibir de recepciones abiertas;
sugiere reponer hasta el máximo cuando eso llega al punto de reposición (o al mínimo).
Las pruebas de integración crean una empresa propia y la borran al final (requiere MySQL).
"""

import csv
import io
import uuid
from decimal import Decimal

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection
from modules.reportes import calcular_reposicion

PASSWORD = 'Test@2024!'


def _mat(**kw):
    base = {'codigo': 'M', 'stock_minimo': 0, 'stock_reposicion': 0, 'stock_maximo': 0,
            'disponible': 0, 'entrando': 0, 'por_recibir': 0}
    return {**base, **kw}


def test_sin_minimo_ni_punto_no_se_controla():
    assert calcular_reposicion(_mat(stock_maximo=100)) is None


def test_sobre_el_punto_no_sugiere():
    assert calcular_reposicion(_mat(stock_minimo=10, stock_reposicion=20, stock_maximo=100, disponible=21)) is None


def test_en_el_punto_completa_hasta_el_maximo():
    r = calcular_reposicion(_mat(stock_minimo=10, stock_reposicion=20, stock_maximo=100, disponible=20))
    assert r['sugerido'] == Decimal(80) and not r['bajo_minimo'] and r['situacion'] == 'En punto de reposición'


def test_lo_que_esta_llegando_cuenta():
    # 5 disponibles + 3 entrando + 30 por recibir = 38 > 20: no hace falta pedir
    assert calcular_reposicion(_mat(stock_minimo=0, stock_reposicion=20, stock_maximo=100, disponible=5,
                                    entrando=3, por_recibir=30)) is None
    r = calcular_reposicion(_mat(stock_reposicion=20, stock_maximo=100, disponible=5, entrando=3, por_recibir=2))
    assert r['proyectado'] == Decimal(10) and r['sugerido'] == Decimal(90)


def test_bajo_minimo_se_avisa_aunque_haya_algo_en_camino():
    r = calcular_reposicion(_mat(stock_minimo=10, stock_reposicion=20, stock_maximo=100, disponible=4,
                                 por_recibir=200))
    assert r['bajo_minimo'] and r['situacion'] == 'Bajo mínimo' and r['sugerido'] == 0


def test_sin_punto_usa_el_minimo_y_sin_maximo_completa_hasta_el_punto():
    assert calcular_reposicion(_mat(stock_minimo=10, disponible=10)) is None   # en el mínimo, nada que sugerir
    r = calcular_reposicion(_mat(stock_minimo=10, disponible=3))
    assert r['punto'] == Decimal(10) and r['sugerido'] == Decimal(7) and r['bajo_minimo']
    r = calcular_reposicion(_mat(stock_reposicion=15, disponible=5))
    assert r['objetivo'] == Decimal(15) and r['sugerido'] == Decimal(10)


@pytest.fixture
def empresa():
    """Empresa propia con un usuario ADMIN, una ubicación, un proveedor y cinco materiales."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", ('TRP' + suf, 'Empresa reposición'))
    tid = ca.lastrowid
    username = 'trp' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TRP', '', %s)", (tid,))
    id_tipo = cw.lastrowid
    cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) VALUES ('TRP-U', 'U', %s, 1, %s)",
               (id_tipo, tid))
    id_ubic = cw.lastrowid
    cw.execute("INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES ('TRP-P', 'Proveedor Uno', 1, %s)",
               (tid,))
    id_prov = cw.lastrowid
    materiales = {}
    # codigo: (minimo, punto, maximo, activo)
    for codigo, (minimo, punto, maximo, activo) in {
        'BAJO': (10, 20, 100, 1),      # 4 disponibles: bajo mínimo
        'PUNTO': (0, 20, 50, 1),       # 15 disponibles + 3 por recibir: en el punto, sugiere 32
        'LLEGA': (0, 20, 50, 1),       # 5 disponibles + 30 por recibir: no hace falta
        'BIEN': (10, 20, 100, 1),      # 60 disponibles
        'INACT': (10, 20, 100, 0),     # inactivo: no se lista
    }.items():
        cw.execute("INSERT INTO materiales (codigo, nombre, stock_minimo, stock_reposicion, stock_maximo, activo, tenant_id) "
                   "VALUES (%s, %s, %s, %s, %s, %s, %s)", (codigo, 'Material ' + codigo, minimo, punto, maximo, activo, tid))
        materiales[codigo] = cw.lastrowid
    cw.execute("INSERT INTO material_proveedor (id_material, id_proveedor, es_habitual, tenant_id) VALUES (%s, %s, 1, %s)",
               (materiales['BAJO'], id_prov, tid))
    for i, (codigo, tipo, disponible) in enumerate((('BAJO', 'Libre Venta', 4), ('BAJO', 'Calidad', 500),
                                                    ('PUNTO', 'Libre Venta', 15), ('LLEGA', 'Libre Venta', 5),
                                                    ('BIEN', 'Libre Venta', 60), ('INACT', 'Libre Venta', 0))):
        cw.execute("INSERT INTO stockcontable (Ubicacion, Material, TipoStock, StockTotal, StockDisponible, IDContenedor, tenant_id) "
                   "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                   (id_ubic, materiales[codigo], tipo, disponible, disponible, f'TRP{i}', tid))
    cw.execute("INSERT INTO recepciones_cabecera (numero, id_proveedor, estado, id_contenedor, id_ubicacion_recep, "
               "usuario_creacion, tenant_id) VALUES ('TRP-REC', %s, 'Abierta', 'TRPR', %s, 'test', %s)", (id_prov, id_ubic, tid))
    id_rec = cw.lastrowid
    for codigo, esperada, recibida in (('PUNTO', 5, 2), ('LLEGA', 30, 0)):
        cw.execute("INSERT INTO recepciones_detalle (id_recepcion, id_material, cantidad_esperada, cantidad_recibida, "
                   "tipo_stock, tenant_id) VALUES (%s, %s, %s, %s, 'Libre Venta', %s)",
                   (id_rec, materiales[codigo], esperada, recibida, tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username}
    for tabla in ('recepciones_detalle', 'recepciones_cabecera', 'stockcontable', 'material_proveedor', 'materiales',
                  'proveedores', 'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


def _entrar(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})


@requires_db
def test_listado_de_reposicion(client, empresa):
    _entrar(client, empresa)
    html = client.get('/reportes').get_data(as_text=True)
    assert 'Sugerencia de reposición' in html and 'Reposición (2)' in html
    resp = client.get('/reportes/exportar/reposicion/csv')
    assert resp.status_code == 200 and resp.mimetype == 'text/csv'
    filas = list(csv.DictReader(io.StringIO(resp.get_data(as_text=True).lstrip('﻿'))))
    por_codigo = {f['codigo']: f for f in filas}
    assert list(por_codigo) == ['BAJO', 'PUNTO']            # bajo mínimo primero; LLEGA, BIEN e INACT no
    assert por_codigo['BAJO']['situacion'] == 'Bajo mínimo'
    assert Decimal(por_codigo['BAJO']['disponible']) == 4    # el stock en Calidad no cuenta
    assert Decimal(por_codigo['BAJO']['sugerido']) == 96
    assert por_codigo['BAJO']['proveedor_habitual'] == 'Proveedor Uno'
    assert Decimal(por_codigo['PUNTO']['por_recibir']) == 3
    assert Decimal(por_codigo['PUNTO']['sugerido']) == 32
    for formato in ('xlsx', 'json'):
        assert client.get(f'/reportes/exportar/reposicion/{formato}').status_code == 200
