"""Reportes > Productividad: tareas por operario en un rango de fechas.

Crea una empresa propia con OMC, recepciones, conteos, despachos y movimientos de dos
operarios (y de la tarea programada, que no cuenta) y la borra al final. Requisito: MySQL.
"""

import csv
import datetime
import io
import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection
from modules.reportes import productividad, rango_productividad

PASSWORD = 'Test@2024!'
HOY = datetime.date(2026, 12, 18)


def _hora(dias_atras, hora=10):
    return datetime.datetime.combine(HOY - datetime.timedelta(days=dias_atras), datetime.time(hora))


def test_rango_por_defecto_y_al_reves():
    assert rango_productividad({}, HOY) == (HOY - datetime.timedelta(days=29), HOY)
    assert rango_productividad({'p_desde': '2026-12-10', 'p_hasta': '2026-12-01'}, HOY) == (
        datetime.date(2026, 12, 1), datetime.date(2026, 12, 10))
    assert rango_productividad({'p_desde': 'basura'}, HOY)[1] == HOY


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa productividad', 1)", ('TPR' + suf,))
    tid = ca.lastrowid
    username = 'tpr' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TPR', '', %s)", (tid,))
    cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) VALUES ('TPR-U', 'U', %s, 1, %s)",
               (cw.lastrowid, tid))
    ubic = cw.lastrowid
    cw.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES ('TPR-M', 'M', 1, %s)", (tid,))
    mat = cw.lastrowid
    cw.execute("INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES ('TPR-P', 'P', 1, %s)", (tid,))
    prov = cw.lastrowid
    cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES ('TPR-C', 'C', 1, %s)", (tid,))
    cli = cw.lastrowid
    # Ana: una OMC con dos contenedores, tres líneas contadas y movimientos en dos días
    cw.execute("INSERT INTO omc (numero, id_ubicacion_destino, estado, fecha_confirmacion, usuario_confirmacion, "
               "usuario_creacion, tenant_id) VALUES ('TPR-OMC', %s, 'Confirmada', %s, 'Ana', 'Ana', %s)", (ubic, _hora(1), tid))
    id_omc = cw.lastrowid
    for cont in ('C1', 'C2'):
        cw.execute("INSERT INTO omc_contenedores (id_omc, id_contenedor, id_ubicacion_origen, tenant_id) "
                   "VALUES (%s, %s, %s, %s)", (id_omc, cont, ubic, tid))
    cw.execute("INSERT INTO inventarios_cabecera (numero, tenant_id) VALUES ('TPR-INV', %s)", (tid,))
    id_inv = cw.lastrowid
    for _ in range(3):
        cw.execute("INSERT INTO inventarios_detalle (id_inventario, id_ubicacion, id_material, stock_contado, fecha_conteo, "
                   "usuario_conteo, tenant_id) VALUES (%s, %s, %s, 1, %s, 'Ana', %s)", (id_inv, ubic, mat, _hora(2), tid))
    for usuario, cuando in (('Ana', _hora(1)), ('Ana', _hora(1, 15)), ('Ana', _hora(2)), ('scheduler', _hora(1)),
                            ('Ana', _hora(90))):
        cw.execute("INSERT INTO stock_movimientos (tenant_id, fecha, usuario, accion) VALUES (%s, %s, %s, 'AJUSTE')",
                   (tid, cuando, usuario))
    # Beto: una recepción cerrada y un pedido despachado
    cw.execute("INSERT INTO recepciones_cabecera (numero, id_proveedor, estado, id_contenedor, id_ubicacion_recep, "
               "usuario_creacion, fecha_cierre, usuario_cierre, tenant_id) "
               "VALUES ('TPR-REC', %s, 'Cerrada', 'R1', %s, 'Beto', %s, 'Beto', %s)", (prov, ubic, _hora(3), tid))
    cw.execute("INSERT INTO pedidos_cabecera (nro_pedido, id_cliente, fecha_pedido, estado, fecha_despacho, usuario_despacho, "
               "tenant_id) VALUES ('TPR-PED', %s, %s, 'Despachado', %s, 'Beto', %s)", (cli, HOY, _hora(0), tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username}
    for tabla in ('omc_contenedores', 'omc', 'inventarios_detalle', 'inventarios_cabecera', 'stock_movimientos',
                  'recepciones_cabecera', 'pedidos_cabecera', 'clientes', 'proveedores', 'materiales', 'ubicaciones',
                  'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


@requires_db
def test_productividad_por_operario(empresa):
    conn = get_db_connection()
    try:
        filas = productividad(conn, empresa['tenant_id'], HOY - datetime.timedelta(days=29), HOY)
    finally:
        conn.close()
    assert filas == [
        {'usuario': 'Ana', 'omc': 1, 'contenedores': 2, 'recepciones': 0, 'inventario_lineas': 3, 'despachos': 0,
         'movimientos': 3, 'dias': 2, 'tareas': 4},
        {'usuario': 'Beto', 'omc': 0, 'contenedores': 0, 'recepciones': 1, 'inventario_lineas': 0, 'despachos': 1,
         'movimientos': 0, 'dias': 0, 'tareas': 2},
    ]


@requires_db
def test_pantalla_y_exportacion(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    rango = {'p_desde': (HOY - datetime.timedelta(days=1)).isoformat(), 'p_hasta': HOY.isoformat()}
    html = client.get('/reportes', query_string=rango).get_data(as_text=True)
    assert 'Productividad por operario' in html and 'Del 17/12/2026 al 18/12/2026' in html
    resp = client.get('/reportes/exportar/productividad/csv', query_string=rango)
    assert resp.status_code == 200
    filas = list(csv.DictReader(io.StringIO(resp.get_data(as_text=True).lstrip('﻿'))))
    # En esos dos días: la OMC de Ana (y sus dos movimientos de ese día) y el despacho de Beto
    assert [(f['usuario'], f['tareas'], f['movimientos']) for f in filas] == [('Ana', '1', '2'), ('Beto', '1', '0')]
