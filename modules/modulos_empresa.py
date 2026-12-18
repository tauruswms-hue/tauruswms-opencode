"""modules/modulos_empresa.py — Módulos opcionales habilitados por empresa (tenant).

Los permisos por rol (roles_rutas) valen igual para todas las empresas; además, el
panel admin puede deshabilitar para una empresa los módulos opcionales de
MODULOS_OPCIONALES. Se guardan en taurus_admin.tenant_modulos; sin fila el módulo
está habilitado, así una empresa nueva o anterior a esta tabla tiene todo.

Un módulo deshabilitado:
- en el WMS: sus rutas se bloquean (también para SUPERADMIN: es una decisión sobre la
  empresa, no sobre el rol) y desaparecen del menú (`tiene_permiso_ruta`);
- 'api': /api/v1 responde 403 a los tokens de la empresa;
- 'intercambio': además de la pantalla, sus registros quedan en error y no se le
  publica salida.
"""

MODULOS_OPCIONALES = {
    'intercambio': {
        'nombre': 'Intercambio',
        'descripcion': 'Pantalla de Intercambio y proceso de los datos del sistema de gestión (entrada y salida).',
        'prefijos': ('/intercambio',),
    },
    'api': {
        'nombre': 'API',
        'descripcion': 'Acceso de otros sistemas por token a /api/v1.',
        'prefijos': (),
    },
    'movil': {
        'nombre': 'App móvil',
        'descripcion': 'Pantallas para recepción, OMC y consultas desde el celular (/movil).',
        'prefijos': ('/movil',),
    },
    'reportes': {
        'nombre': 'Reportes',
        'descripcion': 'Reportes de stock, valorizado, auditoría, recepciones y pedidos, con exportación.',
        'prefijos': ('/reportes',),
    },
}


def mensaje_deshabilitado(modulo):
    return f"El módulo {MODULOS_OPCIONALES[modulo]['nombre']} no está habilitado para su empresa."


def modulo_de_ruta(path):
    """Clave del módulo opcional al que pertenece el path, o None."""
    for clave, modulo in MODULOS_OPCIONALES.items():
        for prefijo in modulo['prefijos']:
            if path == prefijo or path.startswith(prefijo + '/'):
                return clave
    return None


def modulos_deshabilitados(cursor_admin, tenant_id):
    """Conjunto de módulos deshabilitados para la empresa (vacío si no hay empresa)."""
    if tenant_id is None:
        return set()
    cursor_admin.execute("SELECT modulo FROM tenant_modulos WHERE tenant_id = %s AND habilitado = %s",
                         (tenant_id, False))
    return {f['modulo'] for f in cursor_admin.fetchall() if f['modulo'] in MODULOS_OPCIONALES}


def modulo_habilitado(cursor_admin, tenant_id, modulo):
    return modulo not in modulos_deshabilitados(cursor_admin, tenant_id)


def guardar_modulos(cursor_admin, tenant_id, habilitados):
    """Deja una fila por módulo opcional con su estado (habilitados = claves marcadas)."""
    for clave in MODULOS_OPCIONALES:
        valor = clave in habilitados
        cursor_admin.execute("UPDATE tenant_modulos SET habilitado = %s WHERE tenant_id = %s AND modulo = %s",
                             (valor, tenant_id, clave))
        cursor_admin.execute("SELECT 1 FROM tenant_modulos WHERE tenant_id = %s AND modulo = %s", (tenant_id, clave))
        if not cursor_admin.fetchone():
            cursor_admin.execute("INSERT INTO tenant_modulos (tenant_id, modulo, habilitado) VALUES (%s, %s, %s)",
                                 (tenant_id, clave, valor))
