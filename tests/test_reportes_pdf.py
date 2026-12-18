"""Reportes en PDF: cada pestaña de Reportes se descarga también como tabla imprimible."""

import datetime
from decimal import Decimal

import pytest
from conftest import requires_db

from modules.reportes import PDF_REPORTES
from modules.reportes_pdf import _valor, generar_tabla_pdf


def test_formato_de_celdas():
    assert _valor(None) == ''
    assert _valor(datetime.date(2026, 12, 18)) == '18/12/2026'
    assert _valor(datetime.datetime(2026, 12, 18, 9, 5)) == '18/12/2026 09:05'
    assert _valor(Decimal('1234.5000')) == '1.234,5'
    assert _valor(-3.0) == '-3'
    assert _valor(12000) == '12.000'
    assert _valor('Texto & <raro>') == 'Texto & <raro>'


def test_pdf_con_varias_hojas_y_vacio():
    columnas = [('a', 'Código', 10, False), ('b', 'Cantidad', 5, True)]
    pdf = generar_tabla_pdf('Prueba', columnas, [{'a': f'X{i} & <y>', 'b': i} for i in range(120)], empresa='Empresa')
    assert pdf.startswith(b'%PDF') and b'/Count 1' not in pdf          # más de una hoja
    vacio = generar_tabla_pdf('Prueba', columnas, [])
    assert b'/Count 1' in vacio


@requires_db
@pytest.mark.parametrize('tipo', sorted(PDF_REPORTES))
def test_cada_reporte_sale_en_pdf(logged_client, tipo):
    resp = logged_client.get(f'/reportes/exportar/{tipo}/pdf')
    assert resp.status_code == 200, tipo
    assert resp.mimetype == 'application/pdf' and resp.get_data().startswith(b'%PDF')


@requires_db
def test_la_pantalla_ofrece_pdf(logged_client):
    html = logged_client.get('/reportes').get_data(as_text=True)
    assert html.count("/pdf") >= len(PDF_REPORTES)
