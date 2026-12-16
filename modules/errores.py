"""Errores inesperados: se registran en el log del servidor y el usuario ve un mensaje genérico.

El texto de una excepción puede traer detalles de la base (tablas, columnas,
valores, la consulta) que no deben llegar a la pantalla ni a un cliente de la
API. Cada error inesperado se registra con su traceback y un código de
referencia corto; el usuario ve ese mismo código, así un error reportado en QA
se encuentra en el log buscando el código.

Los errores de negocio (`DatoInvalido`, `ValueError`, `EstadoCambiado`) se
siguen mostrando tal cual: sus mensajes están escritos para el usuario.
"""

import logging
import uuid

logger = logging.getLogger('taurus.errores')

# Violaciones de integridad que tienen una explicación para el usuario:
# (mysql, postgresql, sqlserver) -> mensaje
_DUPLICADO = 'Ya existe un registro con esos datos.'
_EN_USO = 'Está en uso por otros registros y no se puede eliminar.'
_REFERENCIA = 'Hace referencia a un dato que no existe.'
_CODIGOS_MYSQL = {1062: _DUPLICADO, 1451: _EN_USO, 1452: _REFERENCIA}
_CODIGOS_SQLSERVER = {2627: _DUPLICADO, 2601: _DUPLICADO, 547: _EN_USO}
_CODIGOS_PG = {'23505': _DUPLICADO, '23503': _EN_USO}


def _mensaje_integridad(exc):
    """Mensaje para el usuario si `exc` es una violación de clave única o foránea; si no, None."""
    if 'Integrity' not in type(exc).__name__:
        return None
    pgcode = getattr(exc, 'pgcode', None) or getattr(getattr(exc, 'orig', None), 'pgcode', None)
    if pgcode:
        return _CODIGOS_PG.get(pgcode)
    args = getattr(exc, 'args', ())
    codigo = args[0] if args else None
    return _CODIGOS_MYSQL.get(codigo) or _CODIGOS_SQLSERVER.get(codigo)


def _contexto():
    """Usuario, tenant y ruta del request en curso, para el log."""
    try:
        from flask import has_request_context, request, session
        if not has_request_context():
            return ''
        usuario = session.get('username') or session.get('nombre') or '-'
        return f' [{request.method} {request.path} usuario={usuario} tenant={session.get("tenant_id")}]'
    except Exception:   # el log nunca debe tapar el error original
        return ''


def nueva_referencia():
    return uuid.uuid4().hex[:8].upper()


def error_interno(accion, exc=None):
    """Registra el error con su traceback y devuelve el mensaje para el usuario.

    `accion` dice qué falló, como lo leería el usuario ("No se pudo guardar el
    cliente"). Llamarla dentro del `except`, así el log incluye el traceback.
    """
    integridad = _mensaje_integridad(exc) if exc is not None else None
    if integridad:
        logger.warning('%s: %s%s -> %r', accion, integridad, _contexto(), exc)
        return f'{accion}: {integridad[0].lower()}{integridad[1:]}'
    ref = nueva_referencia()
    logger.error('[%s] %s%s', ref, accion, _contexto(), exc_info=exc if exc is not None else True)
    return (f'{accion}: ocurrió un error inesperado (código {ref}). '
            'Si se repite, informe el código al administrador.')


def razon_fila(exc, accion='No se pudo procesar la fila'):
    """Motivo de una fila con error en una importación.

    Un `ValueError` (incluido `DatoInvalido`) ya trae un mensaje para el usuario;
    cualquier otro error se registra y se informa con su código de referencia.
    """
    if isinstance(exc, ValueError):
        return str(exc)
    return error_interno(accion, exc)


def error_archivo(exc):
    """Mensaje cuando no se puede leer un archivo a importar."""
    if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError):
        return f'Error al leer el archivo: {exc}'
    logger.warning('No se pudo leer el archivo a importar%s: %r', _contexto(), exc)
    if isinstance(exc, UnicodeError):
        return 'Error al leer el archivo: la codificación no es válida. Guárdelo como UTF-8 e intente nuevamente.'
    return 'Error al leer el archivo: verifique que sea un CSV, JSON o XLSX válido.'
