"""Reserva de contenedores para una OMC: dos operaciones simultáneas no reservan el mismo stock."""

import datetime
import threading
import uuid

import pytest

from modules.omc import ContenedorOcupado, reservar_contenedor
from tests.conftest import requires_db

PREFIJO = 'ZZR'


def _codigo():
    return PREFIJO + uuid.uuid4().hex[:7].upper()


@pytest.fixture
def contenedor(usuario_wms):
    """Un contenedor con dos materiales disponibles (10 y 5) en una ubicación de picking."""
    from modules.db_config import get_db_connection
    tenant = usuario_wms['tenant_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO tipoubicacion (descripcion, soporte_picking, tenant_id) VALUES (%s, 1, %s)",
                (_codigo(), tenant))
    tipo = cur.lastrowid
    cur.execute("""INSERT INTO ubicaciones (codigo, tipoubicacion, capacidad_maxima, ocupado, orden_picking, activo, tenant_id)
                   VALUES (%s, %s, 0, 0, 0, 1, %s)""", (_codigo(), tipo, tenant))
    ubicacion = cur.lastrowid
    cont = _codigo()[:10]
    materiales = []
    for cantidad in (10, 5):
        cur.execute("INSERT INTO materiales (codigo, nombre, activo, tenant_id) VALUES (%s, 'Material de prueba', 1, %s)",
                    (_codigo(), tenant))
        materiales.append(cur.lastrowid)
        cur.execute("""INSERT INTO stockcontable (Ubicacion, Material, Lote, TipoStock, StockTotal, StockDisponible,
                                                  IDContenedor, tenant_id)
                       VALUES (%s, %s, 'UNICO', 'Libre Venta', %s, %s, %s, %s)""",
                    (ubicacion, cur.lastrowid, cantidad, cantidad, cont, tenant))
    conn.commit()
    yield {'cont': cont, 'ubicacion': ubicacion, 'tenant': tenant}
    conn.rollback()
    cur = conn.cursor()
    cur.execute("DELETE FROM stockcontable WHERE IDContenedor = %s", (cont,))
    cur.execute("DELETE FROM materiales WHERE codigo LIKE %s", (PREFIJO + '%',))
    cur.execute("DELETE FROM ubicaciones WHERE id = %s", (ubicacion,))
    cur.execute("DELETE FROM tipoubicacion WHERE id = %s", (tipo,))
    conn.commit()
    conn.close()


def _reservar(conn, c):
    return reservar_contenedor(conn.cursor(), c['cont'], c['ubicacion'], 'test', datetime.datetime.now(), c['tenant'])


def _stock(conn, c):
    conn.commit()
    cur = conn.cursor()
    cur.execute("SELECT SUM(StockDisponible) AS disp, SUM(StockSaliendo) AS sal FROM stockcontable "
                "WHERE IDContenedor = %s", (c['cont'],))
    fila = cur.fetchone()
    return float(fila['disp']), float(fila['sal'])


@requires_db
def test_reserva_todo_el_disponible_y_no_dos_veces(contenedor):
    from modules.db_config import get_db_connection
    conn = get_db_connection()
    try:
        filas = _reservar(conn, contenedor)
        assert sorted(float(f['cantidad']) for f in filas) == [5.0, 10.0]
        conn.commit()
        assert _stock(conn, contenedor) == (0.0, 15.0)
        with pytest.raises(ContenedorOcupado, match='ya tiene un movimiento en curso'):
            _reservar(conn, contenedor)
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_dos_reservas_simultaneas(contenedor):
    """B lee el contenedor libre, espera el bloqueo de A y, cuando A confirma, lo encuentra ocupado."""
    from modules.db_config import get_db_connection
    a, b = get_db_connection(), get_db_connection()
    try:
        # B ya miró el stock (como hace la validación del pedido) antes de que A reserve
        cur_b = b.cursor()
        cur_b.execute("SELECT SUM(StockDisponible) AS disp FROM stockcontable WHERE IDContenedor = %s",
                      (contenedor['cont'],))
        assert float(cur_b.fetchone()['disp']) == 15.0
        _reservar(a, contenedor)                  # A reserva y todavía no confirma
        resultado = {}

        def reserva_b():
            try:
                resultado['filas'] = _reservar(b, contenedor)
            except Exception as e:
                resultado['error'] = e

        hilo = threading.Thread(target=reserva_b)
        hilo.start()
        hilo.join(0.5)
        assert hilo.is_alive()                    # B espera el bloqueo de A
        a.commit()
        hilo.join(10)
        assert isinstance(resultado.get('error'), ContenedorOcupado), resultado
        b.rollback()
        assert _stock(a, contenedor) == (0.0, 15.0)   # reservado una sola vez
    finally:
        a.rollback()
        b.rollback()
        a.close()
        b.close()
