"""Proveedores y asignación material-proveedor por Intercambio.

Con ellos, una recepción anunciada por Intercambio ya no depende de datos cargados a
mano en el WMS. Requisito: MySQL con las tres bases. Todo lo creado se borra al final.
"""

import json
import uuid

import pytest
from conftest import requires_db

from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio import procesar_intercambio

TABLAS = ('intercambio_proveedores', 'intercambio_materiales', 'intercambio_material_proveedor',
          'intercambio_recepciones', 'intercambio_log')


@pytest.fixture
def empresas():
    """Dos empresas temporales; la A con una ubicación de recepción."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    wms = get_db_connection()
    cw = wms.cursor()
    datos = {}
    for k in ('A', 'B'):
        codigo = f'TIP{k}{suf}'
        ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", (codigo, 'Empresa ' + codigo))
        datos[k] = {'codigo': codigo, 'tenant_id': ca.lastrowid}
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TIP', 'R', %s)",
               (datos['A']['tenant_id'],))
    cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) "
               "VALUES ('TIP-RECEP', 'TIP', %s, 1, %s)", (cw.lastrowid, datos['A']['tenant_id']))
    admin.commit()
    wms.commit()
    yield datos
    ids = [d['tenant_id'] for d in datos.values()]
    codigos = [d['codigo'] for d in datos.values()]
    inter = get_intercambio_connection()
    ci = inter.cursor()
    for tabla in TABLAS:
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s)", codigos)
    inter.commit()
    inter.close()
    wms.rollback()
    for tabla in ('recepciones_detalle', 'recepciones_cabecera', 'material_proveedor', 'materiales', 'proveedores',
                  'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN (%s, %s)", ids)
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM tenants WHERE id IN (%s, %s)", ids)
    admin.commit()
    admin.close()


def _cargar(tabla, d, **datos):
    fila = {'tenant_codigo': d['codigo'], **datos}
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute(f"INSERT INTO {tabla} ({', '.join(fila)}) VALUES ({', '.join(['%s'] * len(fila))})",
                tuple(fila.values()))
    rid = cur.lastrowid
    conn.commit()
    conn.close()
    return rid


def _registro(tabla, rid):
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute(f"SELECT estado, error_mensaje FROM {tabla} WHERE id = %s", (rid,))
    fila = cur.fetchone()
    conn.close()
    return fila['estado'], fila['error_mensaje']


def _wms(sql, params=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(sql, params)
    filas = cur.fetchall()
    conn.close()
    return filas


def _procesar(d):
    return procesar_intercambio(tenant_id=d['tenant_id'], usuario='test', salida=False)


def _asignaciones(d, material):
    return {(f['proveedor'], f['codigo_referencia_prov'], f['es_habitual']) for f in _wms("""
        SELECT p.codigo AS proveedor, mp.codigo_referencia_prov, mp.es_habitual
        FROM material_proveedor mp JOIN materiales m ON m.id = mp.id_material
        JOIN proveedores p ON p.id = mp.id_proveedor
        WHERE m.codigo = %s AND m.tenant_id = %s""", (material, d['tenant_id']))}


@requires_db
def test_proveedor_alta_modificacion_baja_y_validaciones(empresas):
    a = empresas['A']
    alta = _cargar('intercambio_proveedores', a, codigo='TIP-PROV', razonsocial='Proveedor SA', cuit='30712345671',
                   email='compras@proveedor.com', accion='alta')
    cuit = _cargar('intercambio_proveedores', a, codigo='TIP-PROV-CUIT', razonsocial='X', cuit='123', accion='alta')
    email = _cargar('intercambio_proveedores', a, codigo='TIP-PROV-MAIL', razonsocial='X', email='no-es-mail',
                    accion='alta')
    _procesar(a)
    assert _registro('intercambio_proveedores', alta) == ('procesado', None)
    assert _registro('intercambio_proveedores', cuit)[0] == 'error' and 'CUIT' in _registro('intercambio_proveedores', cuit)[1]
    assert _registro('intercambio_proveedores', email)[0] == 'error'
    prov = _wms("SELECT razonsocial, cuit, email, activo FROM proveedores WHERE codigo = 'TIP-PROV' AND tenant_id = %s",
                (a['tenant_id'],))
    assert [dict(p) for p in prov] == [{'razonsocial': 'Proveedor SA', 'cuit': '30-71234567-1',
                                        'email': 'compras@proveedor.com', 'activo': 1}]

    _cargar('intercambio_proveedores', a, codigo='TIP-PROV', razonsocial='Proveedor SRL', accion='modificacion')
    _cargar('intercambio_proveedores', a, codigo='TIP-PROV', razonsocial='Proveedor SRL', accion='baja')
    _procesar(a)
    prov = _wms("SELECT razonsocial, activo FROM proveedores WHERE codigo = 'TIP-PROV' AND tenant_id = %s",
                (a['tenant_id'],))
    assert [(p['razonsocial'], p['activo']) for p in prov] == [('Proveedor SRL', 0)]


@requires_db
def test_asignacion_material_proveedor(empresas):
    a, b = empresas['A'], empresas['B']
    for d in (a, b):
        _cargar('intercambio_proveedores', d, codigo='TIP-P1', razonsocial='P1', accion='alta')
    _cargar('intercambio_proveedores', a, codigo='TIP-P2', razonsocial='P2', accion='alta')
    _cargar('intercambio_proveedores', b, codigo='TIP-SOLO-B', razonsocial='De B', accion='alta')
    _cargar('intercambio_materiales', a, codigo='TIP-MAT', nombre='Material', trazabilidad='ninguna',
            metodo_picking='fifo', activo=1, accion='alta')
    _procesar(b)
    asignar = _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-P1',
                      codigo_referencia_prov='REF-P1', es_habitual=1, accion='alta')
    otra = _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-P2',
                   codigo_referencia_prov='REF-P2', es_habitual=1, accion='alta')
    de_b = _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-SOLO-B',
                   accion='alta')
    sin_material = _cargar('intercambio_material_proveedor', a, material_codigo='TIP-NO-EXISTE',
                           proveedor_codigo='TIP-P1', accion='alta')
    _procesar(a)
    assert _registro('intercambio_material_proveedor', asignar)[0] == 'procesado'
    assert _registro('intercambio_material_proveedor', otra)[0] == 'procesado'
    assert 'TIP-SOLO-B' in _registro('intercambio_material_proveedor', de_b)[1]     # proveedor de otra empresa
    assert 'TIP-NO-EXISTE' in _registro('intercambio_material_proveedor', sin_material)[1]
    # Un solo habitual por material: el último que se marcó
    assert _asignaciones(a, 'TIP-MAT') == {('TIP-P1', 'REF-P1', 0), ('TIP-P2', 'REF-P2', 1)}

    _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-P1',
            codigo_referencia_prov='REF-NUEVA', es_habitual=0, accion='modificacion')
    _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-P2', accion='baja')
    _procesar(a)
    assert _asignaciones(a, 'TIP-MAT') == {('TIP-P1', 'REF-NUEVA', 0)}


@requires_db
def test_recepcion_anunciada_sin_carga_manual(empresas):
    """Proveedor, material, asignación y recepción en la misma corrida: se aplican en orden."""
    a = empresas['A']
    recepcion = _cargar('intercambio_recepciones', a, proveedor_codigo='TIP-PROV', referencia_externa='TIP-REM-1',
                        ubicacion_recep_codigo='TIP-RECEP', accion='alta',
                        items_json=json.dumps([{'material_codigo': 'REF-DEL-PROVEEDOR', 'cantidad': 12}]))
    _cargar('intercambio_material_proveedor', a, material_codigo='TIP-MAT', proveedor_codigo='TIP-PROV',
            codigo_referencia_prov='REF-DEL-PROVEEDOR', es_habitual=1, accion='alta')
    _cargar('intercambio_materiales', a, codigo='TIP-MAT', nombre='Material', trazabilidad='ninguna',
            metodo_picking='fifo', activo=1, accion='alta')
    _cargar('intercambio_proveedores', a, codigo='TIP-PROV', razonsocial='Proveedor', accion='alta')
    total = _procesar(a)
    assert total['errores'] == 0, total['errores_detalle']
    assert _registro('intercambio_recepciones', recepcion) == ('procesado', None)
    detalle = _wms("""SELECT m.codigo, d.cantidad_esperada FROM recepciones_detalle d
                      JOIN recepciones_cabecera r ON r.id_recepcion = d.id_recepcion
                      JOIN materiales m ON m.id = d.id_material
                      WHERE r.referencia_externa = 'TIP-REM-1' AND r.tenant_id = %s""", (a['tenant_id'],))
    assert [(f['codigo'], float(f['cantidad_esperada'])) for f in detalle] == [('TIP-MAT', 12.0)]
