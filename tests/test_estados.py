"""Cambios de estado protegidos (modules/estados.py) y opciones del servidor de desarrollo."""

import uuid

import pytest

from modules.bootstrap import opciones_servidor_desarrollo
from tests.conftest import requires_db

# --- Servidor de desarrollo: el depurador nunca queda abierto a la red ---

@pytest.mark.parametrize('app_env, debug_env, host_env, esperado', [
    ('development', None, None, {'host': '0.0.0.0', 'debug': False}),       # sin pedirlo, sin debug
    ('development', '1', None, {'host': '127.0.0.1', 'debug': True}),       # con debug, solo localhost
    ('development', '1', '0.0.0.0', {'host': '127.0.0.1', 'debug': True}),  # aunque se pida la red
    ('production', '1', None, {'host': '0.0.0.0', 'debug': False}),         # nunca en producción
    ('development', '0', '127.0.0.1', {'host': '127.0.0.1', 'debug': False}),
])
def test_opciones_servidor_desarrollo(monkeypatch, app_env, debug_env, host_env, esperado):
    for nombre, valor in (('TAURUS_DEBUG', debug_env), ('TAURUS_HOST', host_env)):
        if valor is None:
            monkeypatch.delenv(nombre, raising=False)
        else:
            monkeypatch.setenv(nombre, valor)
    assert opciones_servidor_desarrollo(app_env, 5000) == {**esperado, 'port': 5000}


def test_las_apps_no_fijan_debug():
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for archivo in ('app.py', 'admin.py', 'schema_app.py'):
        with open(os.path.join(raiz, archivo), encoding='utf-8') as f:
            assert 'debug=True' not in f.read(), archivo


# --- tomar_estado con dos conexiones reales ---

@pytest.fixture
def documento():
    """Una tabla propia con un documento Pendiente (y otro de otra empresa)."""
    from modules.db_config import get_db_connection
    tabla = 'zz_estados_' + uuid.uuid4().hex[:8]
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(f"CREATE TABLE {tabla} (id INT PRIMARY KEY, estado VARCHAR(20), usuario VARCHAR(20), "
                f"tenant_id INT) ENGINE=InnoDB")
    cur.execute(f"INSERT INTO {tabla} VALUES (1, 'Pendiente', NULL, 1), (2, 'Pendiente', NULL, 2)")
    conn.commit()
    yield tabla
    cur.execute(f"DROP TABLE {tabla}")
    conn.commit()
    conn.close()


@requires_db
def test_solo_el_primero_toma_el_documento(documento):
    from modules.db_config import get_db_connection
    from modules.estados import tomar_estado
    web, movil = get_db_connection(), get_db_connection()
    try:
        cw, cm = web.cursor(), movil.cursor()
        # los dos leen el documento Pendiente (el control que hacen hoy las pantallas)
        for c in (cw, cm):
            c.execute(f"SELECT estado FROM {documento} WHERE id = 1")
            assert c.fetchone()['estado'] == 'Pendiente'
        assert tomar_estado(cw, documento, 'id', 1, 'Pendiente', 'Confirmada', 1, usuario='web')
        web.commit()
        # el segundo ya no lo encuentra Pendiente, aunque lo haya leído así
        assert not tomar_estado(cm, documento, 'id', 1, 'Pendiente', 'Anulada', 1, usuario='movil')
        movil.rollback()
        cw.execute(f"SELECT estado, usuario FROM {documento} WHERE id = 1")
        assert cw.fetchone() == {'estado': 'Confirmada', 'usuario': 'web'}
    finally:
        web.close()
        movil.close()


@requires_db
def test_tomar_estado_respeta_la_empresa_y_los_estados(documento):
    from modules.db_config import get_db_connection
    from modules.estados import EstadoCambiado, exigir_estado, tomar_estado
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        assert not tomar_estado(cur, documento, 'id', 2, 'Pendiente', 'Confirmada', 1)   # de otra empresa
        assert tomar_estado(cur, documento, 'id', 2, ('Abierta', 'Pendiente'), 'Confirmada', None)
        with pytest.raises(EstadoCambiado, match='ya fue cerrada'):
            exigir_estado(cur, documento, 'id', 2, 'Pendiente', 'Anulada', None, mensaje='ya fue cerrada')
        conn.rollback()
    finally:
        conn.close()
