"""Rango Desde/Hasta de los listados, aplicado en el servidor."""

import datetime

import pytest

from modules import filtro_fechas
from modules.filtro_fechas import condicion_rango, rango_listado
from tests.conftest import requires_db

HOY = datetime.date(2026, 12, 16)


@pytest.fixture(autouse=True)
def _dias(monkeypatch):
    monkeypatch.setattr(filtro_fechas, 'dias_filtro_tenant', lambda _t: 30)


def test_por_defecto_son_los_dias_del_tenant():
    r = rango_listado({}, 1, hoy=HOY)
    assert (r['desde'], r['hasta'], r['hasta_exclusivo']) == (
        datetime.date(2026, 11, 16), HOY, datetime.date(2026, 12, 17))
    assert (r['desde_iso'], r['hasta_texto']) == ('2026-11-16', '16/12/2026')


def test_parametros_invalidos_o_invertidos():
    r = rango_listado({'desde': '2026-12-01', 'hasta': '2026-11-01'}, 1, hoy=HOY)
    assert (r['desde'], r['hasta']) == (datetime.date(2026, 11, 1), datetime.date(2026, 12, 1))
    r = rango_listado({'desde': "2026-01-01' OR 1=1", 'hasta': 'mañana'}, 1, hoy=HOY)
    assert (r['desde'], r['hasta']) == (datetime.date(2026, 11, 16), HOY)
    r = rango_listado({'hasta': '2026-06-30'}, 1, hoy=HOY)       # solo hasta: los días anteriores
    assert r['desde'] == datetime.date(2026, 5, 31)


def test_condicion_incluye_los_no_terminados():
    assert condicion_rango('r.fecha', 'r.estado', ('Confirmada', 'Anulada')) == (
        "((r.fecha >= %s AND r.fecha < %s) OR r.estado NOT IN ('Confirmada', 'Anulada'))")


@requires_db
@pytest.mark.parametrize('ruta, nota', [
    ('/recepciones', 'más las abiertas y cerradas sin confirmar'),
    ('/pedidos', 'más los que no están despachados ni anulados'),
    ('/omc', 'más las pendientes'),
    ('/inventario', 'más los abiertos y los cerrados sin ajustar'),
])
def test_los_listados_usan_el_rango(logged_client, ruta, nota):
    r = logged_client.get(f'{ruta}?desde=2026-01-05&hasta=2026-02-10')
    pagina = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Del 05/01/2026 al 10/02/2026' in pagina and nota in pagina
    assert 'value="2026-01-05"' in pagina and 'data-filtro-fecha' in pagina
