"""Tipos de almacenamiento: alta, validaciones, código en mayúsculas, estado, baja, sugeridos e importación."""

import csv
import io
import uuid

import pytest

from tests.conftest import requires_db

PREFIJO = 'ZZTA'   # los códigos de prueba empiezan así, para poder limpiarlos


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
    cur.execute("DELETE FROM ubicaciones WHERE codigo LIKE %s", (PREFIJO + '%',))
    cur.execute("DELETE FROM tipos_almacenamiento WHERE codigo LIKE %s", (PREFIJO + '%',))
    conn.commit()
    conn.close()


def _flashes(client):
    with client.session_transaction() as s:
        # sin el saludo que deja el login
        mensajes = [m for _, m in s.get('_flashes', []) if not m.startswith('Bienvenido')]
        s['_flashes'] = []
    return mensajes


def _tipo(conn, codigo):
    conn.commit()  # refresca el snapshot de la transacción
    cur = conn.cursor()
    cur.execute("SELECT * FROM tipos_almacenamiento WHERE codigo = %s", (codigo,))
    return cur.fetchone()


def _guardar(client, **datos):
    datos.setdefault('nombre', 'Tipo de prueba')
    client.post('/tipos-almacenamiento/guardar', data=datos)
    return _flashes(client)


def _ubicacion(conn, tenant, id_tipo):
    cur = conn.cursor()
    cur.execute("""INSERT INTO ubicaciones (codigo, id_tipo_almacenamiento, capacidad_maxima, ocupado, orden_picking, tenant_id)
                   VALUES (%s, %s, 0, 0, 0, %s)""", (_codigo(), id_tipo, tenant))
    conn.commit()


def _importar(client, contenido):
    r = client.post('/tipos-almacenamiento/importar', data={
        'archivo': (io.BytesIO(contenido.encode('utf-8')), 'tipos.csv')}, content_type='multipart/form-data')
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


@requires_db
def test_alta_en_mayusculas_y_sin_espacios(logged_client, wms, usuario_wms):
    codigo = _codigo()
    assert _guardar(logged_client, codigo=f'  {codigo.lower()}  ', nombre='  Rack selectivo  ',
                    descripcion='  Acceso directo  ', automatizado='on', activo='1') == [
        'Tipo de almacenamiento guardado correctamente.']
    t = _tipo(wms, codigo)
    assert (t['codigo'], t['nombre'], t['descripcion']) == (codigo, 'Rack selectivo', 'Acceso directo')
    assert t['automatizado'] and t['activo'] and t['tenant_id'] == usuario_wms['tenant_id']

    assert _guardar(logged_client, id=t['id'], codigo=codigo, nombre='Rack', descripcion='') == [
        'Tipo de almacenamiento guardado correctamente.']
    t = _tipo(wms, codigo)
    assert (t['nombre'], t['descripcion']) == ('Rack', None) and not t['automatizado'] and t['activo']


@requires_db
@pytest.mark.parametrize('datos, mensaje', [
    ({'codigo': '   '}, 'Código: es obligatorio.'),
    ({'nombre': '   '}, 'Nombre: es obligatorio.'),
    ({'codigo': PREFIJO + 'X' * 20}, 'Código: admite hasta 20 caracteres.'),
    ({'nombre': 'n' * 101}, 'Nombre: admite hasta 100 caracteres.'),
    ({'descripcion': 'd' * 201}, 'Descripción: admite hasta 200 caracteres.'),
    ({'id': 'abc'}, 'Tipo de almacenamiento inválido.'),
    ({'id': '999999999'}, 'El tipo de almacenamiento que se intenta modificar no existe.'),
])
def test_datos_invalidos_no_se_guardan(logged_client, wms, datos, mensaje):
    codigo = _codigo()
    assert _guardar(logged_client, **{'codigo': codigo, **datos}) == [mensaje]
    assert _tipo(wms, codigo) is None


@requires_db
def test_codigo_repetido_se_rechaza(logged_client, wms):
    codigo, otro = _codigo(), _codigo()
    _guardar(logged_client, codigo=codigo)
    _guardar(logged_client, codigo=otro)
    assert _guardar(logged_client, codigo=f' {codigo.lower()} ') == [
        f'Ya existe un tipo de almacenamiento con el código "{codigo}".']
    assert _guardar(logged_client, id=_tipo(wms, otro)['id'], codigo=codigo) == [
        f'Ya existe un tipo de almacenamiento con el código "{codigo}".']
    # Guardar el mismo con su código sí se puede; el nombre puede repetirse
    assert _guardar(logged_client, id=_tipo(wms, codigo)['id'], codigo=codigo) == [
        'Tipo de almacenamiento guardado correctamente.']


@requires_db
def test_estado_e_inactivacion(logged_client, wms, usuario_wms):
    codigo = _codigo()
    _guardar(logged_client, codigo=codigo, activo='1')
    tid = _tipo(wms, codigo)['id']
    _ubicacion(wms, usuario_wms['tenant_id'], tid)
    _ubicacion(wms, usuario_wms['tenant_id'], tid)

    mensajes = _guardar(logged_client, id=tid, codigo=codigo, activo='0')
    assert mensajes[0] == 'Tipo de almacenamiento guardado correctamente.'
    assert 'quedó inactivo' in mensajes[1] and '2 ubicaciones, que lo conservan.' in mensajes[1]
    assert not _tipo(wms, codigo)['activo']
    # Editar sin el dato del estado lo conserva; Estado: Activo lo reactiva
    assert _guardar(logged_client, id=tid, codigo=codigo) == ['Tipo de almacenamiento guardado correctamente.']
    assert not _tipo(wms, codigo)['activo']
    _guardar(logged_client, id=tid, codigo=codigo, activo='1')
    _guardar(logged_client, id=tid, codigo=codigo)
    assert _tipo(wms, codigo)['activo']

    html = logged_client.get('/tipos-almacenamiento').get_data(as_text=True)
    lista = html[html.index('id="form_activo"'):]
    lista = lista[:lista.index('</select>')]
    assert '<option value="1">Activo</option>' in lista and '<option value="0">Inactivo</option>' in lista


@requires_db
def test_eliminar(logged_client, wms, usuario_wms):
    libre, en_uso = _codigo(), _codigo()
    _guardar(logged_client, codigo=libre)
    _guardar(logged_client, codigo=en_uso)
    _ubicacion(wms, usuario_wms['tenant_id'], _tipo(wms, en_uso)['id'])

    logged_client.post(f'/tipos-almacenamiento/eliminar/{_tipo(wms, en_uso)["id"]}')
    assert _flashes(logged_client) == [
        f'No se puede eliminar el tipo "{en_uso}": tiene 1 ubicación asignada. Se puede inactivar desde su edición.']
    logged_client.post(f'/tipos-almacenamiento/eliminar/{_tipo(wms, libre)["id"]}')
    assert _flashes(logged_client) == ['Tipo de almacenamiento eliminado.'] and _tipo(wms, libre) is None
    logged_client.post('/tipos-almacenamiento/eliminar/999999999')
    assert _flashes(logged_client) == ['Tipo de almacenamiento no encontrado.']


@requires_db
def test_tipos_sugeridos(logged_client, wms, usuario_wms):
    """Carga los tipos habituales en un tenant nuevo, sin pisar los códigos que ya existen."""
    from modules.tipos_almacenamiento import SUGERIDOS
    codigos = [s[0] for s in SUGERIDOS]
    marcas = ','.join(['%s'] * len(codigos))
    cur = wms.cursor()
    cur.execute(f"SELECT codigo FROM tipos_almacenamiento WHERE tenant_id = %s AND codigo IN ({marcas})",
                (usuario_wms['tenant_id'], *codigos))
    antes = {f['codigo'] for f in cur.fetchall()}
    try:
        logged_client.post('/tipos-almacenamiento/sugeridos')
        mensajes = _flashes(logged_client)
        if antes:
            assert (mensajes[0].startswith('Se cargaron ')
                    and f'; {len(antes)} ya existían.' in mensajes[0]) \
                or mensajes == ['Ya estaban cargados todos los tipos sugeridos.']
        else:
            assert mensajes == [f'Se cargaron {len(SUGERIDOS)} tipos de almacenamiento sugeridos.']

        wms.commit()   # refresca el snapshot: los tipos los insertó la app en otra conexión
        cur.execute(f"SELECT codigo, automatizado FROM tipos_almacenamiento WHERE tenant_id = %s AND codigo IN ({marcas})",
                    (usuario_wms['tenant_id'], *codigos))
        filas = {f['codigo']: f['automatizado'] for f in cur.fetchall()}
        assert set(codigos) <= set(filas)
        assert filas['VLM'] and filas['CARR'] and not filas['RACK']

        # Un segundo clic no duplica nada
        logged_client.post('/tipos-almacenamiento/sugeridos')
        assert _flashes(logged_client) == ['Ya estaban cargados todos los tipos sugeridos.']
    finally:
        # Solo se borran los que agregó este test, para no tocar los del tenant
        nuevos = [c for c in codigos if c not in antes]
        if nuevos:
            cur.execute(f"DELETE FROM tipos_almacenamiento WHERE tenant_id = %s AND codigo IN ({','.join(['%s'] * len(nuevos))})",
                        (usuario_wms['tenant_id'], *nuevos))
            wms.commit()


@requires_db
def test_importar_y_exportar(logged_client, wms):
    sin_estado, activo, inactivo, automatico, larga = (_codigo() for _ in range(5))
    resultado = _importar(logged_client, '\n'.join([
        'codigo,nombre,descripcion,automatizado,activo',
        f'  {sin_estado.lower()}  ,  Sin estado  ,,,',
        f'{activo},Activo,Algo,0,1',
        f'{inactivo},Inactivo,,,0',
        f'{automatico},Automático,,1,1',
        f'{larga},{"n" * 101},,,',
        f'{activo},Repetido,,0,1',
        ',Sin código,,,',
    ]))
    assert resultado['insertados'] == 4 and resultado['omitidos'] == [activo]
    assert [(e['fila'], e['razon']) for e in resultado['errores']] == [
        (5, 'Nombre: admite hasta 100 caracteres.'), (7, 'Código y Nombre son obligatorios')]
    t = _tipo(wms, sin_estado)
    assert t['activo'] and t['nombre'] == 'Sin estado' and not t['automatizado']
    assert _tipo(wms, activo)['activo'] and not _tipo(wms, inactivo)['activo'] and _tipo(wms, automatico)['automatizado']

    exportado = logged_client.get('/tipos-almacenamiento/exportar/csv').get_data(as_text=True).lstrip('﻿')
    filas = {f['codigo']: (f['automatizado'], f['activo']) for f in csv.DictReader(io.StringIO(exportado))}
    assert filas[sin_estado] == ('0', '1') and filas[inactivo] == ('0', '0') and filas[automatico] == ('1', '1')
    resultado = _importar(logged_client, exportado)                  # y se puede volver a importar
    assert resultado['insertados'] == 0 and resultado['errores'] == []


@requires_db
@pytest.mark.parametrize('formato', ['csv', 'json', 'xlsx'])
def test_la_plantilla_se_puede_importar(logged_client, wms, formato):
    plantilla = logged_client.get(f'/tipos-almacenamiento/plantilla/{formato}')
    r = logged_client.post('/tipos-almacenamiento/importar', data={
        'archivo': (io.BytesIO(plantilla.data), f'plantilla.{formato}')}, content_type='multipart/form-data')
    resultado = r.get_json()
    assert resultado['insertados'] + len(resultado['omitidos']) == 1 and resultado['errores'] == []


def test_operador_administra_tipos_de_almacenamiento():
    from modules.schema_generator import ROUTES_OPERADOR
    for ruta in ('', '/guardar', '/eliminar/*', '/sugeridos', '/importar', '/exportar/*', '/plantilla/*'):
        assert '/tipos-almacenamiento' + ruta in ROUTES_OPERADOR
