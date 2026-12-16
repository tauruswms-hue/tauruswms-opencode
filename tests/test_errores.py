"""Errores inesperados: al log con traceback y código; al usuario, un mensaje sin detalles internos."""

import logging
import re

import pymysql
from flask import Flask

from modules.batch_utils import DatoInvalido
from modules.bootstrap import register_error_handlers
from modules.errores import error_archivo, error_interno, razon_fila

DETALLE_BD = "Unknown column 'password_hash' in 'field list'"


def _falla():
    raise pymysql.err.OperationalError(1054, DETALLE_BD)


def test_error_interno_registra_el_traceback_y_no_muestra_el_detalle(caplog):
    caplog.set_level(logging.ERROR, logger='taurus.errores')
    try:
        _falla()
    except Exception as e:
        mensaje = error_interno('No se pudo guardar el cliente', e)
    assert DETALLE_BD not in mensaje
    assert mensaje.startswith('No se pudo guardar el cliente: ocurrió un error inesperado (código ')
    ref = re.search(r'código ([0-9A-F]{8})', mensaje).group(1)
    registro = caplog.records[-1]
    assert ref in registro.getMessage() and registro.exc_info
    assert DETALLE_BD in caplog.text            # el detalle queda en el log


def test_violaciones_de_integridad_se_explican():
    duplicado = pymysql.err.IntegrityError(1062, "Duplicate entry 'X' for key 'uk_clientes_codigo_tenant'")
    en_uso = pymysql.err.IntegrityError(1451, 'Cannot delete or update a parent row: a foreign key constraint fails')
    assert error_interno('No se pudo guardar', duplicado) == 'No se pudo guardar: ya existe un registro con esos datos.'
    assert error_interno('No se pudo eliminar la zona', en_uso) == (
        'No se pudo eliminar la zona: está en uso por otros registros y no se puede eliminar.')


def test_razon_de_fila_y_lectura_de_archivo():
    assert razon_fila(DatoInvalido('Código: es obligatorio.')) == 'Código: es obligatorio.'
    assert razon_fila(ValueError('CUIT inválido')) == 'CUIT inválido'
    try:
        _falla()
    except Exception as e:
        razon = razon_fila(e)
    assert DETALLE_BD not in razon and 'código' in razon

    assert error_archivo(ValueError('El JSON debe ser un array de objetos')) == (
        'Error al leer el archivo: El JSON debe ser un array de objetos')
    assert 'UTF-8' in error_archivo(UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'invalid start byte'))
    assert error_archivo(KeyError('xl/workbook.xml')) == (
        'Error al leer el archivo: verifique que sea un CSV, JSON o XLSX válido.')


def _app_que_falla():
    app = Flask(__name__)
    app.config['PROPAGATE_EXCEPTIONS'] = False

    @app.route('/api/v1/falla')
    @app.route('/pantalla')
    def falla():
        _falla()

    register_error_handlers(app, logging.getLogger('test'), template='no-existe.html')
    return app


def test_error_500_con_codigo_y_json_en_la_api(caplog, monkeypatch):
    import modules.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, 'render_error', lambda _t, codigo, mensaje, detalle: (f'{mensaje}|{detalle}', codigo))
    caplog.set_level(logging.ERROR, logger='test')
    cliente = _app_que_falla().test_client()

    r = cliente.get('/api/v1/falla')
    assert r.status_code == 500
    error = r.get_json()['error']
    assert DETALLE_BD not in error
    ref = re.search(r'código ([0-9A-F]{8})', error).group(1)
    assert ref in caplog.text and DETALLE_BD in caplog.text

    r = cliente.get('/pantalla')
    assert r.status_code == 500 and 'Error interno del servidor|' in r.get_data(as_text=True)
    assert DETALLE_BD not in r.get_data(as_text=True)


class _ConexionRota:
    """Conexión cuya primera consulta falla con un error de la base."""

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, *_a, **_k):
        _falla()

    def rollback(self):
        pass

    def close(self):
        pass


def test_la_pantalla_no_muestra_el_error_de_la_base(logged_client, monkeypatch, caplog):
    import modules.categorias as categorias
    monkeypatch.setattr(categorias, 'get_db_connection', lambda: _ConexionRota())
    caplog.set_level(logging.ERROR, logger='taurus.errores')
    logged_client.post('/categorias/eliminar/1')
    with logged_client.session_transaction() as s:
        mensajes = [m for _, m in s.get('_flashes', []) if not m.startswith('Bienvenido')]
    assert len(mensajes) == 1
    assert mensajes[0].startswith('No se pudo inactivar la categoría: ocurrió un error inesperado')
    assert DETALLE_BD not in mensajes[0] and DETALLE_BD in caplog.text
    assert '/categorias/eliminar/1' in caplog.text     # el log dice dónde pasó
