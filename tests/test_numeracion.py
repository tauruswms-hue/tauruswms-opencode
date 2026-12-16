"""Numeración correlativa: dos altas simultáneas no chocan, la segunda toma el número siguiente."""

import logging
import threading

import pytest

from modules.numeracion import insertar_numerado, siguiente_numero
from tests.conftest import requires_db

ANIO = 1999      # año fuera de uso: los números de prueba no se mezclan con datos reales
SQL = "INSERT INTO inventarios_cabecera (numero, descripcion, usuario_creacion, tenant_id) VALUES (%s, %s, %s, %s)"


@pytest.fixture
def conexiones(usuario_wms):
    from modules.db_config import get_db_connection
    a, b = get_db_connection(), get_db_connection()
    yield a, b, usuario_wms['tenant_id']
    for c in (a, b):
        c.rollback()
    cur = a.cursor()
    cur.execute("DELETE FROM inventarios_cabecera WHERE numero LIKE %s", (f'INV-{ANIO}-%',))
    a.commit()
    a.close()
    b.close()


def _alta(conn, tenant):
    return insertar_numerado(conn.cursor(), 'inventario', tenant, SQL, ('Prueba numeración', 'test', tenant),
                             anio=ANIO)


@requires_db
def test_correlativo_por_prefijo(conexiones):
    a, _, tenant = conexiones
    cur = a.cursor()
    assert siguiente_numero(cur, 'inventario', tenant, ANIO) == f'INV-{ANIO}-00001'
    # un número raro con el prefijo no rompe la cuenta; el de otro año no cuenta
    cur.execute(SQL, (f'INV-{ANIO}-00007', 'x', 'test', tenant))
    cur.execute(SQL, (f'INV-{ANIO}-ABC', 'x', 'test', tenant))
    assert siguiente_numero(cur, 'inventario', tenant, ANIO) == f'INV-{ANIO}-00008'
    assert siguiente_numero(cur, 'inventario', tenant, ANIO + 1) == f'INV-{ANIO + 1}-00001'
    # dentro de la misma transacción las altas salen seguidas, sin saltos
    assert _alta(a, tenant)[0] == f'INV-{ANIO}-00008'
    assert _alta(a, tenant)[0] == f'INV-{ANIO}-00009'


@requires_db
def test_la_segunda_alta_toma_el_siguiente(conexiones, caplog):
    """B calcula el número con una foto vieja: choca con el de A y reintenta con el siguiente."""
    caplog.set_level(logging.INFO, logger='modules.numeracion')
    a, b, tenant = conexiones
    b.cursor().execute("SELECT COUNT(*) AS n FROM inventarios_cabecera")   # B toma su foto antes que A grabe
    numero_a, _ = _alta(a, tenant)
    a.commit()
    numero_b, id_b = _alta(b, tenant)
    b.commit()
    assert numero_a == f'INV-{ANIO}-00001'
    assert numero_b == f'INV-{ANIO}-00002' and id_b
    assert f'Número INV-{ANIO}-00001 tomado por otra operación' in caplog.text   # hubo reintento


@requires_db
def test_altas_simultaneas_de_verdad(conexiones):
    """B espera el bloqueo de A sobre el mismo número; cuando A confirma, B sigue con el siguiente."""
    a, b, tenant = conexiones
    b.cursor().execute("SELECT COUNT(*) AS n FROM inventarios_cabecera")
    numero_a, _ = _alta(a, tenant)            # A tiene el número sin confirmar
    resultado = {}

    def alta_b():
        try:
            resultado['b'] = _alta(b, tenant)[0]
            b.commit()
        except Exception as e:                 # pragma: no cover - se informa en el assert
            resultado['error'] = e

    hilo = threading.Thread(target=alta_b)
    hilo.start()
    hilo.join(0.5)
    assert hilo.is_alive()                     # B quedó esperando el bloqueo de A
    a.commit()
    hilo.join(10)
    assert 'error' not in resultado, resultado.get('error')
    assert (numero_a, resultado['b']) == (f'INV-{ANIO}-00001', f'INV-{ANIO}-00002')
