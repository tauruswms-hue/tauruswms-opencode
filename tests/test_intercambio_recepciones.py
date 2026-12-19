"""Recepciones por Intercambio: el sistema de gestión anuncia remitos / OC en intercambio_recepciones.

Misma clave (proveedor + referencia externa) y mismas reglas de ítems que la API.
Requisito: MySQL con las tres bases. Todo lo creado se borra al final.
"""

import json
import uuid

import pytest
from conftest import requires_db

from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio import ORDEN_PROCESO, procesar_intercambio, procesar_intercambio_recepciones


@pytest.fixture
def entorno(usuario_wms):
    """Proveedor, material con trazabilidad por lote asignado al proveedor y dos ubicaciones."""
    tid = usuario_wms['tenant_id']
    suf = uuid.uuid4().hex[:8].upper()
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT codigo FROM tenants WHERE id = %s", (tid,))
    tenant_codigo = cur.fetchone()['codigo']
    admin.close()

    conn = get_db_connection()
    cur = conn.cursor()
    d = {'tenant_id': tid, 'tenant_codigo': tenant_codigo, 'prov': 'TIR-PROV-' + suf, 'mat': 'TIR-MAT-' + suf,
         'recep': 'TIR-R-' + suf, 'dest': 'TIR-D-' + suf}
    cur.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES (%s, 'R', %s)",
                ('TIR-TIPO-' + suf, tid))
    d['id_tipo'] = cur.lastrowid
    d['ubicaciones'] = []
    for codigo in (d['recep'], d['dest']):
        cur.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) "
                    "VALUES (%s, %s, %s, 1, %s)", (codigo, codigo, d['id_tipo'], tid))
        d['ubicaciones'].append(cur.lastrowid)
    cur.execute("INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES (%s, 'Proveedor TIR', 1, %s)",
                (d['prov'], tid))
    d['id_proveedor'] = cur.lastrowid
    cur.execute("INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id) "
                "VALUES (%s, 'Material TIR', 'lote', 'fifo', 1, %s)", (d['mat'], tid))
    d['id_material'] = cur.lastrowid
    cur.execute("INSERT INTO material_proveedor (id_material, id_proveedor, codigo_referencia_prov, es_habitual, "
                "tenant_id) VALUES (%s, %s, %s, 1, %s)", (d['id_material'], d['id_proveedor'], 'REFP-' + suf, tid))
    conn.commit()
    yield d
    conn.rollback()
    cur = conn.cursor()
    cur.execute("SELECT id_recepcion FROM recepciones_cabecera WHERE id_proveedor = %s", (d['id_proveedor'],))
    for fila in cur.fetchall():
        cur.execute("DELETE FROM recepciones_detalle WHERE id_recepcion = %s", (fila['id_recepcion'],))
        cur.execute("DELETE FROM recepciones_cabecera WHERE id_recepcion = %s", (fila['id_recepcion'],))
    cur.execute("DELETE FROM material_proveedor WHERE id_material = %s", (d['id_material'],))
    cur.execute("DELETE FROM materiales WHERE id = %s", (d['id_material'],))
    cur.execute("DELETE FROM proveedores WHERE id = %s", (d['id_proveedor'],))
    for id_ubic in d['ubicaciones']:
        cur.execute("DELETE FROM ubicaciones WHERE id = %s", (id_ubic,))
    cur.execute("DELETE FROM tipoubicacion WHERE id = %s", (d['id_tipo'],))
    conn.commit()
    conn.close()
    conn_int = get_intercambio_connection()
    cur = conn_int.cursor()
    cur.execute("DELETE FROM intercambio_recepciones WHERE proveedor_codigo = %s", (d['prov'],))
    conn_int.commit()
    conn_int.close()


def _anunciar(d, referencia, items, accion='alta', **cabecera):
    datos = {'ubicacion_recep_codigo': d['recep'], 'ubicacion_destino_codigo': d['dest'], 'observaciones': None}
    datos.update(cabecera)
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO intercambio_recepciones
            (tenant_codigo, proveedor_codigo, referencia_externa, ubicacion_recep_codigo,
             ubicacion_destino_codigo, observaciones, items_json, accion)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """, (d['tenant_codigo'], d['prov'], referencia, datos['ubicacion_recep_codigo'],
          datos['ubicacion_destino_codigo'], datos['observaciones'],
          json.dumps(items) if items is not None else None, accion))
    rid = cur.lastrowid
    conn.commit()
    conn.close()
    return rid


def _procesar(d):
    return procesar_intercambio_recepciones(tenant_id=d['tenant_id'])


def _registro(rid):
    conn = get_intercambio_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM intercambio_recepciones WHERE id = %s", (rid,))
    fila = cur.fetchone()
    conn.close()
    return fila


def _recepciones(d):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM recepciones_cabecera WHERE id_proveedor = %s ORDER BY id_recepcion", (d['id_proveedor'],))
    cabeceras = list(cur.fetchall())
    for cab in cabeceras:
        cur.execute("SELECT d.*, m.codigo AS material FROM recepciones_detalle d JOIN materiales m ON m.id = d.id_material "
                    "WHERE d.id_recepcion = %s ORDER BY d.id_detalle", (cab['id_recepcion'],))
        cab['items'] = cur.fetchall()
    conn.close()
    return cabeceras


@requires_db
def test_alta_y_modificacion_por_referencia(entorno):
    d = entorno
    rid = _anunciar(d, 'R-0001-1', [
        {'material_codigo': d['mat'], 'lote': 'L1', 'fecha_vencimiento': '2030-12-31', 'cantidad_esperada': 10},
        {'material_codigo': 'REFP-' + d['prov'][-8:], 'lote': 'L2', 'fecha_vencimiento': '2030-12-31', 'cantidad': 5, 'contenedor': 'TIRC' + d['prov'][-6:]},
    ], observaciones='Remito 1')
    res = _procesar(d)
    assert (res['procesados'], res['errores']) == (1, 0), res['errores_detalle']

    [rec] = _recepciones(d)
    assert rec['estado'].upper() == 'ABIERTA'
    assert rec['referencia_externa'] == 'R-0001-1' and rec['usuario_creacion'] == 'INTERCAMBIO'
    assert rec['observaciones'] == 'Remito 1'
    assert [(i['lote'], float(i['cantidad_esperada']), float(i['cantidad_recibida'])) for i in rec['items']] == \
        [('L1', 10.0, 0.0), ('L2', 5.0, 5.0)]
    assert rec['items'][0]['id_contenedor'] == rec['id_contenedor']        # sin contenedor: el principal
    reg = _registro(rid)
    assert reg['estado'].lower() == 'procesado'
    assert (reg['id_recepcion_wms'], reg['numero_recepcion_wms']) == (rec['id_recepcion'], rec['numero'])

    # el sistema de gestión corrige el remito: misma referencia -> misma recepción, renglones reemplazados
    rid2 = _anunciar(d, 'R-0001-1', [{'material_codigo': d['mat'], 'lote': 'L9', 'fecha_vencimiento': '2030-12-31', 'cantidad': 7}],
                     accion='modificacion', observaciones='Remito 1 corregido', ubicacion_destino_codigo=None)
    res = _procesar(d)
    assert (res['procesados'], res['errores']) == (1, 0), res['errores_detalle']
    [rec2] = _recepciones(d)
    assert rec2['id_recepcion'] == rec['id_recepcion'] and rec2['numero'] == rec['numero']
    assert rec2['observaciones'] == 'Remito 1 corregido' and rec2['id_ubicacion_destino'] is None
    assert [(i['lote'], float(i['cantidad_recibida'])) for i in rec2['items']] == [('L9', 7.0)]
    assert _registro(rid2)['numero_recepcion_wms'] == rec['numero']


@requires_db
def test_un_item_con_error_no_graba_nada(entorno):
    d = entorno
    rid = _anunciar(d, 'R-0002-1', [
        {'material_codigo': d['mat'], 'lote': 'L1', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1},
        {'material_codigo': d['mat'], 'cantidad': 2, 'contenedor': 'TIRX' + d['prov'][-6:]},   # sin lote
        {'material_codigo': 'NO-EXISTE', 'cantidad': 1},
    ])
    res = _procesar(d)
    assert (res['procesados'], res['errores']) == (0, 1)
    reg = _registro(rid)
    assert reg['estado'].lower() == 'error'
    assert '2 de 3 ítems con errores' in reg['error_mensaje']
    assert 'LOTE_OBLIGATORIO' in reg['error_mensaje'] and 'MATERIAL_NO_ENCONTRADO' in reg['error_mensaje']
    assert _recepciones(d) == []                     # ni la cabecera: todo o nada
    assert res['errores_detalle'][0]['codigo'] == f"{d['prov']} / R-0002-1"


@requires_db
def test_datos_de_cabecera_obligatorios(entorno):
    d = entorno
    sin_items = _anunciar(d, 'R-0003-1', None)
    sin_ubicacion = _anunciar(d, 'R-0003-2', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}],
                              ubicacion_recep_codigo='NO-EXISTE')
    res = _procesar(d)
    assert res['errores'] == 2
    assert 'al menos un ítem' in _registro(sin_items)['error_mensaje']
    assert "Ubicación de recepción 'NO-EXISTE'" in _registro(sin_ubicacion)['error_mensaje']
    assert _recepciones(d) == []


@requires_db
def test_baja_anula_solo_si_sigue_abierta(entorno):
    d = entorno
    _anunciar(d, 'R-0004-1', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}])
    _anunciar(d, 'R-0004-2', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}])
    assert _procesar(d)['procesados'] == 2
    _, rec2 = _recepciones(d)

    # la segunda ya se cerró en el depósito: el sistema externo no la puede tocar
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE recepciones_cabecera SET estado = 'Confirmada' WHERE id_recepcion = %s", (rec2['id_recepcion'],))
    conn.commit()
    conn.close()

    baja1 = _anunciar(d, 'R-0004-1', None, accion='baja')
    baja2 = _anunciar(d, 'R-0004-2', None, accion='baja')
    modif2 = _anunciar(d, 'R-0004-2', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 9}],
                       accion='modificacion')
    sin_recepcion = _anunciar(d, 'R-0004-9', None, accion='baja')
    res = _procesar(d)
    assert (res['procesados'], res['errores']) == (2, 2), res['errores_detalle']

    estados = {r['referencia_externa']: r['estado'] for r in _recepciones(d)}
    assert estados == {'R-0004-1': 'Anulada', 'R-0004-2': 'Confirmada'}
    assert _registro(baja1)['estado'].lower() == 'procesado'
    assert _registro(sin_recepcion)['estado'].lower() == 'procesado'      # nada que anular
    for rid in (baja2, modif2):
        assert 'está Confirmada: ya no se puede modificar ni dar de baja' in _registro(rid)['error_mensaje']
    assert float(_recepciones(d)[1]['items'][0]['cantidad_recibida']) == 1.0

    # anulada, la referencia queda libre: un alta nueva crea otra recepción
    _anunciar(d, 'R-0004-1', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 3}])
    assert _procesar(d)['procesados'] == 1
    assert [r['estado'] for r in _recepciones(d) if r['referencia_externa'] == 'R-0004-1'] == ['Anulada', 'Abierta']


@requires_db
def test_proceso_general_incluye_recepciones(entorno):
    assert ORDEN_PROCESO.index('materiales') < ORDEN_PROCESO.index('recepciones')
    d = entorno
    _anunciar(d, 'R-0005-1', [{'material_codigo': d['mat'], 'lote': 'L', 'fecha_vencimiento': '2030-12-31', 'cantidad': 1}])
    res = procesar_intercambio(tenant_id=d['tenant_id'], modulos=['recepciones'])
    assert res['procesados'] == 1, res['errores_detalle']
    assert len(_recepciones(d)) == 1
