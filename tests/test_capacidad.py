"""Capacidad de ubicaciones: unidades, peso y volumen, controlada al crear una OMC.

Crea una empresa propia (origen sin límite, destino con límites, un material con peso y
volumen) y la borra al final. Requisito: MySQL.
"""

import uuid
from decimal import Decimal

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.capacidad import ocupacion, porcentaje
from modules.db_config import _get_admin_connection, get_db_connection

PASSWORD = 'Test@2024!'


def test_porcentaje():
    assert porcentaje({'capacidad_maxima': 0, 'peso_maximo': 0, 'volumen_maximo': 0}, {'unidades': 5}) is None
    assert porcentaje({'capacidad_maxima': 10, 'peso_maximo': 0}, {'unidades': 5}) == 50
    # la mayor de las medidas con límite
    assert porcentaje({'capacidad_maxima': 10, 'peso_maximo': 20, 'volumen_maximo': 1},
                      {'unidades': 2, 'peso': 15, 'volumen': Decimal('0.5')}) == 75
    assert porcentaje({'capacidad_maxima': 10}, None) == 0


@pytest.fixture
def empresa():
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    ca = admin.cursor()
    ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, 'Empresa capacidad', 1)", ('TCA' + suf,))
    tid = ca.lastrowid
    username = 'tca' + suf.lower()
    ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
               "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
    admin.commit()
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('TCA', '', %s)", (tid,))
    id_tipo = cw.lastrowid
    ubic = {}
    for codigo, unidades, peso, volumen in (('TCA-ORIG', 0, 0, 0), ('TCA-DEST', 10, 20, 0), ('TCA-VOL', 0, 0, 0.002)):
        cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, capacidad_maxima, peso_maximo, volumen_maximo, "
                   "activo, tenant_id) VALUES (%s, 'U', %s, %s, %s, %s, 1, %s)", (codigo, id_tipo, unidades, peso, volumen, tid))
        ubic[codigo] = cw.lastrowid
    cw.execute("INSERT INTO unidades_medida (codigo, nombre, tipo_magnitud, conversion_a_base, activo, tenant_id) "
               "VALUES ('TCA-ML', 'Mililitro', 'VOLUMEN', 0.001, 1, %s)", (tid,))
    id_ml = cw.lastrowid
    # 3 kg y 500 ml por unidad
    cw.execute("INSERT INTO materiales (codigo, nombre, peso_bruto, volumen, volumen_unidad_id, activo, tenant_id) "
               "VALUES ('TCA-M', 'M', 3, 500, %s, 1, %s)", (id_ml, tid))
    mat = cw.lastrowid
    for cont, cantidad in (('TCA1', 5), ('TCA2', 4), ('TCA3', 1)):
        cw.execute("INSERT INTO stockcontable (Ubicacion, Material, StockTotal, StockDisponible, IDContenedor, tenant_id) "
                   "VALUES (%s, %s, %s, %s, %s, %s)", (ubic['TCA-ORIG'], mat, cantidad, cantidad, cont + suf[:4], tid))
    wms.commit()
    yield {'tenant_id': tid, 'username': username, 'ubic': ubic, 'suf': suf[:4]}
    for tabla in ('stock_movimientos', 'omc_contenedores', 'omc', 'stockcontable', 'materiales', 'unidades_medida',
                  'ubicaciones', 'tipoubicacion'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id = %s", (tid,))
    wms.commit()
    wms.close()
    ca.execute("DELETE FROM usuarios WHERE tenant_id = %s", (tid,))
    ca.execute("DELETE FROM tenants WHERE id = %s", (tid,))
    admin.commit()
    admin.close()


def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


def _omc(client, empresa, contenedor, destino):
    client.post('/omc/guardar', data={'id_ubicacion_destino': empresa['ubic'][destino],
                                      'contenedores_origen[]': [contenedor + empresa['suf']],
                                      'origenes[]': [empresa['ubic']['TCA-ORIG']]})
    return _flashes(client)


def _ocupacion(empresa, codigo):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            return ocupacion(cursor, empresa['tenant_id'], [empresa['ubic'][codigo]]).get(empresa['ubic'][codigo])
    finally:
        conn.close()


@requires_db
def test_omc_respeta_la_capacidad_del_destino(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    _flashes(client)
    assert any(m.startswith('OMC ') and 'creada' in m for m in _omc(client, empresa, 'TCA1', 'TCA-DEST'))   # 5 u. / 15 kg
    occ = _ocupacion(empresa, 'TCA-DEST')
    assert (occ['unidades'], occ['peso'], occ['volumen']) == (5, 15, Decimal('0.0025'))

    # 4 más: 9 unidades entran, pero 27 kg no
    assert _omc(client, empresa, 'TCA2', 'TCA-DEST') == ['La ubicación TCA-DEST no tiene lugar: quedaría con 27 kg y admite 20 kg.']
    assert _ocupacion(empresa, 'TCA-DEST')['unidades'] == 5          # no quedó nada a medias
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT SUM(StockSaliendo) AS s FROM stockcontable WHERE IDContenedor = %s", ('TCA2' + empresa['suf'],))
    assert not cur.fetchone()['s']                                    # el origen tampoco quedó reservado
    conn.close()

    # Volumen (2 litros = 0,002 m³): 1 unidad de 0,5 l entra; 4 más (2 l) ya no
    assert _omc(client, empresa, 'TCA3', 'TCA-VOL')[0].endswith('creada con 1 contenedor(es).')
    assert _omc(client, empresa, 'TCA2', 'TCA-VOL') == [
        'La ubicación TCA-VOL no tiene lugar: quedaría con 0,0025 m³ y admite 0,002 m³.']


@requires_db
def test_grilla_y_formulario(client, empresa):
    client.post('/login', data={'username': empresa['username'], 'password': PASSWORD})
    client.post('/omc/guardar', data={'id_ubicacion_destino': empresa['ubic']['TCA-DEST'],
                                      'contenedores_origen[]': ['TCA1' + empresa['suf']],
                                      'origenes[]': [empresa['ubic']['TCA-ORIG']]})
    html = client.get('/ubicaciones').get_data(as_text=True)
    assert '10 u. · 20 kg' in html and '75 %' in html               # 15 de 20 kg
    assert 'name="peso_maximo"' in html and 'name="volumen_maximo"' in html
    client.post('/ubicaciones/guardar', data={'id': empresa['ubic']['TCA-VOL'], 'codigo': 'TCA-VOL', 'peso_maximo': '12,5',
                                              'volumen_maximo': '1.25', 'activo': '1'})
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT peso_maximo, volumen_maximo FROM ubicaciones WHERE id = %s", (empresa['ubic']['TCA-VOL'],))
    fila = cur.fetchone()
    conn.close()
    assert (fila['peso_maximo'], fila['volumen_maximo']) == (Decimal('12.500'), Decimal('1.250'))
