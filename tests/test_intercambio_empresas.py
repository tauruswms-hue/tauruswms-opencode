"""Intercambio y administración de empresas: cada empresa ve y recibe solo lo suyo.

Cubre las fallas de la verificación del 17/12/2026: historial por empresa, empresa
inactiva, sesión abierta de una empresa o usuario dado de baja, cambio de rol,
cantidades de pedido, registro tomado por otro proceso y validaciones del panel.
Requisito: MySQL con las tres bases. Todo lo creado se borra al final.
"""

import json
import uuid

import pytest
from conftest import requires_db
from werkzeug.security import generate_password_hash

from modules.db_config import _get_admin_connection, get_db_connection, get_intercambio_connection
from modules.intercambio import (
    _aplicar_registro_ruta,
    _condicion_tenant,
    _procesar_tabla_intercambio,
    procesar_intercambio_pedidos,
    procesar_intercambio_rutas,
)

PASSWORD = 'Test@2024!'


@pytest.fixture
def empresas():
    """Dos empresas temporales (A y B) con un usuario ADMIN cada una."""
    suf = uuid.uuid4().hex[:6].upper()
    admin = _get_admin_connection()
    cur = admin.cursor()
    datos = {}
    for k in ('A', 'B'):
        codigo = f'TIE{k}{suf}'
        cur.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", (codigo, 'Empresa ' + codigo))
        tid = cur.lastrowid
        username = f'tie{k.lower()}{suf.lower()}'
        cur.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                    "VALUES (%s, %s, 'Usuario', 'ADMIN', %s, 1)", (username, generate_password_hash(PASSWORD), tid))
        datos[k] = {'codigo': codigo, 'tenant_id': tid, 'username': username}
    admin.commit()
    yield datos
    codigos = [d['codigo'] for d in datos.values()]
    ids = [d['tenant_id'] for d in datos.values()]
    inter = get_intercambio_connection()
    ci = inter.cursor()
    for tabla in ('intercambio_rutas', 'intercambio_pedidos', 'intercambio_log'):
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s)", codigos)
    inter.commit()
    inter.close()
    wms = get_db_connection()
    cw = wms.cursor()
    for tabla in ('pedidos_detalle', 'pedidos_cabecera', 'clientes', 'transportes', 'materiales', 'rutas'):
        cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN (%s, %s)", ids)
    wms.commit()
    wms.close()
    cur = admin.cursor()
    cur.execute("DELETE FROM usuarios WHERE tenant_id IN (%s, %s)", ids)
    cur.execute("DELETE FROM tenants WHERE id IN (%s, %s)", ids)
    admin.commit()
    admin.close()


def _ruta(tenant_codigo, nombre):
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("INSERT INTO intercambio_rutas (tenant_codigo, nombre_ruta, descripcion, accion) "
               "VALUES (%s, %s, 'test', 'alta')", (tenant_codigo, nombre))
    rid = ci.lastrowid
    inter.commit()
    inter.close()
    return rid


def _registro(tabla, rid):
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute(f"SELECT * FROM {tabla} WHERE id = %s", (rid,))
    fila = ci.fetchone()
    inter.close()
    return fila


def _activo(tabla, campo, valor, activo):
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute(f"UPDATE {tabla} SET activo = %s WHERE {campo} = %s", (activo, valor))
    admin.commit()
    admin.close()


def _entrar(client, usuario):
    client.post('/login', data={'username': usuario['username'], 'password': PASSWORD})
    with client.session_transaction() as s:
        assert s.get('user_id'), 'no se pudo entrar'


@requires_db
def test_empresa_inactiva_no_recibe_registros(empresas):
    a = empresas['A']
    _activo('tenants', 'id', a['tenant_id'], 0)
    rid = _ruta(a['codigo'], 'TIE-RUTA-INACTIVA')
    procesar_intercambio_rutas()
    fila = _registro('intercambio_rutas', rid)
    assert fila['estado'] == 'error'
    assert 'inactiva' in fila['error_mensaje']
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("SELECT COUNT(*) AS n FROM rutas WHERE nombre_ruta = 'TIE-RUTA-INACTIVA'")
    assert cw.fetchone()['n'] == 0
    wms.close()


@requires_db
def test_historial_por_empresa(client, empresas):
    a, b = empresas['A'], empresas['B']
    _ruta(a['codigo'], 'TIE-RUTA-A')
    _ruta(b['codigo'], 'TIE-RUTA-B')
    _ruta(b['codigo'], '')  # queda en error ("Falta nombre_ruta")
    # Un error de B con una referencia propia: el historial lo guarda en el detalle.
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("""INSERT INTO intercambio_pedidos (tenant_codigo, nro_pedido, cliente_codigo, fecha_pedido,
                  estado_pedido, items_json, accion) VALUES (%s, 'TIE-P-B', 'TIE-CLI-SECRETO-B', '2026-12-17',
                  'Pendiente', '[]', 'alta')""", (b['codigo'],))
    inter.commit()
    procesar_intercambio_rutas()  # proceso general: una fila del historial por empresa
    procesar_intercambio_pedidos()

    ci.execute("SELECT tenant_codigo, registros_procesados, registros_error FROM intercambio_log "
               "WHERE tenant_codigo IN (%s, %s) AND modulo = 'rutas'", (a['codigo'], b['codigo']))
    filas = {f['tenant_codigo']: f for f in ci.fetchall()}
    inter.close()
    assert filas[a['codigo']]['registros_procesados'] == 1
    assert (filas[b['codigo']]['registros_procesados'], filas[b['codigo']]['registros_error']) == (1, 1)

    _entrar(client, a)
    html = client.get('/intercambio').get_data(as_text=True)
    assert 'TIE-CLI-SECRETO-B' not in html
    assert 'Falta nombre_ruta' not in html
    assert b['codigo'] not in html


@requires_db
def test_proceso_de_una_empresa_registra_historial_aunque_no_haya_registros(empresas):
    a = empresas['A']
    procesar_intercambio_rutas(tenant_id=a['tenant_id'])
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ci.execute("SELECT COUNT(*) AS n FROM intercambio_log WHERE tenant_codigo = %s AND modulo = 'rutas'",
               (a['codigo'],))
    assert ci.fetchone()['n'] == 1
    inter.close()


@requires_db
def test_pedido_con_cantidad_no_positiva_queda_en_error(empresas):
    a = empresas['A']
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, tenant_id) VALUES ('TIE-CLI', 'Cliente', 1, %s)",
               (a['tenant_id'],))
    cw.execute("INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id) "
               "VALUES ('TIE-MAT', 'Material', 'ninguna', 'fifo', 1, %s)", (a['tenant_id'],))
    wms.commit()
    wms.close()
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ids = []
    for nro, cantidad in (('TIE-P-NEG', -5), ('TIE-P-CERO', 0)):
        ci.execute("""INSERT INTO intercambio_pedidos (tenant_codigo, nro_pedido, cliente_codigo, fecha_pedido,
                      estado_pedido, items_json, accion) VALUES (%s, %s, 'TIE-CLI', '2026-12-17', 'Pendiente', %s, 'alta')""",
                   (a['codigo'], nro, json.dumps([{'material_codigo': 'TIE-MAT', 'cantidad': cantidad}])))
        ids.append(ci.lastrowid)
    inter.commit()
    inter.close()
    procesar_intercambio_pedidos(tenant_id=a['tenant_id'])
    for rid in ids:
        fila = _registro('intercambio_pedidos', rid)
        assert fila['estado'] == 'error' and 'mayor a 0' in fila['error_mensaje']


@requires_db
def test_pedido_toma_la_logistica_del_cliente_y_entra_pendiente(empresas):
    """Intercambio no tomaba la ruta y el transporte del cliente, y aceptaba cualquier estado_pedido."""
    a = empresas['A']
    wms = get_db_connection()
    cw = wms.cursor()
    cw.execute("INSERT INTO rutas (nombre_ruta, activo, tenant_id) VALUES ('TIE-RUTA-CLI', 1, %s)", (a['tenant_id'],))
    id_ruta = cw.lastrowid
    cw.execute("INSERT INTO transportes (codigo, razonsocial, activo, tenant_id) VALUES ('TIE-TR', 'T', 1, %s)",
               (a['tenant_id'],))
    id_tr = cw.lastrowid
    cw.execute("INSERT INTO clientes (codigo, razonsocial, activo, id_ruta, id_transporte_predeterminado, tenant_id) "
               "VALUES ('TIE-CLI', 'Cliente', 1, %s, %s, %s)", (id_ruta, id_tr, a['tenant_id']))
    cw.execute("INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id) "
               "VALUES ('TIE-MAT', 'Material', 'ninguna', 'fifo', 1, %s)", (a['tenant_id'],))
    wms.commit()
    inter = get_intercambio_connection()
    ci = inter.cursor()
    ids = {}
    for nro, estado in (('TIE-P-OK', 'Pendiente'), ('TIE-P-DESP', 'Despachado')):
        ci.execute("""INSERT INTO intercambio_pedidos (tenant_codigo, nro_pedido, cliente_codigo, fecha_pedido,
                      estado_pedido, items_json, accion) VALUES (%s, %s, 'TIE-CLI', '2026-12-17', %s, %s, 'alta')""",
                   (a['codigo'], nro, estado, json.dumps([{'material_codigo': 'TIE-MAT', 'cantidad': 2}])))
        ids[nro] = ci.lastrowid
    inter.commit()
    inter.close()
    procesar_intercambio_pedidos(tenant_id=a['tenant_id'])
    assert _registro('intercambio_pedidos', ids['TIE-P-OK'])['estado'] == 'procesado'
    fila = _registro('intercambio_pedidos', ids['TIE-P-DESP'])
    assert fila['estado'] == 'error' and "estado_pedido 'Despachado' no es válido" in fila['error_mensaje']
    wms.commit()
    cw.execute("SELECT estado, id_ruta, id_transporte FROM pedidos_cabecera WHERE nro_pedido = 'TIE-P-OK' "
               "AND tenant_id = %s", (a['tenant_id'],))
    assert cw.fetchone() == {'estado': 'Pendiente', 'id_ruta': id_ruta, 'id_transporte': id_tr}
    cw.execute("SELECT COUNT(*) AS n FROM pedidos_cabecera WHERE nro_pedido = 'TIE-P-DESP' AND tenant_id = %s",
               (a['tenant_id'],))
    assert cw.fetchone()['n'] == 0
    wms.close()


@requires_db
def test_registro_tomado_por_otro_proceso_no_se_aplica_dos_veces(empresas):
    """Si otro proceso ya aplicó el registro (botón y tarea programada a la vez), se saltea."""
    a = empresas['A']
    primero = _ruta(a['codigo'], 'TIE-RUTA-1')
    segundo = _ruta(a['codigo'], 'TIE-RUTA-2')
    aplicados = []

    def aplicar(reg, conn_wms, cursor_wms, cursor_admin):
        aplicados.append(reg['id'])
        if reg['id'] == primero:
            # Mientras tanto, "otro proceso" aplica el segundo registro.
            otro = get_intercambio_connection()
            co = otro.cursor()
            co.execute("UPDATE intercambio_rutas SET estado = 'procesado' WHERE id = %s", (segundo,))
            otro.commit()
            otro.close()
        return _aplicar_registro_ruta(reg, conn_wms, cursor_wms, cursor_admin)

    _procesar_tabla_intercambio('intercambio_rutas', 'id_ruta_wms', aplicar, 'rutas', tenant_id=a['tenant_id'])
    assert aplicados == [primero]


@requires_db
def test_pantalla_sin_empresa_no_muestra_nada():
    admin = _get_admin_connection()
    assert _condicion_tenant(admin.cursor(), 999999999) == ("1=0", [])
    admin.close()


@requires_db
@pytest.mark.parametrize('baja', ['empresa', 'usuario'])
def test_baja_corta_la_sesion_abierta(client, empresas, baja):
    a = empresas['A']
    _entrar(client, a)
    assert client.get('/intercambio').status_code == 200
    if baja == 'empresa':
        _activo('tenants', 'id', a['tenant_id'], 0)
    else:
        _activo('usuarios', 'username', a['username'], 0)
    resp = client.get('/intercambio')
    assert resp.status_code == 302 and '/login' in resp.headers['Location']
    with client.session_transaction() as s:
        assert 'user_id' not in s
        assert any('desactivad' in m for _, m in s.get('_flashes', []))


@requires_db
def test_cambio_de_rol_aplica_sin_volver_a_entrar(client, empresas):
    a = empresas['A']
    _entrar(client, a)
    assert client.get('/intercambio').status_code == 200
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT nombre FROM roles WHERE nombre = 'OPERADOR'")
    if not cur.fetchone():
        admin.close()
        pytest.skip('No existe el rol OPERADOR')
    cur.execute("SELECT 1 FROM roles_rutas WHERE rol = 'OPERADOR' AND (ruta LIKE '/intercambio%%' OR ruta = '*')")
    if cur.fetchone():
        admin.close()
        pytest.skip('OPERADOR tiene acceso a Intercambio en esta base')
    cur.execute("UPDATE usuarios SET rol = 'OPERADOR' WHERE username = %s", (a['username'],))
    admin.commit()
    admin.close()
    resp = client.get('/intercambio')
    assert resp.status_code == 302 and '/intercambio' not in resp.headers['Location']
    with client.session_transaction() as s:
        assert s['rol'] == 'OPERADOR'


# ---------------------------------------------------------------- panel admin

def _flashes(client):
    with client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', [])]
        s['_flashes'] = []
    return mensajes


@requires_db
def test_panel_empresa_sin_nombre(admin_logged_client):
    codigo = 'TIESN' + uuid.uuid4().hex[:6].upper()
    admin_logged_client.post('/admin/tenants/guardar', data={'codigo': codigo, 'nombre': '  '})
    assert any('nombre de la empresa es obligatorio' in m for m in _flashes(admin_logged_client))
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT COUNT(*) AS n FROM tenants WHERE codigo = %s", (codigo,))
    assert cur.fetchone()['n'] == 0
    admin.close()


@requires_db
def test_panel_usuario_sin_nombre_de_usuario(admin_logged_client, empresas):
    a = empresas['A']
    admin_logged_client.post('/admin/usuarios/guardar', data={
        'tenant_id': a['tenant_id'], 'username': '  ', 'password': PASSWORD, 'nombre': 'Sin usuario', 'rol': 'OPERADOR'})
    assert any('obligatorios' in m for m in _flashes(admin_logged_client))
    admin = _get_admin_connection()
    cur = admin.cursor()
    cur.execute("SELECT COUNT(*) AS n FROM usuarios WHERE tenant_id = %s", (a['tenant_id'],))
    assert cur.fetchone()['n'] == 1  # solo el usuario del fixture
    admin.close()


@requires_db
def test_panel_empresa_inexistente(admin_logged_client):
    from admin import app as admin_app
    from modules.admin import encode_id
    with admin_app.test_request_context():
        cifrado = encode_id(999999999)
    resp = admin_logged_client.get('/admin/tenants/ver/' + cifrado)
    assert resp.status_code == 302
    assert any('no existe' in m for m in _flashes(admin_logged_client))
    admin_logged_client.post('/admin/tenants/guardar', data={'id': '999999999', 'nombre': 'X'})
    assert any('no existe' in m for m in _flashes(admin_logged_client))
    admin_logged_client.post('/admin/usuarios/guardar', data={
        'tenant_id': '999999999', 'username': 'tie_sin_empresa', 'password': PASSWORD, 'nombre': 'X', 'rol': 'OPERADOR'})
    assert any('no existe' in m for m in _flashes(admin_logged_client))


@requires_db
def test_panel_usuario_en_empresa_inactiva_avisa(admin_logged_client, empresas):
    b = empresas['B']
    _activo('tenants', 'id', b['tenant_id'], 0)
    admin_logged_client.post('/admin/usuarios/guardar', data={
        'tenant_id': b['tenant_id'], 'username': b['username'] + 'x', 'password': PASSWORD,
        'nombre': 'Nuevo', 'rol': 'OPERADOR'})
    assert any('no podrá entrar hasta activarla' in m for m in _flashes(admin_logged_client))
