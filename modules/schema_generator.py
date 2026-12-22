"""
schema_generator.py — Generador de DDL multi-engine para Taurus WMS

Uso:
    python schema_generator.py --engine mysql     > schema_mysql.sql
    python schema_generator.py --engine postgresql > schema_postgresql.sql
    python schema_generator.py --engine sqlite     > schema_sqlite.sql
    python schema_generator.py --all               (genera los 3 archivos)

Tambien se puede importar para uso programatico:
    from modules.schema_generator import generate_schema
    sql = generate_schema('postgresql')
"""

import argparse
import os
import sys

# ============================================================================
# DEFINICION DE COLUMNAS (tipos genericos, se traducen por engine)
# ============================================================================

# Tipos genericos soportados:
#   'int'          -> INT / SERIAL / INTEGER
#   'bigint'       -> BIGINT / BIGSERIAL / INTEGER
#   'varchar(N)'   -> VARCHAR(N)
#   'text'         -> TEXT
#   'decimal(P,S)' -> DECIMAL(P,S)
#   'boolean'      -> TINYINT(1) / BOOLEAN / INTEGER
#   'datetime'     -> DATETIME / TIMESTAMP / TEXT
#   'date'         -> DATE
#   'char(N)'      -> CHAR(N)
#   'enum(...)'    -> ENUM / VARCHAR + CHECK / TEXT + CHECK


# ============================================================================
# DEFINICION DE TABLAS — ADMIN DATABASE
# ============================================================================

ADMIN_TABLES = [
    {
        "name": "admin_usuarios",
        "columns": [
            {"name": "id",            "type": "int",     "pk": True, "autoincrement": True},
            {"name": "username",      "type": "varchar(50)",  "not_null": True, "unique": True},
            {"name": "password_hash", "type": "varchar(255)", "not_null": True},
            {"name": "nombre",        "type": "varchar(100)", "not_null": True},
            {"name": "email",         "type": "varchar(100)"},
            {"name": "rol",           "type": "enum('SUPERADMIN','ADMIN')", "default": "'ADMIN'"},
            {"name": "activo",        "type": "boolean", "default": True},
            {"name": "ultimo_acceso", "type": "datetime"},
            {"name": "created_at",    "type": "datetime", "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",    "type": "datetime", "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["username"], "name": "idx_username"},
            {"columns": ["rol"],      "name": "idx_rol"},
        ],
    },
    {
        "name": "roles",
        "comment": "Catalogo de roles de aplicacion",
        "columns": [
            {"name": "id",          "type": "int",          "pk": True, "autoincrement": True},
            {"name": "nombre",      "type": "varchar(50)",  "not_null": True},
            {"name": "descripcion", "type": "varchar(255)"},
            {"name": "activo",      "type": "boolean", "default": True},
            {"name": "created_at",  "type": "datetime", "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",  "type": "datetime", "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["nombre"], "name": "uk_rol_nombre", "unique": True},
            {"columns": ["activo"], "name": "idx_roles_activo"},
        ],
    },
    {
        "name": "tenants",
        "columns": [
            {"name": "id",                "type": "int",      "pk": True, "autoincrement": True},
            {"name": "codigo",            "type": "varchar(20)",  "not_null": True, "unique": True},
            {"name": "nombre",            "type": "varchar(100)", "not_null": True},
            {"name": "razon_social",      "type": "varchar(200)"},
            {"name": "cuit",              "type": "varchar(50)"},
            {"name": "direccion",         "type": "varchar(255)"},
            {"name": "telefono",          "type": "varchar(50)"},
            {"name": "email",             "type": "varchar(100)"},
            {"name": "activo",            "type": "boolean", "default": True},
            {"name": "created_at",        "type": "datetime", "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",        "type": "datetime", "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
            {"name": "nombredelalmacen",  "type": "varchar(200)"},
            {"name": "metodosdepicking",  "type": "text"},
            {"name": "metodo_picking_default", "type": "varchar(20)", "not_null": True, "default": "'libre'"},
            {"name": "bajostock",         "type": "decimal(12,3)", "default": 0},
            {"name": "dias_filtro_fechas","type": "int", "default": 30},
            {"name": "contexto",          "type": "text"},
            {"name": "prompt",            "type": "text"},
            {"name": "proveedor_api_ia",  "type": "text"},
            {"name": "modelo_api_ia",     "type": "text"},
            {"name": "api_key",           "type": "text"},
            {"name": "api_token",         "type": "varchar(255)"},
            {"name": "sesion_version",    "type": "int", "not_null": True, "default": 0},
            {"name": "intercambio_frecuencia_min", "type": "int"},
            {"name": "intercambio_ultima_corrida", "type": "datetime"},
            # Vencimientos: aviso con N días de anticipación y bloqueo de lo vencido (modules/vencimientos.py)
            {"name": "dias_aviso_vencimiento", "type": "int", "not_null": True, "default": 30},
            {"name": "bloquear_vencidos", "type": "boolean", "not_null": True, "default": True},
            # Conteo cíclico: cada ubicación con stock se cuenta cada N días (NULL = apagado)
            {"name": "conteo_ciclico_dias", "type": "int"},
        ],
        "indexes": [
            {"columns": ["codigo"],  "name": "idx_codigo"},
            {"columns": ["activo"],  "name": "idx_activo"},
        ],
    },
    {
        "name": "usuarios",
        "columns": [
            {"name": "id",                  "type": "int",     "pk": True, "autoincrement": True},
            {"name": "username",            "type": "varchar(50)",  "not_null": True, "unique": True},
            {"name": "password_hash",       "type": "varchar(255)", "not_null": True},
            {"name": "nombre",              "type": "varchar(100)", "not_null": True},
            {"name": "email",               "type": "varchar(100)"},
            {"name": "rol",                 "type": "varchar(50)", "default": "'OPERADOR'"},
            {"name": "tenant_id",           "type": "int", "not_null": True},
            {"name": "activo",              "type": "boolean", "default": True},
            {"name": "ultimo_acceso",       "type": "datetime"},
            {"name": "created_at",          "type": "datetime", "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",          "type": "datetime", "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
            {"name": "sidebar_preferences", "type": "text"},
            {"name": "sesion_version",      "type": "int", "not_null": True, "default": 0},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_tenant"},
            {"columns": ["rol"],       "name": "idx_rol"},
        ],
        "foreign_keys": [
            {"columns": ["tenant_id"], "ref_table": "tenants", "ref_columns": ["id"], "on_delete": "CASCADE"},
        ],
    },
    {
        # Módulos opcionales por empresa (MODULOS_OPCIONALES en modules/modulos_empresa.py).
        # Sin fila = habilitado.
        "name": "tenant_modulos",
        "columns": [
            {"name": "id",         "type": "int",         "pk": True, "autoincrement": True},
            {"name": "tenant_id",  "type": "int",         "not_null": True},
            {"name": "modulo",     "type": "varchar(30)", "not_null": True},
            {"name": "habilitado", "type": "boolean",     "not_null": True, "default": True},
            {"name": "updated_at", "type": "datetime",    "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_id", "modulo"], "name": "uk_tenant_modulo", "unique": True},
        ],
        "foreign_keys": [
            {"columns": ["tenant_id"], "ref_table": "tenants", "ref_columns": ["id"], "on_delete": "CASCADE"},
        ],
    },
    {
        "name": "configuracion",
        "columns": [
            {"name": "id",          "type": "int",          "pk": True, "autoincrement": True},
            {"name": "clave",       "type": "varchar(100)", "not_null": True, "unique": True},
            {"name": "valor",       "type": "text"},
            {"name": "descripcion", "type": "varchar(255)"},
            {"name": "updated_at",  "type": "datetime", "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["clave"], "name": "idx_clave"},
        ],
    },
    {
        "name": "audit_logs",
        "columns": [
            {"name": "id",             "type": "bigint",      "pk": True, "autoincrement": True},
            {"name": "usuario_id",     "type": "int"},
            {"name": "usuario_nombre", "type": "varchar(100)"},
            {"name": "accion",         "type": "varchar(50)",  "not_null": True},
            {"name": "modulo",         "type": "varchar(100)", "not_null": True},
            {"name": "detalle",        "type": "text"},
            {"name": "ip_address",     "type": "varchar(45)"},
            {"name": "user_agent",     "type": "varchar(255)"},
            {"name": "created_at",     "type": "datetime", "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["usuario_id"], "name": "idx_usuario"},
            {"columns": ["accion"],     "name": "idx_accion"},
            {"columns": ["modulo"],     "name": "idx_modulo"},
            {"columns": ["created_at"], "name": "idx_fecha"},
        ],
    },
    {
        "name": "roles_rutas",
        "columns": [
            {"name": "rol",  "type": "varchar(50)",  "not_null": True},
            {"name": "ruta", "type": "varchar(255)", "not_null": True},
        ],
        "primary_key": ["rol", "ruta"],
    },
]


# ============================================================================
# DEFINICION DE TABLAS — WMS DATABASE
# ============================================================================

WMS_TABLES = [
    {
        "name": "zonas",
        "columns": [
            {"name": "id",         "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",     "type": "varchar(20)",  "not_null": True},
            {"name": "nombre",     "type": "varchar(100)", "not_null": True},
            {"name": "descripcion","type": "text"},
            {"name": "activo",     "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",  "type": "int"},
            {"name": "created_at", "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["codigo", "tenant_id"], "name": "uk_zonas_codigo_tenant", "unique": True},
            {"columns": ["activo"],    "name": "idx_zona_activo"},
            {"columns": ["tenant_id"], "name": "idx_zonas_tenant"},
        ],
    },
    {
        "name": "tipoubicacion",
        "columns": [
            {"name": "id",              "type": "int",          "pk": True, "autoincrement": True},
            {"name": "descripcion",     "type": "varchar(100)", "not_null": True},
            {"name": "operacion",       "type": "char(1)"},
            {"name": "soporte_picking", "type": "boolean", "not_null": True, "default": False},
            {"name": "tenant_id",       "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_tipoubicacion_tenant"},
        ],
    },
    {
        "name": "tipos_almacenamiento",
        "comment": "Estructura física de la ubicación (rack, mezzanine, VLM, piso...), descriptiva y por tenant",
        "columns": [
            {"name": "id",           "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",       "type": "varchar(20)",  "not_null": True},
            {"name": "nombre",       "type": "varchar(100)", "not_null": True},
            {"name": "descripcion",  "type": "varchar(200)"},
            {"name": "automatizado", "type": "boolean", "not_null": True, "default": False},
            {"name": "activo",       "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",    "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_tipos_almac_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_tipos_almac_codigo_tenant", "unique": True},
        ],
    },
    {
        "name": "categorias",
        "columns": [
            {"name": "id_categoria", "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",       "type": "varchar(50)"},
            {"name": "nombre",       "type": "varchar(100)", "not_null": True},
            {"name": "descripcion",  "type": "text"},
            {"name": "activo",       "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",    "type": "int"},
            {"name": "created_at",   "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_categorias_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_categorias_codigo_tenant", "unique": True},
        ],
    },
    {
        "name": "proveedores",
        "columns": [
            {"name": "id",          "type": "int",           "pk": True, "autoincrement": True},
            {"name": "codigo",      "type": "varchar(50)"},
            {"name": "razonsocial", "type": "varchar(200)",  "not_null": True},
            {"name": "cuit",        "type": "varchar(50)"},
            {"name": "direccion",   "type": "varchar(500)"},
            {"name": "telefono",    "type": "varchar(50)"},
            {"name": "email",       "type": "varchar(100)"},
            {"name": "activo",      "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",   "type": "int"},
            {"name": "created_at",  "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_proveedores_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_proveedores_codigo_tenant", "unique": True},
        ],
    },
    {
        "name": "rutas",
        "columns": [
            {"name": "id_ruta",     "type": "int",          "pk": True, "autoincrement": True},
            {"name": "nombre_ruta", "type": "varchar(100)", "not_null": True},
            {"name": "descripcion", "type": "text"},
            {"name": "activo",      "type": "boolean", "default": True},
            {"name": "tenant_id",   "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_rutas_tenant"},
            {"columns": ["nombre_ruta", "tenant_id"], "name": "uk_rutas_nombre_tenant", "unique": True},
        ],
    },
    {
        "name": "unidades_medida",
        "columns": [
            {"name": "id_unidad",              "type": "int",           "pk": True, "autoincrement": True},
            {"name": "codigo",                 "type": "varchar(50)",   "not_null": True},
            {"name": "nombre",                 "type": "varchar(100)",  "not_null": True},
            {"name": "simbolo",                "type": "varchar(20)"},
            {"name": "tipo_magnitud",          "type": "varchar(50)",   "default": "'CANTIDAD'"},
            {"name": "conversion_a_base",      "type": "decimal(12,4)", "default": 1.0},
            # Código de la unidad base (misma magnitud); NULL si es ella misma una unidad base
            {"name": "unidad_base_referencia", "type": "varchar(50)"},
            {"name": "decimales_permitidos",   "type": "int",           "default": 0},
            {"name": "activo",                 "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",              "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_unidades_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_unidades_codigo_tenant", "unique": True},
        ],
    },
    {
        "name": "ubicaciones",
        "columns": [
            {"name": "id",                 "type": "int",           "pk": True, "autoincrement": True},
            {"name": "codigo",             "type": "varchar(50)",   "not_null": True},
            {"name": "nombre",             "type": "varchar(100)"},
            {"name": "descipcion",         "type": "varchar(200)"},
            {"name": "tipoubicacion",      "type": "int"},
            {"name": "id_tipo_almacenamiento", "type": "int"},
            {"name": "zona",               "type": "varchar(50)"},
            {"name": "id_zona",            "type": "int"},
            {"name": "pasillo",            "type": "varchar(20)"},
            {"name": "estante",            "type": "varchar(20)"},
            {"name": "nivel",              "type": "varchar(20)"},
            {"name": "posicion",           "type": "varchar(20)"},
            {"name": "coordenadaA",        "type": "varchar(20)"},
            {"name": "coordenadaB",        "type": "varchar(20)"},
            {"name": "coordenadaC",        "type": "varchar(20)"},
            {"name": "coordenadaD",        "type": "varchar(20)"},
            {"name": "capacidad_maxima",   "type": "int", "not_null": True, "default": 0},
            # Máximos de peso (kg) y volumen (m³); 0 = sin límite. Ver modules/capacidad.py
            {"name": "peso_maximo",        "type": "decimal(12,3)", "not_null": True, "default": 0},
            {"name": "volumen_maximo",     "type": "decimal(12,3)", "not_null": True, "default": 0},
            {"name": "ocupado",            "type": "int", "not_null": True, "default": 0},
            {"name": "disponible_entrada", "type": "boolean", "not_null": True, "default": True},
            {"name": "disponible_salida",  "type": "boolean", "not_null": True, "default": True},
            {"name": "orden_picking",      "type": "int", "not_null": True, "default": 0},
            # N° de LED (o pulsos del láser) que señala el compartimento en la boca de un VLM
            {"name": "indicador",          "type": "int"},
            {"name": "activo",             "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",          "type": "int"},
            {"name": "created_at",         "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["tenant_id"],     "name": "idx_ubicaciones_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_ubicaciones_codigo_tenant", "unique": True},
            {"columns": ["id_zona"],       "name": "idx_ubi_zona"},
            {"columns": ["tipoubicacion"], "name": "idx_ubi_tipo"},
            {"columns": ["id_tipo_almacenamiento"], "name": "idx_ubi_tipo_almac"},
        ],
        "foreign_keys": [
            {"columns": ["id_zona"], "ref_table": "zonas", "ref_columns": ["id"],
             "on_update": "CASCADE", "on_delete": "SET NULL"},
            {"columns": ["id_tipo_almacenamiento"], "ref_table": "tipos_almacenamiento", "ref_columns": ["id"],
             "on_update": "CASCADE", "on_delete": "SET NULL"},
        ],
    },
    {
        "name": "transportes",
        "columns": [
            {"name": "id_transporte",    "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",           "type": "varchar(100)"},
            {"name": "razonsocial",      "type": "varchar(200)", "not_null": True},
            {"name": "cuit",             "type": "varchar(50)"},
            {"name": "telefono",         "type": "varchar(50)"},
            {"name": "email",            "type": "varchar(100)"},
            {"name": "activo",           "type": "boolean", "not_null": True, "default": True},
            {"name": "id_muelle_salida", "type": "int"},
            {"name": "tenant_id",        "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_transportes_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_transportes_codigo_tenant", "unique": True},
        ],
        "foreign_keys": [
            {"columns": ["id_muelle_salida"], "ref_table": "ubicaciones", "ref_columns": ["id"]},
        ],
    },
    {
        "name": "transporte_rutas",
        "columns": [
            {"name": "id_transporte", "type": "int",  "not_null": True},
            {"name": "id_ruta",       "type": "int",  "not_null": True},
            {"name": "observaciones", "type": "text"},
            {"name": "tenant_id",     "type": "int"},
        ],
        "primary_key": ["id_transporte", "id_ruta"],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_transporte_rutas_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_transporte"], "ref_table": "transportes", "ref_columns": ["id_transporte"], "on_delete": "CASCADE"},
            {"columns": ["id_ruta"],       "ref_table": "rutas",       "ref_columns": ["id_ruta"],       "on_delete": "CASCADE"},
        ],
    },
    {
        "name": "clientes",
        "columns": [
            {"name": "id_cliente",                   "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",                       "type": "varchar(100)"},
            {"name": "razonsocial",                  "type": "varchar(200)", "not_null": True},
            {"name": "nombre_fantasia",              "type": "varchar(200)"},
            {"name": "cuit",                         "type": "varchar(50)"},
            {"name": "direccion",                    "type": "varchar(255)"},
            {"name": "localidad",                    "type": "varchar(100)"},
            {"name": "provincia",                    "type": "varchar(100)"},
            {"name": "telefono",                     "type": "varchar(50)"},
            {"name": "email",                        "type": "varchar(100)"},
            {"name": "contacto_nombre",              "type": "varchar(100)"},
            {"name": "sitio_web",                    "type": "varchar(255)"},
            {"name": "id_ruta",                      "type": "int"},
            {"name": "id_transporte_predeterminado", "type": "int"},
            {"name": "activo",                       "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",                    "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_clientes_tenant"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_clientes_codigo_tenant", "unique": True},
        ],
        "foreign_keys": [
            {"columns": ["id_ruta"],                      "ref_table": "rutas",       "ref_columns": ["id_ruta"],       "on_delete": "SET NULL", "on_update": "CASCADE"},
            {"columns": ["id_transporte_predeterminado"], "ref_table": "transportes", "ref_columns": ["id_transporte"], "on_delete": "SET NULL", "on_update": "CASCADE"},
        ],
    },
    {
        # Contactos de un cliente: personas con las que se trata (compras, pagos, recepción...)
        "name": "cliente_contactos",
        "columns": [
            {"name": "id",           "type": "int",          "pk": True, "autoincrement": True},
            {"name": "id_cliente",   "type": "int",          "not_null": True},
            {"name": "nombre",       "type": "varchar(100)", "not_null": True},
            {"name": "apellido",     "type": "varchar(100)"},
            {"name": "departamento", "type": "varchar(100)"},
            {"name": "rol",          "type": "varchar(100)"},
            {"name": "telefono",     "type": "varchar(50)"},
            {"name": "email",        "type": "varchar(100)"},
            {"name": "tenant_id",    "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_cliente"], "name": "idx_cliente_contactos_cliente"},
            {"columns": ["tenant_id"],  "name": "idx_cliente_contactos_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_cliente"], "ref_table": "clientes", "ref_columns": ["id_cliente"], "on_delete": "CASCADE"},
        ],
    },
    {
        "name": "materiales",
        "columns": [
            {"name": "id",               "type": "int",           "pk": True, "autoincrement": True},
            {"name": "codigo",           "type": "varchar(100)",  "not_null": True},
            {"name": "codigo_barras",    "type": "varchar(100)"},
            {"name": "codigo_alternativo", "type": "varchar(100)"},
            {"name": "codigo_proveedor", "type": "varchar(100)"},
            {"name": "nombre",           "type": "varchar(255)",  "not_null": True},
            {"name": "descripcion",      "type": "text"},
            {"name": "categoria_id",     "type": "int"},
            {"name": "stock_minimo",     "type": "decimal(12,3)", "default": 0},
            {"name": "stock_maximo",     "type": "decimal(12,3)", "default": 0},
            # Punto de reposición: al llegar a este stock hay que reponer (entre el mínimo y el máximo)
            {"name": "stock_reposicion", "type": "decimal(12,3)", "default": 0},
            {"name": "unidad_medida_id", "type": "int"},
            {"name": "trazabilidad",     "type": "enum('ninguna','lote','serie')", "not_null": True, "default": "'ninguna'"},
            {"name": "metodo_picking",   "type": "varchar(20)", "not_null": True, "default": "'libre'"},
            {"name": "peso_bruto",       "type": "decimal(10,3)"},
            {"name": "peso_neto",        "type": "decimal(10,3)"},
            # Volumen del material y la unidad (de magnitud VOLUMEN) en que está expresado
            {"name": "volumen",          "type": "decimal(12,4)"},
            {"name": "volumen_unidad_id", "type": "int"},
            # Imagen del producto: ruta en el servidor, ruta de red (UNC) o URL http(s)
            {"name": "imagen_ruta",      "type": "varchar(500)"},
            {"name": "costo_promedio",   "type": "decimal(12,4)", "default": 0},
            {"name": "ultimo_costo",     "type": "decimal(12,4)", "default": 0},
            {"name": "activo",           "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",        "type": "int"},
            {"name": "created_at",       "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",       "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_id"],     "name": "idx_materiales_tenant"},
            {"columns": ["categoria_id"],  "name": "idx_mat_categoria"},
            {"columns": ["codigo_barras"], "name": "idx_mat_codigo_barras"},
            {"columns": ["codigo", "tenant_id"], "name": "uk_materiales_codigo_tenant", "unique": True},
        ],
        "foreign_keys": [
            {"columns": ["categoria_id"], "ref_table": "categorias", "ref_columns": ["id_categoria"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "material_proveedor",
        "columns": [
            {"name": "id_material",            "type": "int",          "not_null": True},
            {"name": "id_proveedor",           "type": "int",          "not_null": True},
            {"name": "codigo_referencia_prov", "type": "varchar(100)"},
            {"name": "es_habitual",            "type": "boolean", "not_null": True, "default": False},
            {"name": "tenant_id",              "type": "int"},
        ],
        "primary_key": ["id_material", "id_proveedor"],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_matprov_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_material"],  "ref_table": "materiales",  "ref_columns": ["id"],         "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_proveedor"], "ref_table": "proveedores", "ref_columns": ["id"],         "on_delete": "CASCADE", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "material_presentaciones",
        "columns": [
            {"name": "id",                "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_material",       "type": "int",           "not_null": True},
            {"name": "nombre",            "type": "varchar(100)",  "not_null": True},
            {"name": "codigo_barras",     "type": "varchar(20)"},
            {"name": "cantidad_unidades", "type": "decimal(10,3)", "not_null": True, "default": 1.0},
            {"name": "peso_bruto",        "type": "decimal(10,3)"},
            {"name": "peso_neto",         "type": "decimal(10,3)"},
            {"name": "activo",            "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id",         "type": "int"},
        ],
        "indexes": [
            {"columns": ["codigo_barras", "tenant_id"], "name": "uk_pres_barcode_tenant", "unique": True},
            {"columns": ["tenant_id"],     "name": "idx_matpres_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_material"], "ref_table": "materiales", "ref_columns": ["id"], "on_delete": "CASCADE"},
        ],
    },
    {
        "name": "stockcontable",
        "columns": [
            {"name": "ID",               "type": "int",           "pk": True, "autoincrement": True},
            {"name": "Ubicacion",        "type": "int",           "not_null": True},
            {"name": "Material",         "type": "int",           "not_null": True},
            {"name": "Lote",             "type": "varchar(100)",  "not_null": True, "default": "'UNICO'"},
            {"name": "TipoStock",        "type": "enum('Libre Venta','Calidad','Bloqueado','Mal Estado')",
                                         "not_null": True, "default": "'Libre Venta'"},
            {"name": "UltimaEntrada",    "type": "datetime"},
            {"name": "UltimaSalida",     "type": "datetime"},
            {"name": "UltimoMovimiento", "type": "datetime"},
            {"name": "UsuarioUltimoMov", "type": "varchar(100)"},
            {"name": "FechaVencimiento", "type": "date"},
            {"name": "StockTotal",       "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "StockDisponible",  "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "StockEntrando",    "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "StockSaliendo",    "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "IDContenedor",     "type": "varchar(10)",   "not_null": True},
            {"name": "tenant_id",        "type": "int"},
            {"name": "created_at",       "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",       "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["Ubicacion", "Material", "IDContenedor"], "name": "uq_stock_pos", "unique": True},
            {"columns": ["Material"],      "name": "idx_material"},
            {"columns": ["Ubicacion"],     "name": "idx_ubicacion"},
            {"columns": ["Lote"],          "name": "idx_lote"},
            {"columns": ["TipoStock"],     "name": "idx_tipo_stock"},
            {"columns": ["IDContenedor"],  "name": "idx_contenedor"},
            {"columns": ["tenant_id"],     "name": "idx_stockcontable_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["Ubicacion"], "ref_table": "ubicaciones", "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["Material"],  "ref_table": "materiales",  "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "stock_movimientos",
        "columns": [
            {"name": "id",            "type": "bigint",       "pk": True, "autoincrement": True},
            {"name": "tenant_id",     "type": "int"},
            {"name": "fecha",         "type": "datetime",     "not_null": True},
            {"name": "usuario",       "type": "varchar(100)"},
            {"name": "accion",        "type": "varchar(60)",  "not_null": True},
            {"name": "modulo",        "type": "varchar(50)"},
            {"name": "id_ubicacion",  "type": "int"},
            {"name": "id_material",   "type": "int"},
            {"name": "id_contenedor", "type": "varchar(10)"},
            {"name": "lote",          "type": "varchar(100)"},
            {"name": "tipo_stock",    "type": "varchar(50)"},
            {"name": "cantidad",      "type": "decimal(15,4)"},
            {"name": "detalle",       "type": "varchar(500)"},
            # Documento que originó el movimiento (por ahora, el nro de pedido en DESPACHO): la salida de
            # Intercambio informa con él los lotes y contenedores despachados
            {"name": "documento",     "type": "varchar(30)"},
            # Intercambio de salida: los ajustes (AJUSTE, AJUSTE_INVENTARIO, IMPORTACION) ya copiados a
            # intercambio_salida_stock. El resto de los movimientos no se publica y queda en 0.
            {"name": "salida_publicada", "type": "boolean",  "not_null": True, "default": False},
        ],
        "indexes": [
            {"columns": ["tenant_id"],     "name": "idx_stockmov_tenant"},
            {"columns": ["accion", "salida_publicada"], "name": "idx_stockmov_salida"},
            {"columns": ["fecha"],         "name": "idx_stockmov_fecha"},
            {"columns": ["id_material"],   "name": "idx_stockmov_material"},
            {"columns": ["id_ubicacion"],  "name": "idx_stockmov_ubicacion"},
            {"columns": ["id_contenedor"], "name": "idx_stockmov_contenedor"},
            {"columns": ["tenant_id", "documento"], "name": "idx_stockmov_documento"},
        ],
    },
    {
        "name": "clases_pedido",
        "columns": [
            {"name": "id_clase", "type": "int",          "pk": True, "autoincrement": True},
            {"name": "nombre",   "type": "varchar(100)", "not_null": True},
            {"name": "activo",   "type": "boolean", "not_null": True, "default": True},
            {"name": "tenant_id","type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_clases_pedido_tenant"},
            {"columns": ["nombre", "tenant_id"], "name": "uk_clases_pedido_nombre_tenant", "unique": True},
        ],
    },
    {
        "name": "recepciones_cabecera",
        "columns": [
            {"name": "id_recepcion",         "type": "int",          "pk": True, "autoincrement": True},
            {"name": "numero",               "type": "varchar(20)",  "not_null": True},
            {"name": "id_proveedor",         "type": "int",          "not_null": True},
            # Remito, OC o el número que use el sistema de origen: identifica la recepción del lado del proveedor
            {"name": "referencia_externa",   "type": "varchar(50)"},
            {"name": "estado",               "type": "enum('Abierta','Cerrada','Confirmada','Anulada')",
                                             "not_null": True, "default": "'Abierta'"},
            {"name": "id_contenedor",        "type": "varchar(10)",  "not_null": True},
            {"name": "id_ubicacion_recep",   "type": "int",          "not_null": True},
            {"name": "id_ubicacion_destino", "type": "int"},
            {"name": "observaciones",        "type": "text"},
            {"name": "fecha_recepcion",      "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_cierre",         "type": "datetime"},
            {"name": "usuario_creacion",     "type": "varchar(100)", "not_null": True},
            {"name": "usuario_cierre",       "type": "varchar(100)"},
            {"name": "tenant_id",            "type": "int"},
            # Intercambio de salida: la recepción cerrada ya se copió a intercambio_salida_recepciones
            {"name": "salida_publicada",     "type": "boolean",      "not_null": True, "default": False},
            {"name": "created_at",           "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",           "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["estado", "salida_publicada"], "name": "idx_rec_salida"},
            # El número se arma por empresa (REC-año-secuencia): único por tenant, no entre todas
            {"columns": ["numero", "tenant_id"], "name": "uk_recepciones_numero_tenant", "unique": True},
            {"columns": ["id_proveedor"],        "name": "idx_rec_proveedor"},
            # Búsqueda y control de repetidos por proveedor + referencia (lo controla la app: puede haber anuladas)
            {"columns": ["id_proveedor", "referencia_externa"], "name": "idx_rec_referencia"},
            {"columns": ["estado"],              "name": "idx_rec_estado"},
            {"columns": ["id_contenedor"],       "name": "idx_rec_contenedor"},
            {"columns": ["id_ubicacion_recep"],  "name": "idx_rec_ubicrec"},
            {"columns": ["id_ubicacion_destino"],"name": "idx_rec_ubicdest"},
            {"columns": ["fecha_recepcion"],     "name": "idx_rec_fecha"},
            {"columns": ["tenant_id"],           "name": "idx_recepciones_cab_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_proveedor"],         "ref_table": "proveedores",  "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion_recep"],   "ref_table": "ubicaciones",  "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion_destino"], "ref_table": "ubicaciones",  "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "recepciones_detalle",
        "columns": [
            {"name": "id_detalle",        "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_recepcion",      "type": "int",           "not_null": True},
            {"name": "id_material",       "type": "int",           "not_null": True},
            # Contenedor elegido por el usuario para este renglón. La cabecera
            # conserva su contenedor principal (legacy) pero cada ítem puede ir
            # a uno distinto, incluso el mismo material en dos contenedores.
            {"name": "id_contenedor",     "type": "varchar(10)",   "not_null": True, "default": "''"},
            {"name": "lote",              "type": "varchar(100)",  "not_null": True, "default": "'UNICO'"},
            {"name": "fecha_vencimiento", "type": "date"},
            {"name": "cantidad_esperada", "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "cantidad_recibida", "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "tipo_stock",        "type": "enum('Libre Venta','Calidad','Bloqueado','Mal Estado')",
                                          "not_null": True, "default": "'Libre Venta'"},
            {"name": "observaciones",     "type": "text"},
            {"name": "tenant_id",         "type": "int"},
            {"name": "created_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["id_recepcion", "id_contenedor", "id_material", "lote", "tipo_stock"],
             "name": "uq_det_recep_mat_lote", "unique": True},
            {"columns": ["id_recepcion"], "name": "idx_det_recepcion"},
            {"columns": ["id_contenedor"], "name": "idx_det_contenedor"},
            {"columns": ["id_material"],  "name": "idx_det_material"},
            {"columns": ["lote"],         "name": "idx_det_lote"},
            {"columns": ["tenant_id"],    "name": "idx_recepciones_det_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_recepcion"], "ref_table": "recepciones_cabecera", "ref_columns": ["id_recepcion"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_material"],  "ref_table": "materiales",           "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "pedidos_cabecera",
        "columns": [
            {"name": "id_pedido",         "type": "int",          "pk": True, "autoincrement": True},
            {"name": "nro_pedido",        "type": "varchar(20)",  "not_null": True},
            {"name": "id_cliente",        "type": "int",          "not_null": True},
            {"name": "id_clase",          "type": "int"},
            {"name": "fecha_pedido",      "type": "date",         "not_null": True},
            {"name": "id_ruta",           "type": "int"},
            {"name": "id_transporte",     "type": "int"},
            {"name": "direccion_entrega", "type": "varchar(255)"},
            {"name": "observaciones",     "type": "text"},
            {"name": "estado",            "type": "varchar(50)",  "not_null": True, "default": "'Pendiente'"},
            {"name": "fecha_despacho",    "type": "datetime"},
            {"name": "usuario_despacho",  "type": "varchar(100)"},
            {"name": "tenant_id",         "type": "int"},
            # Intercambio de salida: último estado (Preparado, Despachado, Anulado) ya copiado a
            # intercambio_salida_pedidos. NULL = todavía no se publicó ninguno.
            {"name": "salida_estado",     "type": "varchar(20)"},
            {"name": "created_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["nro_pedido", "tenant_id"], "name": "uk_pedidos_nro_tenant", "unique": True},
            {"columns": ["id_cliente"],  "name": "idx_pedido_cliente"},
            {"columns": ["estado"],      "name": "idx_pedido_estado"},
            {"columns": ["fecha_pedido"],"name": "idx_pedido_fecha"},
            {"columns": ["tenant_id"],   "name": "idx_pedidos_cab_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_cliente"],    "ref_table": "clientes",    "ref_columns": ["id_cliente"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_clase"],      "ref_table": "clases_pedido","ref_columns": ["id_clase"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
            {"columns": ["id_ruta"],       "ref_table": "rutas",       "ref_columns": ["id_ruta"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
            {"columns": ["id_transporte"], "ref_table": "transportes", "ref_columns": ["id_transporte"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "pedidos_detalle",
        "columns": [
            {"name": "id_detalle",        "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_pedido",         "type": "int",           "not_null": True},
            {"name": "id_material",       "type": "int",           "not_null": True},
            {"name": "cantidad",          "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "Cantidad_preparada","type": "decimal(10,2)", "not_null": True, "default": 0},
            {"name": "tipo_stock",        "type": "varchar(20)",   "not_null": True, "default": "'Libre Venta'"},
            {"name": "tenant_id",         "type": "int"},
            {"name": "created_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",        "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["id_pedido"],  "name": "idx_pd_pedido"},
            {"columns": ["id_material"], "name": "idx_pd_material"},
            {"columns": ["tenant_id"],  "name": "idx_pedidos_det_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_pedido"],   "ref_table": "pedidos_cabecera", "ref_columns": ["id_pedido"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_material"], "ref_table": "materiales",       "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Picking registrado sobre un pedido en Trabajo (modules/preparacion.py): qué se tomó de qué
        # contenedor y a qué contenedor de salida del muelle fue. El despacho saca esos contenedores.
        "name": "pedidos_picking",
        "columns": [
            {"name": "id",                  "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_pedido",           "type": "int",           "not_null": True},
            {"name": "id_material",         "type": "int",           "not_null": True},
            {"name": "lote",                "type": "varchar(100)"},
            {"name": "tipo_stock",          "type": "varchar(20)",   "not_null": True, "default": "'Libre Venta'"},
            {"name": "cantidad",            "type": "decimal(15,4)", "not_null": True, "default": 0},
            {"name": "id_ubicacion_origen", "type": "int",           "not_null": True},
            {"name": "contenedor_origen",   "type": "varchar(10)",   "not_null": True},
            {"name": "id_ubicacion_destino","type": "int",           "not_null": True},
            {"name": "contenedor_destino",  "type": "varchar(10)",   "not_null": True},
            {"name": "usuario",             "type": "varchar(100)"},
            {"name": "fecha",               "type": "datetime",      "not_null": True},
            {"name": "tenant_id",           "type": "int"},
            {"name": "created_at",          "type": "datetime", "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["id_pedido"],          "name": "idx_ppk_pedido"},
            {"columns": ["contenedor_destino"], "name": "idx_ppk_contenedor"},
            {"columns": ["tenant_id"],          "name": "idx_ppk_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_pedido"],   "ref_table": "pedidos_cabecera", "ref_columns": ["id_pedido"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_material"], "ref_table": "materiales",       "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "omc",
        "columns": [
            {"name": "id_omc",                "type": "int",          "pk": True, "autoincrement": True},
            {"name": "numero",                "type": "varchar(20)",  "not_null": True},
            {"name": "id_contenedor",         "type": "varchar(20)"},
            {"name": "id_contenedor_destino", "type": "varchar(20)"},
            {"name": "id_ubicacion_origen",   "type": "int"},
            {"name": "id_ubicacion_destino",  "type": "int",          "not_null": True},
            {"name": "id_recepcion",          "type": "int"},
            {"name": "id_pedido",             "type": "int"},
            {"name": "estado",                "type": "enum('Pendiente','Confirmada','Anulada')",
                                              "not_null": True, "default": "'Pendiente'"},
            {"name": "observaciones",         "type": "text"},
            {"name": "fecha_creacion",        "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_confirmacion",    "type": "datetime"},
            {"name": "fecha_anulacion",       "type": "datetime"},
            {"name": "usuario_creacion",      "type": "varchar(100)", "not_null": True},
            {"name": "usuario_confirmacion",  "type": "varchar(100)"},
            {"name": "usuario_anulacion",     "type": "varchar(100)"},
            {"name": "tenant_id",             "type": "int"},
            {"name": "created_at",            "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "updated_at",            "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["numero", "tenant_id"],  "name": "uk_omc_numero_tenant", "unique": True},
            {"columns": ["id_contenedor"],        "name": "idx_omc_contenedor"},
            {"columns": ["id_ubicacion_origen"],  "name": "idx_omc_origen"},
            {"columns": ["id_ubicacion_destino"], "name": "idx_omc_destino"},
            {"columns": ["estado"],               "name": "idx_omc_estado"},
            {"columns": ["id_recepcion"],         "name": "idx_omc_recepcion"},
            {"columns": ["id_pedido"],            "name": "idx_omc_pedido"},
            {"columns": ["tenant_id"],            "name": "idx_omc_tenant"},
            # el listado filtra por rango de fechas (modules/filtro_fechas.py)
            {"columns": ["fecha_creacion"],       "name": "idx_omc_fecha"},
        ],
        "foreign_keys": [
            {"columns": ["id_ubicacion_origen"],  "ref_table": "ubicaciones",            "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion_destino"], "ref_table": "ubicaciones",            "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_recepcion"],         "ref_table": "recepciones_cabecera",   "ref_columns": ["id_recepcion"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
            {"columns": ["id_pedido"],            "ref_table": "pedidos_cabecera",       "ref_columns": ["id_pedido"],
             "on_delete": "SET NULL", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "omc_contenedores",
        "columns": [
            {"name": "id",                    "type": "int",          "pk": True, "autoincrement": True},
            {"name": "id_omc",                "type": "int",          "not_null": True},
            {"name": "id_contenedor",         "type": "varchar(20)",  "not_null": True},
            {"name": "id_contenedor_destino", "type": "varchar(20)"},
            {"name": "id_ubicacion_origen",   "type": "int",          "not_null": True},
            {"name": "tenant_id",             "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_omc_cont_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_omc"],              "ref_table": "omc",         "ref_columns": ["id_omc"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion_origen"], "ref_table": "ubicaciones", "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Guardado en un VLM o carrusel al cerrar una recepción (modules/vlm.py): el equipo y los
        # renglones asignados a sus compartimentos, que el operario confirma bandeja por bandeja.
        # Con el PLC (modules/vlm_operaciones.py): `boca` que usa (NULL = manual), `modo_validar`
        # (caja | vaciar) que aplica el botón Validar, renglón en curso y su estación (LED encendido)
        # y `aviso` = por qué Validar no pudo guardar el renglón en curso.
        "name": "vlm_guardados",
        "columns": [
            {"name": "id_guardado",          "type": "int",          "pk": True, "autoincrement": True},
            {"name": "numero",               "type": "varchar(20)",  "not_null": True},
            {"name": "equipo",               "type": "varchar(20)",  "not_null": True},
            {"name": "id_recepcion",         "type": "int"},
            {"name": "estado",               "type": "enum('Pendiente','Confirmado')", "not_null": True, "default": "'Pendiente'"},
            {"name": "usuario_creacion",     "type": "varchar(100)"},
            {"name": "fecha_creacion",       "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "usuario_confirmacion", "type": "varchar(100)"},
            {"name": "fecha_confirmacion",   "type": "datetime"},
            {"name": "boca",                 "type": "int"},
            {"name": "modo_validar",         "type": "varchar(10)"},
            {"name": "usuario_plc",          "type": "varchar(100)"},
            {"name": "id_detalle_en_curso",  "type": "int"},
            {"name": "estacion_en_curso",    "type": "int"},
            {"name": "aviso",                "type": "varchar(500)"},
            {"name": "tenant_id",            "type": "int"},
        ],
        "indexes": [
            {"columns": ["numero", "tenant_id"], "name": "uk_vlm_guardados_numero_tenant", "unique": True},
            {"columns": ["id_recepcion"],        "name": "idx_vlm_guardados_recepcion"},
            {"columns": ["tenant_id"],           "name": "idx_vlm_guardados_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_recepcion"], "ref_table": "recepciones_cabecera", "ref_columns": ["id_recepcion"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Un renglón: lo de un material de un contenedor de la recepción, a un compartimento.
        # `modo` se elige al guardar: 'caja' (entra el contenedor entero) o 'vaciar' (al contenedor
        # del compartimento, `id_contenedor_destino`).
        "name": "vlm_guardados_detalle",
        "columns": [
            {"name": "id",                    "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_guardado",           "type": "int",           "not_null": True},
            {"name": "bandeja",               "type": "varchar(20)"},
            {"name": "id_ubicacion",          "type": "int",           "not_null": True},
            {"name": "id_material",           "type": "int",           "not_null": True},
            {"name": "lote",                  "type": "varchar(100)",  "not_null": True},
            {"name": "tipo_stock",            "type": "varchar(20)",   "not_null": True},
            {"name": "fecha_vencimiento",     "type": "date"},
            {"name": "cantidad",              "type": "decimal(15,4)", "not_null": True},
            {"name": "id_contenedor_origen",  "type": "varchar(10)",   "not_null": True},
            {"name": "id_contenedor_destino", "type": "varchar(10)"},
            {"name": "modo",                  "type": "varchar(10)"},
            {"name": "estado",                "type": "enum('Pendiente','Guardado')", "not_null": True, "default": "'Pendiente'"},
            {"name": "usuario_guardado",      "type": "varchar(100)"},
            {"name": "fecha_guardado",        "type": "datetime"},
            {"name": "tenant_id",             "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_guardado"], "name": "idx_vlm_det_guardado"},
            {"columns": ["tenant_id"],   "name": "idx_vlm_det_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_guardado"],  "ref_table": "vlm_guardados", "ref_columns": ["id_guardado"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion"], "ref_table": "ubicaciones",   "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_material"],  "ref_table": "materiales",    "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Picking de pedidos desde un VLM o carrusel (modules/vlm_picking.py): varios pedidos en
        # Trabajo, cada uno en un cajón (LED de destino). Con el PLC (modules/vlm_operaciones.py):
        # `boca` que usa (NULL = manual), quién lo inició, renglón en curso y su estación, `aviso`.
        "name": "vlm_pickings",
        "columns": [
            {"name": "id_picking",          "type": "int",          "pk": True, "autoincrement": True},
            {"name": "numero",              "type": "varchar(20)",  "not_null": True},
            {"name": "equipo",              "type": "varchar(20)",  "not_null": True},
            {"name": "estado",              "type": "enum('Pendiente','Terminado','Anulado')", "not_null": True, "default": "'Pendiente'"},
            {"name": "usuario_creacion",    "type": "varchar(100)"},
            {"name": "fecha_creacion",      "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "usuario_fin",         "type": "varchar(100)"},
            {"name": "fecha_fin",           "type": "datetime"},
            {"name": "boca",                "type": "int"},
            {"name": "usuario_plc",         "type": "varchar(100)"},
            {"name": "id_detalle_en_curso", "type": "int"},
            {"name": "estacion_en_curso",   "type": "int"},
            {"name": "aviso",               "type": "varchar(500)"},
            {"name": "tenant_id",           "type": "int"},
        ],
        "indexes": [
            {"columns": ["numero", "tenant_id"], "name": "uk_vlm_pickings_numero_tenant", "unique": True},
            {"columns": ["equipo", "estado"],    "name": "idx_vlm_pickings_equipo_estado"},
            {"columns": ["tenant_id"],           "name": "idx_vlm_pickings_tenant"},
        ],
    },
    {
        # Los pedidos de un picking del VLM: el cajón (1..N, el LED de destino) y el contenedor de
        # salida del pedido en el muelle de su transporte.
        "name": "vlm_pickings_pedidos",
        "columns": [
            {"name": "id",         "type": "int",         "pk": True, "autoincrement": True},
            {"name": "id_picking", "type": "int",         "not_null": True},
            {"name": "id_pedido",  "type": "int",         "not_null": True},
            {"name": "cajon",      "type": "int",         "not_null": True},
            {"name": "contenedor", "type": "varchar(10)", "not_null": True},
            {"name": "tenant_id",  "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_picking", "cajon"],     "name": "uk_vlm_pkp_cajon", "unique": True},
            {"columns": ["id_picking", "id_pedido"], "name": "uk_vlm_pkp_pedido", "unique": True},
            {"columns": ["id_pedido"],               "name": "idx_vlm_pkp_pedido"},
        ],
        "foreign_keys": [
            {"columns": ["id_picking"], "ref_table": "vlm_pickings", "ref_columns": ["id_picking"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_pedido"],  "ref_table": "pedidos_cabecera", "ref_columns": ["id_pedido"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Un renglón: lo que se toma de un contenedor de un compartimento para un renglón de un pedido,
        # reservado (StockSaliendo) al crear el picking. `contenedor_destino` = contenedor de salida
        # (un lote por material). Pendiente -> Tomado (con `cantidad_tomada`) | Anulado.
        "name": "vlm_pickings_detalle",
        "columns": [
            {"name": "id",                 "type": "int",           "pk": True, "autoincrement": True},
            {"name": "id_picking",         "type": "int",           "not_null": True},
            {"name": "id_pedido",          "type": "int",           "not_null": True},
            {"name": "id_detalle_pedido",  "type": "int",           "not_null": True},
            {"name": "cajon",              "type": "int",           "not_null": True},
            {"name": "bandeja",            "type": "varchar(20)"},
            {"name": "id_ubicacion",       "type": "int",           "not_null": True},
            {"name": "id_material",        "type": "int",           "not_null": True},
            {"name": "lote",               "type": "varchar(100)",  "not_null": True},
            {"name": "tipo_stock",         "type": "varchar(20)",   "not_null": True},
            {"name": "id_contenedor",      "type": "varchar(10)",   "not_null": True},
            {"name": "contenedor_destino", "type": "varchar(10)",   "not_null": True},
            {"name": "cantidad",           "type": "decimal(15,4)", "not_null": True},
            {"name": "cantidad_tomada",    "type": "decimal(15,4)"},
            {"name": "estado",             "type": "enum('Pendiente','Tomado','Anulado')", "not_null": True, "default": "'Pendiente'"},
            {"name": "usuario",            "type": "varchar(100)"},
            {"name": "fecha",              "type": "datetime"},
            {"name": "tenant_id",          "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_picking"], "name": "idx_vlm_pkd_picking"},
            {"columns": ["id_pedido"],  "name": "idx_vlm_pkd_pedido"},
            {"columns": ["tenant_id"],  "name": "idx_vlm_pkd_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_picking"],   "ref_table": "vlm_pickings", "ref_columns": ["id_picking"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
            {"columns": ["id_pedido"],    "ref_table": "pedidos_cabecera", "ref_columns": ["id_pedido"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_ubicacion"], "ref_table": "ubicaciones", "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
            {"columns": ["id_material"],  "ref_table": "materiales", "ref_columns": ["id"],
             "on_delete": "RESTRICT", "on_update": "CASCADE"},
        ],
    },
    {
        # Configuración de cada VLM / carrusel (pantalla VLM / Carruseles, modules/vlm_equipos.py).
        # `codigo` es el equipo de sus compartimentos (ubicaciones.pasillo). Bocas (1 o 2) y las
        # estaciones de cada una ('1', '1,2' ... '1,2,3,4'); indicador de posición (led | laser | ninguno) con su
        # máximo; conexión con el PLC (`modbus_tcp`, perfil DH Systems / Fatek de modules/vlm_plc.py,
        # o `manual` = sin conexión) que usa el controlador (vlm_controlador.py).
        "name": "vlm_equipos",
        "columns": [
            {"name": "id",               "type": "int",          "pk": True, "autoincrement": True},
            {"name": "codigo",           "type": "varchar(12)",  "not_null": True},
            {"name": "nombre",           "type": "varchar(100)", "not_null": True},
            {"name": "tipo",             "type": "varchar(20)",  "not_null": True, "default": "'VLM'"},
            {"name": "marca",            "type": "varchar(60)"},
            {"name": "modelo",           "type": "varchar(60)"},
            {"name": "bocas",            "type": "int",          "not_null": True, "default": 1},
            {"name": "estaciones_boca1", "type": "varchar(7)"},
            {"name": "estaciones_boca2", "type": "varchar(7)"},
            {"name": "indicador",        "type": "varchar(10)",  "not_null": True, "default": "'led'"},
            {"name": "indicador_max",    "type": "int",          "not_null": True, "default": 32},
            {"name": "protocolo",        "type": "varchar(20)",  "not_null": True, "default": "'manual'"},
            {"name": "host",             "type": "varchar(100)"},
            {"name": "puerto",           "type": "int"},
            {"name": "unit_id",          "type": "int"},
            {"name": "timeout_ms",       "type": "int"},
            {"name": "intervalo_ms",     "type": "int"},
            {"name": "observaciones",    "type": "varchar(500)"},
            {"name": "activo",           "type": "boolean",      "not_null": True, "default": True},
            {"name": "fecha_alta",       "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "tenant_id",        "type": "int"},
        ],
        "indexes": [
            {"columns": ["codigo", "tenant_id"], "name": "uk_vlm_equipos_codigo_tenant", "unique": True},
            {"columns": ["tenant_id"],           "name": "idx_vlm_equipos_tenant"},
        ],
    },
    {
        # Último estado leído del PLC por el controlador (una fila por equipo). `registros` = los 23
        # holding registers en JSON; `bandejas` = {estación: bandeja} según las órdenes cumplidas;
        # `validacion_b1/b2` = última vez que el operario apretó Validar en esa boca.
        "name": "vlm_estado",
        "columns": [
            {"name": "id_equipo",     "type": "int",          "pk": True},
            {"name": "conectado",     "type": "boolean",      "not_null": True, "default": False},
            {"name": "registros",     "type": "varchar(255)"},
            {"name": "bandejas",      "type": "varchar(255)"},
            {"name": "error",         "type": "varchar(500)"},
            {"name": "validacion_b1", "type": "datetime"},
            {"name": "validacion_b2", "type": "datetime"},
            {"name": "controlador",   "type": "varchar(100)"},
            {"name": "fecha_lectura", "type": "datetime"},
            {"name": "tenant_id",     "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_vlm_estado_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_equipo"], "ref_table": "vlm_equipos", "ref_columns": ["id"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
        ],
    },
    {
        # Órdenes para el PLC, en cola: las pantallas las crean y el controlador las ejecuta en orden.
        # tipo: traer (valor = bandeja) | guardar | led_origen / led_destino (valor = LED, 0 apaga).
        # estado: pendiente -> enviado -> hecho | error.
        "name": "vlm_comandos",
        "columns": [
            {"name": "id",             "type": "int",          "pk": True, "autoincrement": True},
            {"name": "id_equipo",      "type": "int",          "not_null": True},
            {"name": "tipo",           "type": "varchar(20)",  "not_null": True},
            {"name": "boca",           "type": "int",          "not_null": True, "default": 1},
            {"name": "valor",          "type": "int"},
            {"name": "estado",         "type": "varchar(12)",  "not_null": True, "default": "'pendiente'"},
            {"name": "error",          "type": "varchar(500)"},
            {"name": "usuario",        "type": "varchar(100)"},
            {"name": "fecha_creacion", "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_envio",    "type": "datetime"},
            {"name": "fecha_fin",      "type": "datetime"},
            {"name": "tenant_id",      "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_equipo", "estado"], "name": "idx_vlm_comandos_equipo_estado"},
            {"columns": ["tenant_id"],           "name": "idx_vlm_comandos_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_equipo"], "ref_table": "vlm_equipos", "ref_columns": ["id"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
        ],
    },
    {
        "name": "inventarios_cabecera",
        "columns": [
            {"name": "id",               "type": "int",          "pk": True, "autoincrement": True},
            {"name": "numero",           "type": "varchar(20)",  "not_null": True},
            {"name": "descripcion",      "type": "varchar(200)"},
            # Abierto -> Cerrado (conteo congelado) -> Ajustado (diferencias aplicadas al stock)
            {"name": "estado",           "type": "enum('Abierto','Cerrado','Ajustado','Anulado')", "default": "'Abierto'"},
            {"name": "fecha_creacion",   "type": "datetime",     "default": "CURRENT_TIMESTAMP"},
            {"name": "usuario_creacion", "type": "varchar(100)"},
            {"name": "fecha_cierre",     "type": "datetime"},
            {"name": "usuario_cierre",   "type": "varchar(100)"},
            {"name": "fecha_anulacion",  "type": "datetime"},
            {"name": "usuario_anulacion","type": "varchar(100)"},
            {"name": "fecha_ajuste",     "type": "datetime"},
            {"name": "usuario_ajuste",   "type": "varchar(100)"},
            # 'manual' o 'ciclico' (conteo cíclico programado, modules/conteo_ciclico.py)
            {"name": "origen",           "type": "varchar(20)",  "not_null": True, "default": "'manual'"},
            {"name": "tenant_id",        "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_inventarios_cab_tenant"},
            {"columns": ["fecha_creacion"], "name": "idx_inventarios_cab_fecha"},
            # numero es correlativo por tenant (INV-<año>-<n>, modules/inventario.py)
            {"columns": ["numero", "tenant_id"], "name": "uk_inventarios_numero_tenant", "unique": True},
        ],
    },
    {
        "name": "inventarios_detalle",
        "columns": [
            {"name": "id",             "type": "int",          "pk": True, "autoincrement": True},
            {"name": "id_inventario",  "type": "int",          "not_null": True},
            {"name": "id_ubicacion",   "type": "int",          "not_null": True},
            {"name": "id_material",    "type": "int",          "not_null": True},
            {"name": "id_contenedor",  "type": "varchar(20)",  "default": "''"},
            {"name": "lote",           "type": "varchar(100)", "default": "'UNICO'"},
            {"name": "tipo_stock",     "type": "varchar(50)",  "default": "'Libre Venta'"},
            {"name": "stock_sistema",  "type": "decimal(15,3)","default": 0},
            {"name": "stock_contado",  "type": "decimal(15,3)"},
            {"name": "fecha_conteo",   "type": "datetime"},
            {"name": "usuario_conteo", "type": "varchar(100)"},
            # Al ajustar el stock: cantidad aplicada (NULL = no se ajustó) y qué pasó con la línea
            {"name": "ajuste",           "type": "decimal(15,3)"},
            {"name": "resultado_ajuste", "type": "varchar(200)"},
            {"name": "tenant_id",      "type": "int"},
        ],
        "indexes": [
            {"columns": ["tenant_id"], "name": "idx_inventarios_det_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_inventario"], "ref_table": "inventarios_cabecera", "ref_columns": ["id"],
             "on_delete": "CASCADE"},
        ],
    },
    {
        # Inventario de un VLM o carrusel (modules/vlm_consultas.py): un inventario común
        # (`inventarios_cabecera`) de los compartimentos del equipo, que el PLC puede recorrer bandeja
        # por bandeja (modules/vlm_operaciones.py; Validar = el conteo coincide con el sistema).
        "name": "vlm_inventarios",
        "columns": [
            {"name": "id_vlm_inventario",   "type": "int",          "pk": True, "autoincrement": True},
            {"name": "id_inventario",       "type": "int",          "not_null": True},
            {"name": "numero",              "type": "varchar(20)",  "not_null": True},
            {"name": "equipo",              "type": "varchar(20)",  "not_null": True},
            {"name": "estado",              "type": "enum('Pendiente','Terminado')", "not_null": True, "default": "'Pendiente'"},
            {"name": "usuario_creacion",    "type": "varchar(100)"},
            {"name": "fecha_creacion",      "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "boca",                "type": "int"},
            {"name": "usuario_plc",         "type": "varchar(100)"},
            {"name": "id_detalle_en_curso", "type": "int"},
            {"name": "estacion_en_curso",   "type": "int"},
            {"name": "aviso",               "type": "varchar(500)"},
            {"name": "tenant_id",           "type": "int"},
        ],
        "indexes": [
            {"columns": ["id_inventario"],    "name": "uk_vlm_inventarios_inventario", "unique": True},
            {"columns": ["equipo", "estado"], "name": "idx_vlm_inventarios_equipo_estado"},
            {"columns": ["tenant_id"],        "name": "idx_vlm_inventarios_tenant"},
        ],
        "foreign_keys": [
            {"columns": ["id_inventario"], "ref_table": "inventarios_cabecera", "ref_columns": ["id"],
             "on_delete": "CASCADE", "on_update": "CASCADE"},
        ],
    },
]


# ============================================================================
# DEFINICION DE TABLAS — INTERCAMBIO DATABASE
# ============================================================================

INTERCAMBIO_TABLES = [
    {
        "name": "intercambio_materiales",
        "comment": "Interfaz de materiales: el sistema de gestion externo inserta aqui los registros a sincronizar con el WMS",
        "columns": [
            {"name": "id",                    "type": "int",            "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",         "type": "varchar(20)",    "not_null": True},
            {"name": "codigo",                "type": "varchar(100)",   "not_null": True},
            {"name": "codigo_barras",         "type": "varchar(100)"},
            {"name": "nombre",                "type": "varchar(255)",   "not_null": True},
            {"name": "descripcion",           "type": "text"},
            {"name": "categoria_codigo",      "type": "varchar(50)"},
            {"name": "stock_minimo",          "type": "decimal(12,3)",  "default": 0},
            {"name": "stock_maximo",          "type": "decimal(12,3)",  "default": 0},
            {"name": "unidad_medida_codigo",  "type": "varchar(50)"},
            {"name": "trazabilidad",          "type": "enum('ninguna','lote','serie')", "not_null": True, "default": "'ninguna'"},
            {"name": "metodo_picking",        "type": "varchar(20)", "not_null": True, "default": "'libre'"},
            {"name": "peso_bruto",            "type": "decimal(10,3)"},
            {"name": "peso_neto",             "type": "decimal(10,3)"},
            {"name": "costo_promedio",        "type": "decimal(12,4)",  "default": 0},
            {"name": "ultimo_costo",          "type": "decimal(12,4)",  "default": 0},
            {"name": "activo",                "type": "boolean",        "not_null": True, "default": True},
            {"name": "accion",                "type": "varchar(20)",    "not_null": True, "default": "'alta'"},
            {"name": "estado",                "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",              "type": "int",            "not_null": True, "default": 0},
            {"name": "error_mensaje",         "type": "text"},
            {"name": "id_material_wms",       "type": "int"},
            {"name": "fecha_carga",           "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",       "type": "datetime"},
            {"name": "updated_at",            "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_mat_tenant"},
            {"columns": ["estado"],        "name": "idx_int_mat_estado"},
            {"columns": ["codigo"],        "name": "idx_int_mat_codigo"},
        ],
    },
    {
        "name": "intercambio_rutas",
        "comment": "Interfaz de rutas/zonas: el sistema externo inserta aqui las rutas a sincronizar con el WMS",
        "columns": [
            {"name": "id",                    "type": "int",            "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",         "type": "varchar(20)",    "not_null": True},
            {"name": "nombre_ruta",           "type": "varchar(100)",   "not_null": True},
            {"name": "descripcion",           "type": "text"},
            {"name": "accion",                "type": "varchar(20)",    "not_null": True, "default": "'alta'"},
            {"name": "estado",                "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",              "type": "int",            "not_null": True, "default": 0},
            {"name": "error_mensaje",         "type": "text"},
            {"name": "id_ruta_wms",           "type": "int"},
            {"name": "fecha_carga",           "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",       "type": "datetime"},
            {"name": "updated_at",            "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_rut_tenant"},
            {"columns": ["estado"],        "name": "idx_int_rut_estado"},
            {"columns": ["nombre_ruta"],   "name": "idx_int_rut_nombre"},
        ],
    },
    {
        "name": "intercambio_transportes",
        "comment": "Interfaz de transportes/expresos: registros a sincronizar con el WMS",
        "columns": [
            {"name": "id",                    "type": "int",            "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",         "type": "varchar(20)",    "not_null": True},
            {"name": "codigo",                "type": "varchar(100)",   "not_null": True},
            {"name": "razonsocial",           "type": "varchar(200)",   "not_null": True},
            {"name": "cuit",                  "type": "varchar(50)"},
            {"name": "telefono",              "type": "varchar(50)"},
            {"name": "email",                 "type": "varchar(100)"},
            {"name": "muelle_codigo",         "type": "varchar(50)"},
            {"name": "activo",                "type": "boolean",        "not_null": True, "default": True},
            {"name": "accion",                "type": "varchar(20)",    "not_null": True, "default": "'alta'"},
            {"name": "estado",                "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",              "type": "int",            "not_null": True, "default": 0},
            {"name": "error_mensaje",         "type": "text"},
            {"name": "id_transporte_wms",     "type": "int"},
            {"name": "fecha_carga",           "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",       "type": "datetime"},
            {"name": "updated_at",            "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_tra_tenant"},
            {"columns": ["estado"],        "name": "idx_int_tra_estado"},
            {"columns": ["codigo"],        "name": "idx_int_tra_codigo"},
        ],
    },
    {
        "name": "intercambio_transporte_rutas",
        "comment": "Interfaz de asignaciones ruta <-> transporte a sincronizar con el WMS",
        "columns": [
            {"name": "id",                    "type": "int",            "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",         "type": "varchar(20)",    "not_null": True},
            {"name": "transporte_codigo",     "type": "varchar(100)",   "not_null": True},
            {"name": "ruta_nombre",           "type": "varchar(100)",   "not_null": True},
            {"name": "observaciones",         "type": "text"},
            {"name": "accion",                "type": "varchar(20)",    "not_null": True, "default": "'alta'"},
            {"name": "estado",                "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",              "type": "int",            "not_null": True, "default": 0},
            {"name": "error_mensaje",         "type": "text"},
            {"name": "fecha_carga",           "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",       "type": "datetime"},
            {"name": "updated_at",            "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"],     "name": "idx_int_trr_tenant"},
            {"columns": ["estado"],            "name": "idx_int_trr_estado"},
            {"columns": ["transporte_codigo"], "name": "idx_int_trr_transporte"},
            {"columns": ["ruta_nombre"],       "name": "idx_int_trr_ruta"},
        ],
    },
    {
        "name": "intercambio_clientes",
        "comment": "Interfaz de clientes: el sistema externo inserta aqui los clientes a sincronizar con el WMS",
        "columns": [
            {"name": "id",                    "type": "int",            "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",         "type": "varchar(20)",    "not_null": True},
            {"name": "codigo",                "type": "varchar(100)",   "not_null": True},
            {"name": "razonsocial",           "type": "varchar(200)",   "not_null": True},
            {"name": "cuit",                  "type": "varchar(50)"},
            {"name": "direccion",             "type": "varchar(255)"},
            {"name": "localidad",             "type": "varchar(100)"},
            {"name": "provincia",             "type": "varchar(100)"},
            {"name": "telefono",              "type": "varchar(50)"},
            {"name": "email",                 "type": "varchar(100)"},
            {"name": "contacto_nombre",       "type": "varchar(100)"},
            {"name": "ruta_nombre",           "type": "varchar(100)"},
            {"name": "transporte_codigo",     "type": "varchar(100)"},
            {"name": "activo",                "type": "boolean",        "not_null": True, "default": True},
            {"name": "accion",                "type": "varchar(20)",    "not_null": True, "default": "'alta'"},
            {"name": "estado",                "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",              "type": "int",            "not_null": True, "default": 0},
            {"name": "error_mensaje",         "type": "text"},
            {"name": "id_cliente_wms",        "type": "int"},
            {"name": "fecha_carga",           "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",       "type": "datetime"},
            {"name": "updated_at",            "type": "datetime",       "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_cli_tenant"},
            {"columns": ["estado"],        "name": "idx_int_cli_estado"},
            {"columns": ["codigo"],        "name": "idx_int_cli_codigo"},
        ],
    },
    {
        "name": "intercambio_pedidos",
        "comment": "Interfaz de pedidos: el sistema de gestion externo inserta aqui los pedidos a sincronizar con el WMS (cabecera + items en items_json)",
        "columns": [
            {"name": "id",                "type": "int",           "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",     "type": "varchar(20)",   "not_null": True},
            {"name": "nro_pedido",        "type": "varchar(20)",   "not_null": True},
            {"name": "cliente_codigo",    "type": "varchar(100)",  "not_null": True},
            {"name": "clase_nombre",      "type": "varchar(100)"},
            {"name": "fecha_pedido",      "type": "date",          "not_null": True},
            {"name": "ruta_nombre",       "type": "varchar(100)"},
            {"name": "transporte_codigo", "type": "varchar(100)"},
            {"name": "direccion_entrega", "type": "varchar(255)"},
            {"name": "observaciones",     "type": "text"},
            {"name": "estado_pedido",     "type": "varchar(50)",   "not_null": True, "default": "'Pendiente'"},
            {"name": "items_json",        "type": "text"},
            {"name": "accion",            "type": "varchar(20)",   "not_null": True, "default": "'alta'"},
            {"name": "estado",            "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",          "type": "int",           "not_null": True, "default": 0},
            {"name": "error_mensaje",     "type": "text"},
            {"name": "id_pedido_wms",     "type": "int"},
            {"name": "fecha_carga",       "type": "datetime",      "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",   "type": "datetime"},
            {"name": "updated_at",        "type": "datetime",      "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_ped_tenant"},
            {"columns": ["estado"],        "name": "idx_int_ped_estado"},
            {"columns": ["nro_pedido"],    "name": "idx_int_ped_nro"},
        ],
    },
    {
        "name": "intercambio_proveedores",
        "comment": "Interfaz de proveedores: upsert por codigo; baja = desactivar. Mismas validaciones que la pantalla de Proveedores",
        "columns": [
            {"name": "id",              "type": "int",          "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",   "type": "varchar(20)",  "not_null": True},
            {"name": "codigo",          "type": "varchar(50)",  "not_null": True},
            {"name": "razonsocial",     "type": "varchar(200)", "not_null": True},
            {"name": "cuit",            "type": "varchar(50)"},
            {"name": "direccion",       "type": "varchar(500)"},
            {"name": "telefono",        "type": "varchar(50)"},
            {"name": "email",           "type": "varchar(100)"},
            {"name": "activo",          "type": "boolean",      "not_null": True, "default": True},
            {"name": "accion",          "type": "varchar(20)",  "not_null": True, "default": "'alta'"},
            {"name": "estado",          "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",        "type": "int",          "not_null": True, "default": 0},
            {"name": "error_mensaje",   "type": "text"},
            {"name": "id_proveedor_wms","type": "int"},
            {"name": "fecha_carga",     "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado", "type": "datetime"},
            {"name": "updated_at",      "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_prov_tenant"},
            {"columns": ["estado"],        "name": "idx_int_prov_estado"},
            {"columns": ["codigo"],        "name": "idx_int_prov_codigo"},
        ],
    },
    {
        "name": "intercambio_material_proveedor",
        "comment": "Interfaz de la asignacion material-proveedor (codigo del material en el proveedor y si es el habitual); baja = quitar la asignacion",
        "columns": [
            {"name": "id",                     "type": "int",          "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",          "type": "varchar(20)",  "not_null": True},
            {"name": "material_codigo",        "type": "varchar(100)", "not_null": True},
            {"name": "proveedor_codigo",       "type": "varchar(50)",  "not_null": True},
            {"name": "codigo_referencia_prov", "type": "varchar(100)"},
            {"name": "es_habitual",            "type": "boolean",      "not_null": True, "default": False},
            {"name": "accion",                 "type": "varchar(20)",  "not_null": True, "default": "'alta'"},
            {"name": "estado",                 "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",               "type": "int",          "not_null": True, "default": 0},
            {"name": "error_mensaje",          "type": "text"},
            {"name": "fecha_carga",            "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",        "type": "datetime"},
            {"name": "updated_at",             "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"], "name": "idx_int_matprov_tenant"},
            {"columns": ["estado"],        "name": "idx_int_matprov_estado"},
            {"columns": ["material_codigo", "proveedor_codigo"], "name": "idx_int_matprov_ref"},
        ],
    },
    {
        "name": "intercambio_recepciones",
        "comment": "Interfaz de recepciones: el sistema de gestion externo anuncia aqui los remitos u ordenes de compra a recibir (cabecera + items en items_json); clave proveedor_codigo + referencia_externa",
        "columns": [
            {"name": "id",                       "type": "int",           "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",            "type": "varchar(20)",   "not_null": True},
            {"name": "proveedor_codigo",         "type": "varchar(50)",   "not_null": True},
            {"name": "referencia_externa",       "type": "varchar(50)",   "not_null": True},
            {"name": "ubicacion_recep_codigo",   "type": "varchar(100)"},
            {"name": "ubicacion_destino_codigo", "type": "varchar(100)"},
            {"name": "observaciones",            "type": "text"},
            {"name": "items_json",               "type": "text"},
            {"name": "accion",                   "type": "varchar(20)",   "not_null": True, "default": "'alta'"},
            {"name": "estado",                   "type": "enum('pendiente','procesado','error')", "not_null": True, "default": "'pendiente'"},
            {"name": "intentos",                 "type": "int",           "not_null": True, "default": 0},
            {"name": "error_mensaje",            "type": "text"},
            {"name": "id_recepcion_wms",         "type": "int"},
            {"name": "numero_recepcion_wms",     "type": "varchar(30)"},
            {"name": "fecha_carga",              "type": "datetime",      "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_procesado",          "type": "datetime"},
            {"name": "updated_at",               "type": "datetime",      "not_null": True, "default": "CURRENT_TIMESTAMP_ON_UPDATE"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo"],                         "name": "idx_int_rec_tenant"},
            {"columns": ["estado"],                                "name": "idx_int_rec_estado"},
            {"columns": ["proveedor_codigo", "referencia_externa"], "name": "idx_int_rec_ref"},
        ],
    },
    # --- Salida: el WMS publica y el sistema de gestión lee y marca estado = 'leido' ---
    {
        "name": "intercambio_salida_recepciones",
        "comment": "Salida: recepciones cerradas en el WMS, con lo recibido por item (items_json). El sistema de gestion las lee y marca estado = leido",
        "columns": [
            {"name": "id",                 "type": "int",          "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",      "type": "varchar(20)",  "not_null": True},
            {"name": "id_recepcion_wms",   "type": "int",          "not_null": True},
            {"name": "numero_recepcion",   "type": "varchar(30)",  "not_null": True},
            {"name": "proveedor_codigo",   "type": "varchar(50)",  "not_null": True},
            {"name": "referencia_externa", "type": "varchar(50)"},
            {"name": "fecha_cierre",       "type": "datetime"},
            {"name": "usuario_cierre",     "type": "varchar(100)"},
            {"name": "items_json",         "type": "text",         "not_null": True},
            {"name": "estado",             "type": "enum('pendiente','leido')", "not_null": True, "default": "'pendiente'"},
            {"name": "fecha_generado",     "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_leido",        "type": "datetime"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo", "id_recepcion_wms"], "name": "uk_int_sal_rec", "unique": True},
            {"columns": ["estado"],                            "name": "idx_int_sal_rec_estado"},
            {"columns": ["proveedor_codigo", "referencia_externa"], "name": "idx_int_sal_rec_ref"},
        ],
    },
    {
        "name": "intercambio_salida_pedidos",
        "comment": "Salida: pedidos preparados, despachados o anulados en el WMS (un registro por evento), con lo pedido y lo preparado por item (items_json)",
        "columns": [
            {"name": "id",             "type": "int",          "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",  "type": "varchar(20)",  "not_null": True},
            {"name": "id_pedido_wms",  "type": "int",          "not_null": True},
            {"name": "nro_pedido",     "type": "varchar(20)",  "not_null": True},
            {"name": "cliente_codigo", "type": "varchar(100)", "not_null": True},
            {"name": "evento",         "type": "enum('preparado','despachado','anulado')", "not_null": True},
            {"name": "fecha_evento",   "type": "datetime"},
            {"name": "usuario",        "type": "varchar(100)"},
            {"name": "items_json",     "type": "text",         "not_null": True},
            {"name": "estado",         "type": "enum('pendiente','leido')", "not_null": True, "default": "'pendiente'"},
            {"name": "fecha_generado", "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_leido",    "type": "datetime"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo", "id_pedido_wms", "evento"], "name": "uk_int_sal_ped", "unique": True},
            {"columns": ["estado"],                                   "name": "idx_int_sal_ped_estado"},
            {"columns": ["nro_pedido"],                               "name": "idx_int_sal_ped_nro"},
        ],
    },
    {
        "name": "intercambio_salida_stock",
        "comment": "Salida: ajustes de stock del WMS (ajuste manual, ajuste por inventario e importacion), uno por movimiento con cantidad con signo",
        "columns": [
            {"name": "id",                "type": "int",           "pk": True, "autoincrement": True},
            {"name": "tenant_codigo",     "type": "varchar(20)",   "not_null": True},
            {"name": "id_movimiento_wms", "type": "bigint",        "not_null": True},
            {"name": "tipo",              "type": "varchar(30)",   "not_null": True},
            {"name": "fecha_movimiento",  "type": "datetime",      "not_null": True},
            {"name": "usuario",           "type": "varchar(100)"},
            {"name": "material_codigo",   "type": "varchar(100)"},
            {"name": "ubicacion_codigo",  "type": "varchar(100)"},
            {"name": "contenedor",        "type": "varchar(10)"},
            {"name": "lote",              "type": "varchar(100)"},
            {"name": "tipo_stock",        "type": "varchar(50)"},
            {"name": "cantidad",          "type": "decimal(15,4)", "not_null": True},
            {"name": "detalle",           "type": "varchar(500)"},
            {"name": "estado",            "type": "enum('pendiente','leido')", "not_null": True, "default": "'pendiente'"},
            {"name": "fecha_generado",    "type": "datetime",      "not_null": True, "default": "CURRENT_TIMESTAMP"},
            {"name": "fecha_leido",       "type": "datetime"},
        ],
        "indexes": [
            {"columns": ["tenant_codigo", "id_movimiento_wms"], "name": "uk_int_sal_stock", "unique": True},
            {"columns": ["estado"],                             "name": "idx_int_sal_stock_estado"},
            {"columns": ["material_codigo"],                    "name": "idx_int_sal_stock_material"},
        ],
    },
    {
        "name": "intercambio_log",
        "comment": "Historial de ejecuciones del proceso de intercambio",
        "columns": [
            {"name": "id",                   "type": "int",          "pk": True, "autoincrement": True},
            {"name": "modulo",               "type": "varchar(50)",  "not_null": True},
            {"name": "tenant_codigo",        "type": "varchar(20)"},
            {"name": "resultado",            "type": "varchar(20)",  "not_null": True, "default": "'ok'"},
            {"name": "registros_procesados", "type": "int",          "not_null": True, "default": 0},
            {"name": "registros_error",      "type": "int",          "not_null": True, "default": 0},
            {"name": "detalle",              "type": "text"},
            {"name": "usuario",              "type": "varchar(100)"},
            {"name": "fecha",                "type": "datetime",     "not_null": True, "default": "CURRENT_TIMESTAMP"},
        ],
        "indexes": [
            {"columns": ["modulo"], "name": "idx_int_log_modulo"},
            {"columns": ["fecha"],  "name": "idx_int_log_fecha"},
            {"columns": ["tenant_codigo"], "name": "idx_int_log_tenant"},
        ],
    },
]


# ============================================================================
# SEED DATA
# ============================================================================

# Rutas de la aplicacion asignables a roles. El sufijo "/*" cubre todas las
# subrutas de un modulo (ej: /inventario/* cubre /inventario y /inventario/crear).
# El valor "*" otorga acceso total al rol.
ROUTE_CATALOG = [
    {"grupo": "Materiales", "rutas": [
        "/materiales", "/materiales/guardar", "/materiales/importar",
        "/materiales/exportar/*", "/materiales/plantilla/*", "/materiales/eliminar/*",
        "/materiales/imagen/*", "/materiales/distribucion/*", "/materiales/fichas",
    ]},
    {"grupo": "Ubicaciones", "rutas": [
        "/ubicaciones", "/ubicaciones/guardar", "/ubicaciones/eliminar/*",
        "/ubicaciones/importar", "/ubicaciones/exportar/*", "/ubicaciones/plantilla/*",
        "/ubicaciones/generar",
    ]},
    {"grupo": "Tipos de ubicacion", "rutas": [
        "/tipoubicacion", "/tipoubicacion/guardar", "/tipoubicacion/eliminar/*",
        "/tipoubicacion/importar", "/tipoubicacion/exportar/*", "/tipoubicacion/plantilla/*",
    ]},
    {"grupo": "Proveedores", "rutas": [
        "/proveedores", "/proveedores/guardar", "/proveedores/eliminar/*",
        "/proveedores/importar", "/proveedores/exportar/*", "/proveedores/plantilla/*",
    ]},
    {"grupo": "Clientes", "rutas": [
        "/clientes", "/clientes/guardar", "/clientes/eliminar/*",
        "/clientes/importar", "/clientes/exportar/*", "/clientes/plantilla/*",
    ]},
    {"grupo": "Categorias", "rutas": [
        "/categorias", "/categorias/guardar", "/categorias/eliminar/*",
        "/categorias/importar", "/categorias/exportar/*", "/categorias/plantilla/*",
    ]},
    {"grupo": "Unidades", "rutas": [
        "/unidades", "/unidades/guardar", "/unidades/eliminar/*",
        "/unidades/importar", "/unidades/exportar/*", "/unidades/plantilla/*",
    ]},
    {"grupo": "Transportes", "rutas": [
        "/transportes", "/transportes/guardar", "/transportes/eliminar/*",
        "/transportes/importar", "/transportes/exportar/*", "/transportes/plantilla/*",
    ]},
    {"grupo": "Rutas de reparto", "rutas": [
        "/rutas", "/rutas/guardar", "/rutas/eliminar/*",
        "/rutas/importar", "/rutas/exportar/*", "/rutas/plantilla/*",
    ]},
    {"grupo": "Zonas", "rutas": [
        "/zonas", "/zonas/guardar", "/zonas/eliminar/*",
        "/zonas/importar", "/zonas/exportar/*", "/zonas/plantilla/*",
    ]},
    {"grupo": "Tipos de almacenamiento", "rutas": [
        "/tipos-almacenamiento", "/tipos-almacenamiento/guardar", "/tipos-almacenamiento/eliminar/*",
        "/tipos-almacenamiento/sugeridos", "/tipos-almacenamiento/importar",
        "/tipos-almacenamiento/exportar/*", "/tipos-almacenamiento/plantilla/*",
    ]},
    {"grupo": "VLM / Carruseles", "rutas": [
        "/vlm", "/vlm/guardar", "/vlm/eliminar/*", "/vlm/probar/*",
        "/vlm/consola/*", "/vlm/comando/*", "/vlm/indicador/*",
        "/vlm/consultas/*", "/vlm/mover/*", "/vlm/inventario", "/vlm/inventario/ver/*",
        "/vlm/inventario/crear", "/vlm/inventario/equipo/*", "/vlm/migracion/*",
    ]},
    {"grupo": "Picking en VLM", "rutas": [
        "/vlm/picking", "/vlm/picking/ver/*", "/vlm/picking/crear", "/vlm/picking/tomar/*",
        "/vlm/picking/equipo/*", "/vlm/picking/anular/*",
    ]},
    {"grupo": "Clases de pedido", "rutas": [
        "/clases-pedido", "/clases-pedido/guardar", "/clases-pedido/eliminar/*",
        "/clases-pedido/importar", "/clases-pedido/exportar/*", "/clases-pedido/plantilla/*",
        "/clases-pedido/plantilla-datos/*",
    ]},
    {"grupo": "Pedidos", "rutas": [
        "/pedidos", "/pedidos/nuevo", "/pedidos/ver/*", "/pedidos/editar/*",
        "/pedidos/guardar", "/pedidos/eliminar/*", "/pedidos/eliminar_masivo", "/pedidos/importar",
        "/pedidos/plantilla/*", "/pedidos/picking_json", "/pedidos/preparacion/*",
        "/pedidos/verificar_stock_masivo", "/pedidos/preparar_masivo",
        "/pedidos/resumen_preparar", "/pedidos/cambiar_ruta_transporte",
        "/pedidos/buscar_contenedores", "/pedidos/filtros/*", "/pedidos/contenedor_stock",
    ]},
    {"grupo": "Recepciones", "rutas": [
        "/recepciones", "/recepciones/nueva", "/recepciones/guardar",
        "/recepciones/ver/*", "/recepciones/buscar_*", "/recepciones/guardar_item",
        "/recepciones/eliminar_item/*", "/recepciones/cerrar/*",
        "/recepciones/eliminar/*", "/recepciones/confirmar_stock/*",
        "/recepciones/anular/*", "/recepciones/importar", "/recepciones/plantilla/*",
    ]},
    {"grupo": "OMC", "rutas": [
        "/omc", "/omc/nueva", "/omc/guardar", "/omc/ver/*", "/omc/confirmar/*",
        "/omc/modificar/*", "/omc/anular/*", "/omc/buscar_*", "/omc/tipos_ubicacion",
    ]},
    {"grupo": "Despacho", "rutas": [
        "/despacho", "/despacho/despachar/*", "/despacho/despachar_masivo",
    ]},
    {"grupo": "Stock contable", "rutas": [
        "/stockcontable", "/stockcontable/editar/*", "/stockcontable/importar",
        "/stockcontable/exportar/*", "/stockcontable/plantilla/*",
    ]},
    {"grupo": "Inventario", "rutas": [
        "/inventario", "/inventario/crear", "/inventario/ver/*", "/inventario/*",
    ]},
    {"grupo": "Parametros", "rutas": [
        "/parametros", "/actualizar_parametros",
    ]},
    {"grupo": "Reportes", "rutas": [
        "/reportes", "/reportes/*",
    ]},
    {"grupo": "Sistema", "rutas": [
        "/configuracion-db",
        "/test_db_connection", "/sidebar-preferences",
    ]},
    {"grupo": "Intercambio", "rutas": [
        "/intercambio", "/intercambio/procesar", "/intercambio/reintentar",
        "/intercambio/reintentar/*",
    ]},
    {"grupo": "Móvil", "rutas": [
        "/movil", "/movil/*",
    ]},
]

# Rutas operativas por defecto para cada rol
ROUTES_OPERADOR = [
    "/materiales", "/materiales/guardar", "/materiales/importar",
    "/materiales/exportar/*", "/materiales/plantilla/*", "/materiales/eliminar/*",
    "/materiales/imagen/*", "/materiales/distribucion/*", "/materiales/fichas",
    "/ubicaciones", "/ubicaciones/guardar", "/ubicaciones/eliminar/*",
    "/ubicaciones/importar", "/ubicaciones/exportar/*", "/ubicaciones/plantilla/*",
    "/ubicaciones/generar",
    "/tipoubicacion", "/tipoubicacion/guardar", "/tipoubicacion/eliminar/*",
    "/tipoubicacion/importar", "/tipoubicacion/exportar/*", "/tipoubicacion/plantilla/*",
    "/zonas", "/zonas/guardar", "/zonas/eliminar/*",
    "/zonas/importar", "/zonas/exportar/*", "/zonas/plantilla/*",
    "/tipos-almacenamiento", "/tipos-almacenamiento/guardar", "/tipos-almacenamiento/eliminar/*",
    "/tipos-almacenamiento/sugeridos", "/tipos-almacenamiento/importar",
    "/tipos-almacenamiento/exportar/*", "/tipos-almacenamiento/plantilla/*",
    "/vlm", "/vlm/guardar", "/vlm/eliminar/*", "/vlm/probar/*",
    "/vlm/consola/*", "/vlm/comando/*", "/vlm/indicador/*",
    "/vlm/consultas/*", "/vlm/mover/*", "/vlm/inventario", "/vlm/inventario/ver/*",
    "/vlm/inventario/crear", "/vlm/inventario/equipo/*",
    "/vlm/picking", "/vlm/picking/ver/*", "/vlm/picking/crear", "/vlm/picking/tomar/*",
    "/vlm/picking/equipo/*", "/vlm/picking/anular/*",
    "/clases-pedido", "/clases-pedido/guardar", "/clases-pedido/eliminar/*",
    "/clases-pedido/importar", "/clases-pedido/exportar/*", "/clases-pedido/plantilla/*",
    "/clases-pedido/plantilla-datos/*",
    "/proveedores", "/proveedores/guardar", "/proveedores/eliminar/*",
    "/proveedores/importar", "/proveedores/exportar/*", "/proveedores/plantilla/*",
    "/clientes", "/clientes/guardar", "/clientes/eliminar/*",
    "/clientes/importar", "/clientes/exportar/*", "/clientes/plantilla/*",
    "/categorias", "/categorias/guardar", "/categorias/eliminar/*",
    "/categorias/importar", "/categorias/exportar/*", "/categorias/plantilla/*",
    "/unidades", "/unidades/guardar", "/unidades/eliminar/*",
    "/unidades/importar", "/unidades/exportar/*", "/unidades/plantilla/*",
    "/transportes", "/transportes/guardar", "/transportes/eliminar/*",
    "/transportes/importar", "/transportes/exportar/*", "/transportes/plantilla/*",
    "/rutas", "/rutas/guardar", "/rutas/eliminar/*",
    "/rutas/importar", "/rutas/exportar/*", "/rutas/plantilla/*",
    "/pedidos", "/pedidos/nuevo", "/pedidos/ver/*", "/pedidos/editar/*",
    "/pedidos/guardar", "/pedidos/eliminar/*", "/pedidos/eliminar_masivo", "/pedidos/importar",
    "/pedidos/plantilla/*", "/pedidos/picking_json", "/pedidos/preparacion/*",
    "/pedidos/preparar_masivo", "/pedidos/resumen_preparar",
    "/pedidos/cambiar_ruta_transporte", "/pedidos/filtros/*", "/pedidos/contenedor_stock",
    "/recepciones", "/recepciones/nueva", "/recepciones/guardar",
    "/recepciones/ver/*", "/recepciones/buscar_*", "/recepciones/guardar_item",
    "/recepciones/eliminar_item/*", "/recepciones/cerrar/*",
    "/recepciones/eliminar/*", "/recepciones/confirmar_stock/*",
    "/recepciones/anular/*", "/recepciones/importar", "/recepciones/plantilla/*",
    "/omc", "/omc/nueva", "/omc/guardar", "/omc/ver/*",
    "/omc/confirmar/*", "/omc/modificar/*", "/omc/anular/*", "/omc/buscar_*",
    "/omc/tipos_ubicacion",
    "/despacho", "/despacho/despachar/*", "/despacho/despachar_masivo",
    "/stockcontable", "/stockcontable/editar/*",
    "/stockcontable/importar", "/stockcontable/exportar/*", "/stockcontable/plantilla/*",
    "/inventario", "/inventario/crear", "/inventario/*",
    "/parametros", "/actualizar_parametros",
    "/movil", "/movil/*",
    "/sidebar-preferences",
]

ROUTES_CONSULTA = [
    "/materiales", "/materiales/imagen/*", "/materiales/distribucion/*", "/materiales/fichas",
    "/ubicaciones", "/tipoubicacion", "/proveedores",
    "/clientes", "/categorias", "/unidades", "/transportes", "/rutas",
    "/zonas", "/tipos-almacenamiento", "/vlm", "/vlm/consola/*", "/vlm/consultas/*", "/vlm/inventario", "/vlm/inventario/ver/*",
    "/vlm/picking", "/vlm/picking/ver/*",
    "/clases-pedido",
    "/pedidos", "/pedidos/ver/*", "/pedidos/filtros/*",
    "/pedidos/buscar_contenedores", "/pedidos/contenedor_stock",
    "/recepciones", "/recepciones/ver/*", "/recepciones/buscar_*",
    "/omc", "/omc/ver/*", "/omc/buscar_*",
    "/despacho", "/stockcontable", "/stockcontable/exportar/*",
    "/stockcontable/plantilla/*",
    "/inventario", "/inventario/ver/*",
    "/parametros",
    "/reportes", "/reportes/*",
    "/sidebar-preferences",
]

# Sin usuarios ni tenants: el primer SUPERADMIN del panel se crea con
# superusuario-dist/superusuario.exe y los tenants/usuarios del WMS desde el panel admin.
ADMIN_SEEDS = [
    {
        "table": "roles",
        "comment": "Roles por defecto del sistema",
        "rows": [
            {"nombre": "ADMIN",     "descripcion": "Acceso total a todas las rutas",      "activo": True},
            {"nombre": "OPERADOR",  "descripcion": "Rutas operativas del WMS",            "activo": True},
            {"nombre": "CONSULTA",  "descripcion": "Acceso de solo lectura",              "activo": True},
        ],
    },
    {
        "table": "configuracion",
        "rows": [
            {"clave": "app_version",  "valor": "1.0.0",      "descripcion": "Version actual de la aplicacion"},
            {"clave": "app_name",     "valor": "Taurus WMS", "descripcion": "Nombre de la aplicacion"},
            {"clave": "mantenimiento","valor": "false",       "descripcion": "Modo mantenimiento (true/false)"},
        ],
    },
    {
        "table": "roles_rutas",
        "comment": "Permisos de rutas por rol",
        "rows": [
            # ADMIN: acceso total
            {"rol": "ADMIN", "ruta": "*"},
            # OPERADOR: rutas operativas
            *[{"rol": "OPERADOR", "ruta": r} for r in ROUTES_OPERADOR],
            # CONSULTA: solo lectura
            *[{"rol": "CONSULTA", "ruta": r} for r in ROUTES_CONSULTA],
        ],
    },
]

WMS_SEEDS = [
    {
        "table": "clases_pedido",
        "rows": [
            {"nombre": "Venta",      "activo": True},
            {"nombre": "Reposicion", "activo": True},
            {"nombre": "Muestra",    "activo": True},
            {"nombre": "Devolucion", "activo": True},
        ],
    },
]


# ============================================================================
# GENERADOR DE DDL
# ============================================================================

class DDLEngine:
    """Base class for DDL generation."""

    def __init__(self):
        self.statements = []

    def reset(self):
        self.statements = []

    def add(self, sql):
        self.statements.append(sql.rstrip(";") + ";")

    def add_comment(self, text):
        self.add(f"-- {text}")

    def add_blank(self):
        self.statements.append("")

    def header(self, db_name):
        pass

    def footer(self):
        pass

    def create_database(self, db_name):
        pass

    def drop_database(self, db_name):
        pass

    def use_database(self, db_name):
        pass

    def translate_type(self, col_type):
        return col_type

    def column_def(self, col):
        parts = [self.quote_identifier(col["name"])]
        parts.append(self.translate_type(col["type"]))
        if col.get("pk") and col.get("autoincrement"):
            parts.append(self.autoincrement_clause())
            parts.append("PRIMARY KEY")
        elif col.get("pk"):
            parts.append("PRIMARY KEY")
        if col.get("not_null") and not (col.get("pk") and col.get("autoincrement")):
            parts.append("NOT NULL")
        if "default" in col:
            parts.append(self.default_clause(col["default"]))
        if col.get("unique") and not col.get("pk"):
            parts.append("UNIQUE")
        return " ".join(parts)

    def autoincrement_clause(self):
        return "AUTO_INCREMENT"

    def default_clause(self, default):
        if default is True:
            return "DEFAULT TRUE"
        if default is False:
            return "DEFAULT FALSE"
        if default == "CURRENT_TIMESTAMP":
            return "DEFAULT CURRENT_TIMESTAMP"
        if default == "CURRENT_TIMESTAMP_ON_UPDATE":
            return "DEFAULT CURRENT_TIMESTAMP"
        return f"DEFAULT {default}"

    def quote_identifier(self, name):
        return f"`{name}`"

    def create_table(self, table_def):
        cols = []
        for col in table_def["columns"]:
            cols.append("    " + self.column_def(col))

        if "primary_key" in table_def:
            pk_cols = ", ".join(self.quote_identifier(c) for c in table_def["primary_key"])
            cols.append(f"    PRIMARY KEY ({pk_cols})")

        for idx in table_def.get("indexes", []):
            if idx.get("unique"):
                uq_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
                cols.append(f"    UNIQUE KEY {self.quote_identifier(idx['name'])} ({uq_cols})")

        for fk in table_def.get("foreign_keys", []):
            fk_cols = ", ".join(self.quote_identifier(c) for c in fk["columns"])
            ref_cols = ", ".join(self.quote_identifier(c) for c in fk["ref_columns"])
            fk_name = fk.get("name")
            if not fk_name:
                fk_name = "fk_{}_{}".format(table_def["name"], fk["columns"][0])
            fk_def = f"    CONSTRAINT {self.quote_identifier(fk_name)} "
            fk_def += f"FOREIGN KEY ({fk_cols}) REFERENCES {self.quote_identifier(fk['ref_table'])} ({ref_cols})"
            if "on_delete" in fk:
                fk_def += f" ON DELETE {fk['on_delete']}"
            if "on_update" in fk:
                fk_def += f" ON UPDATE {fk['on_update']}"
            cols.append(fk_def)

        body = ",\n".join(cols)
        self.add(f"CREATE TABLE {self.quote_identifier(table_def['name'])} (\n{body}\n){self.table_options()}")

    def table_options(self):
        return ""

    def create_indexes(self, table_def):
        for idx in table_def.get("indexes", []):
            if idx.get("unique"):
                continue  # already handled in CREATE TABLE
            idx_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
            self.add(
                f"CREATE INDEX {self.quote_identifier(idx['name'])} "
                f"ON {self.quote_identifier(table_def['name'])} ({idx_cols})"
            )

    def insert_seed(self, table_name, rows, on_conflict="ignore"):
        if not rows:
            return
        cols = list(rows[0].keys())
        col_list = ", ".join(self.quote_identifier(c) for c in cols)
        for row in rows:
            values = []
            for c in cols:
                v = row.get(c)
                if v is None:
                    values.append("NULL")
                elif isinstance(v, bool):
                    values.append("TRUE" if v else "FALSE")
                elif isinstance(v, (int, float)):
                    values.append(str(v))
                else:
                    values.append(self.quote_string(str(v)))
            val_str = ", ".join(values)
            conflict = ""
            if on_conflict == "ignore":
                conflict = self.on_conflict_ignore()
            self.add(f"INSERT{conflict} INTO {self.quote_identifier(table_name)} ({col_list}) VALUES ({val_str})")

    def quote_string(self, s):
        escaped = s.replace("'", "''")
        return f"'{escaped}'"

    def on_conflict_ignore(self):
        return " IGNORE"

    def on_conflict_do_nothing(self, cols=None):
        return ""

    def comment_sql(self, text):
        self.add(f"-- {text}")

    def table_separator(self, table_name):
        self.add_blank()
        self.comment_sql(f"--- {table_name} ---")

    def index_statements(self, table_def):
        """Post CreateTable hook for engines that use separate CREATE INDEX."""


class MySQLEngine(DDLEngine):
    def __init__(self):
        super().__init__()

    def header(self, db_name):
        self.add("SET NAMES utf8mb4;")
        self.add_blank()

    def create_database(self, db_name):
        self.add(f"CREATE DATABASE IF NOT EXISTS {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")

    def drop_database(self, db_name):
        self.add(f"DROP DATABASE IF EXISTS {db_name}")

    def use_database(self, db_name):
        self.add(f"USE {db_name}")

    def autoincrement_clause(self):
        return "AUTO_INCREMENT"

    def default_clause(self, default):
        if default is True:
            return "DEFAULT TRUE"
        if default is False:
            return "DEFAULT FALSE"
        if default == "CURRENT_TIMESTAMP":
            return "DEFAULT CURRENT_TIMESTAMP"
        if default == "CURRENT_TIMESTAMP_ON_UPDATE":
            return "DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        return f"DEFAULT {default}"

    def table_options(self):
        return " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"

    def translate_type(self, t):
        if t == "boolean":
            return "TINYINT(1)"
        if t.startswith("enum("):
            # Solo la palabra clave va en mayúsculas: los valores se dejan como están definidos.
            # Pasarlos a mayúsculas ('ABIERTA') hacía que la base devolviera un texto distinto del que
            # comparan las pantallas ('Abierta'), y en MySQL los estados no se reconocían.
            return "ENUM(" + t[len("enum("):]
        return t

    def on_conflict_ignore(self):
        return " IGNORE"

    def drop_table(self, table_name):
        self.add(f"DROP TABLE IF EXISTS {table_name}")

    def drop_database_sql(self, db_name):
        self.add(f"DROP DATABASE IF EXISTS {db_name}")


class PostgreSQLEngine(DDLEngine):
    def __init__(self):
        super().__init__()

    def header(self, db_name):
        self.add(f"-- PostgreSQL schema for {db_name}")
        self.add_blank()

    def drop_database_sql(self, db_name):
        self.add(f"DROP DATABASE IF EXISTS {db_name}")

    def create_database(self, db_name):
        self.add(f"CREATE DATABASE {db_name}")

    def use_database(self, db_name):
        self.add(f"\\connect {db_name}")

    def quote_identifier(self, name):
        return f'"{name}"'

    def autoincrement_clause(self):
        return "SERIAL"

    def translate_type(self, t):
        if t == "boolean":
            return "BOOLEAN"
        if t == "int":
            return "INTEGER"
        if t == "bigint":
            return "BIGSERIAL"
        if t.startswith("enum("):
            return "VARCHAR(50)"
        if t.startswith("varchar("):
            return t.replace("varchar", "VARCHAR")
        return t

    def default_clause(self, default):
        if default is True:
            return "DEFAULT TRUE"
        if default is False:
            return "DEFAULT FALSE"
        if default == "CURRENT_TIMESTAMP":
            return "DEFAULT CURRENT_TIMESTAMP"
        if default == "CURRENT_TIMESTAMP_ON_UPDATE":
            return "DEFAULT CURRENT_TIMESTAMP"
        if isinstance(default, str) and default.startswith("'"):
            return f"DEFAULT {default}"
        return f"DEFAULT {default}"

    def table_options(self):
        return ""

    def column_def(self, col):
        parts = [self.quote_identifier(col["name"])]
        parts.append(self.translate_type(col["type"]))

        is_serial = col.get("pk") and col.get("autoincrement") and col["type"] in ("int", "bigint")
        if is_serial:
            # Replace type with SERIAL/BIGSERIAL (implies PK + autoincrement)
            parts[-1] = "BIGSERIAL" if col["type"] == "bigint" else "SERIAL"
        elif col.get("pk") and col.get("autoincrement"):
            parts.append(self.autoincrement_clause())
        elif col.get("pk"):
            parts.append("PRIMARY KEY")

        if col.get("not_null") and not is_serial:
            parts.append("NOT NULL")
        if "default" in col:
            parts.append(self.default_clause(col["default"]))

        # Handle enums as CHECK constraints
        if col["type"].startswith("enum("):
            enum_vals = col["type"][5:-1]  # extract values from enum('a','b','c')
            parts.append(f"CHECK ({self.quote_identifier(col['name'])} IN ({enum_vals}))")

        if col.get("unique") and not col.get("pk"):
            parts.append("UNIQUE")
        return " ".join(parts)

    def create_table(self, table_def):
        cols = []
        for col in table_def["columns"]:
            cols.append("    " + self.column_def(col))

        if "primary_key" in table_def:
            pk_cols = ", ".join(self.quote_identifier(c) for c in table_def["primary_key"])
            cols.append(f"    PRIMARY KEY ({pk_cols})")

        for fk in table_def.get("foreign_keys", []):
            fk_cols = ", ".join(self.quote_identifier(c) for c in fk["columns"])
            ref_cols = ", ".join(self.quote_identifier(c) for c in fk["ref_columns"])
            fk_name = fk.get("name")
            if not fk_name:
                fk_name = "fk_{}_{}".format(table_def["name"], fk["columns"][0])
            fk_def = f"    CONSTRAINT {self.quote_identifier(fk_name)} "
            fk_def += f"FOREIGN KEY ({fk_cols}) REFERENCES {self.quote_identifier(fk['ref_table'])} ({ref_cols})"
            if "on_delete" in fk:
                fk_def += f" ON DELETE {fk['on_delete']}"
            if "on_update" in fk:
                fk_def += f" ON UPDATE {fk['on_update']}"
            cols.append(fk_def)

        body = ",\n".join(cols)
        self.add(f"CREATE TABLE {self.quote_identifier(table_def['name'])} (\n{body}\n)")

    def create_indexes(self, table_def):
        for idx in table_def.get("indexes", []):
            unique = "UNIQUE " if idx.get("unique") else ""
            idx_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
            self.add(
                f"CREATE {unique}INDEX {self.quote_identifier(idx['name'])} "
                f"ON {self.quote_identifier(table_def['name'])} ({idx_cols})"
            )

    def on_conflict_ignore(self):
        return ""

    def insert_seed(self, table_name, rows, on_conflict="ignore"):
        if not rows:
            return
        cols = list(rows[0].keys())
        col_list = ", ".join(self.quote_identifier(c) for c in cols)
        for row in rows:
            values = []
            for c in cols:
                v = row.get(c)
                if v is None:
                    values.append("NULL")
                elif isinstance(v, bool):
                    values.append("TRUE" if v else "FALSE")
                elif isinstance(v, (int, float)):
                    values.append(str(v))
                else:
                    values.append(self.quote_string(str(v)))
            val_str = ", ".join(values)
            self.add(
                f"INSERT INTO {self.quote_identifier(table_name)} ({col_list}) VALUES ({val_str}) "
                f"ON CONFLICT DO NOTHING"
            )


class SQLiteEngine(DDLEngine):
    def __init__(self):
        super().__init__()

    def header(self, db_name):
        self.add(f"-- SQLite schema for {db_name}")
        self.add("PRAGMA foreign_keys = ON;")
        self.add_blank()

    def quote_identifier(self, name):
        return f'"{name}"'

    def autoincrement_clause(self):
        return "AUTOINCREMENT"

    def translate_type(self, t):
        if t == "boolean":
            return "INTEGER"
        if t == "int":
            return "INTEGER"
        if t == "bigint":
            return "INTEGER"
        if t.startswith("enum("):
            return "TEXT"
        if t.startswith("varchar("):
            return "TEXT"
        if t.startswith("decimal("):
            return "REAL"
        if t == "datetime":
            return "TEXT"
        if t == "date":
            return "TEXT"
        return t

    def default_clause(self, default):
        if default is True:
            return "DEFAULT 1"
        if default is False:
            return "DEFAULT 0"
        if default == "CURRENT_TIMESTAMP":
            return "DEFAULT (datetime('now'))"
        if default == "CURRENT_TIMESTAMP_ON_UPDATE":
            return "DEFAULT (datetime('now'))"
        if isinstance(default, str) and default.startswith("'"):
            return f"DEFAULT {default}"
        return f"DEFAULT {default}"

    def table_options(self):
        return ""

    def column_def(self, col):
        parts = [self.quote_identifier(col["name"])]
        parts.append(self.translate_type(col["type"]))

        if col.get("pk") and col.get("autoincrement"):
            parts.append("PRIMARY KEY AUTOINCREMENT")
        elif col.get("pk"):
            parts.append("PRIMARY KEY")

        if col.get("not_null") and not (col.get("pk") and col.get("autoincrement")):
            parts.append("NOT NULL")
        if "default" in col:
            parts.append(self.default_clause(col["default"]))

        if col.get("unique") and not col.get("pk"):
            parts.append("UNIQUE")
        return " ".join(parts)

    def create_table(self, table_def):
        cols = []
        for col in table_def["columns"]:
            cols.append("    " + self.column_def(col))

        if "primary_key" in table_def:
            pk_cols = ", ".join(self.quote_identifier(c) for c in table_def["primary_key"])
            cols.append(f"    PRIMARY KEY ({pk_cols})")

        # SQLite supports inline UNIQUE
        for idx in table_def.get("indexes", []):
            if idx.get("unique"):
                uq_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
                cols.append(f"    UNIQUE ({uq_cols})")

        for fk in table_def.get("foreign_keys", []):
            fk_cols = ", ".join(self.quote_identifier(c) for c in fk["columns"])
            ref_cols = ", ".join(self.quote_identifier(c) for c in fk["ref_columns"])
            fk_def = f"    FOREIGN KEY ({fk_cols}) REFERENCES {self.quote_identifier(fk['ref_table'])} ({ref_cols})"
            if "on_delete" in fk:
                fk_def += f" ON DELETE {fk['on_delete']}"
            if "on_update" in fk:
                fk_def += f" ON UPDATE {fk['on_update']}"
            cols.append(fk_def)

        body = ",\n".join(cols)
        self.add(f"CREATE TABLE IF NOT EXISTS {self.quote_identifier(table_def['name'])} (\n{body}\n)")

    def create_indexes(self, table_def):
        for idx in table_def.get("indexes", []):
            if idx.get("unique"):
                continue  # handled inline
            unique = "UNIQUE " if idx.get("unique") else ""
            idx_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
            self.add(
                f"CREATE {unique}INDEX IF NOT EXISTS {self.quote_identifier(idx['name'])} "
                f"ON {self.quote_identifier(table_def['name'])} ({idx_cols})"
            )

    def on_conflict_ignore(self):
        return ""

    def insert_seed(self, table_name, rows, on_conflict="ignore"):
        if not rows:
            return
        cols = list(rows[0].keys())
        col_list = ", ".join(self.quote_identifier(c) for c in cols)
        for row in rows:
            values = []
            for c in cols:
                v = row.get(c)
                if v is None:
                    values.append("NULL")
                elif isinstance(v, bool):
                    values.append("1" if v else "0")
                elif isinstance(v, (int, float)):
                    values.append(str(v))
                else:
                    values.append(self.quote_string(str(v)))
            val_str = ", ".join(values)
            self.add(
                f"INSERT OR IGNORE INTO {self.quote_identifier(table_name)} ({col_list}) VALUES ({val_str})"
            )

    def drop_table(self, table_name):
        self.add(f"DROP TABLE IF EXISTS {table_name}")

    def drop_database_sql(self, db_name):
        self.add(f"-- SQLite: database is a file, drop by deleting the file: {db_name}.db")


class SQLServerEngine(DDLEngine):
    def __init__(self):
        super().__init__()

    def header(self, db_name):
        self.add(f"-- SQL Server schema for {db_name}")
        self.add_blank()

    def create_database(self, db_name):
        self.add(f"IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = '{db_name}')")
        self.add(f"CREATE DATABASE [{db_name}]")

    def drop_database(self, db_name):
        self.add(f"IF EXISTS (SELECT name FROM sys.databases WHERE name = '{db_name}')")
        self.add(f"DROP DATABASE [{db_name}]")

    def drop_database_sql(self, db_name):
        self.add(f"IF EXISTS (SELECT name FROM sys.databases WHERE name = '{db_name}')")
        self.add(f"DROP DATABASE [{db_name}]")

    def use_database(self, db_name):
        self.add(f"USE [{db_name}]")

    def quote_identifier(self, name):
        return f"[{name}]"

    def autoincrement_clause(self):
        return "IDENTITY(1,1)"

    def translate_type(self, t):
        if t == "boolean":
            return "BIT"
        if t == "int":
            return "INT"
        if t == "bigint":
            return "BIGINT"
        if t.startswith("enum("):
            return "NVARCHAR(50)"
        if t.startswith("varchar("):
            return t.replace("varchar", "NVARCHAR")
        if t == "text":
            return "NVARCHAR(MAX)"
        if t == "datetime":
            return "DATETIME2"
        if t == "date":
            return "DATE"
        return t

    def default_clause(self, default):
        if default is True:
            return "DEFAULT 1"
        if default is False:
            return "DEFAULT 0"
        if default == "CURRENT_TIMESTAMP":
            return "DEFAULT GETDATE()"
        if default == "CURRENT_TIMESTAMP_ON_UPDATE":
            return "DEFAULT GETDATE()"
        if isinstance(default, str) and default.startswith("'"):
            return f"DEFAULT {default}"
        return f"DEFAULT {default}"

    def table_options(self):
        return ""

    def column_def(self, col):
        parts = [self.quote_identifier(col["name"])]
        parts.append(self.translate_type(col["type"]))

        if col.get("pk") and col.get("autoincrement"):
            parts.append(self.autoincrement_clause())
            parts.append("PRIMARY KEY")
        elif col.get("pk"):
            parts.append("PRIMARY KEY")

        if col.get("not_null") and not (col.get("pk") and col.get("autoincrement")):
            parts.append("NOT NULL")
        if "default" in col:
            parts.append(self.default_clause(col["default"]))

        if col.get("unique") and not col.get("pk"):
            parts.append("UNIQUE")
        return " ".join(parts)

    def create_table(self, table_def):
        cols = []
        for col in table_def["columns"]:
            cols.append("    " + self.column_def(col))

        if "primary_key" in table_def:
            pk_cols = ", ".join(self.quote_identifier(c) for c in table_def["primary_key"])
            cols.append(f"    PRIMARY KEY ({pk_cols})")

        for fk in table_def.get("foreign_keys", []):
            fk_cols = ", ".join(self.quote_identifier(c) for c in fk["columns"])
            ref_cols = ", ".join(self.quote_identifier(c) for c in fk["ref_columns"])
            fk_name = fk.get("name")
            if not fk_name:
                fk_name = "fk_{}_{}".format(table_def["name"], fk["columns"][0])
            fk_def = f"    CONSTRAINT [{fk_name}] "
            fk_def += f"FOREIGN KEY ({fk_cols}) REFERENCES {self.quote_identifier(fk['ref_table'])} ({ref_cols})"
            if "on_delete" in fk:
                fk_def += f" ON DELETE {fk['on_delete']}"
            if "on_update" in fk:
                fk_def += f" ON UPDATE {fk['on_update']}"
            cols.append(fk_def)

        body = ",\n".join(cols)
        self.add(f"CREATE TABLE {self.quote_identifier(table_def['name'])} (\n{body}\n)")

    def create_indexes(self, table_def):
        for idx in table_def.get("indexes", []):
            unique = "UNIQUE " if idx.get("unique") else ""
            idx_cols = ", ".join(self.quote_identifier(c) for c in idx["columns"])
            idx_name = idx["name"]
            table_name = table_def["name"]
            self.add(
                f"CREATE {unique}INDEX {self.quote_identifier(idx_name)} "
                f"ON {self.quote_identifier(table_name)} ({idx_cols})"
            )

    def on_conflict_ignore(self):
        return ""

    def insert_seed(self, table_name, rows, on_conflict="ignore"):
        if not rows:
            return
        cols = list(rows[0].keys())
        col_list = ", ".join(self.quote_identifier(c) for c in cols)
        for row in rows:
            values = []
            for c in cols:
                v = row.get(c)
                if v is None:
                    values.append("NULL")
                elif isinstance(v, bool):
                    values.append("1" if v else "0")
                elif isinstance(v, (int, float)):
                    values.append(str(v))
                else:
                    values.append(self.quote_string(str(v)))
            val_str = ", ".join(values)
            conflict_col = cols[0]
            self.add(
                f"IF NOT EXISTS (SELECT 1 FROM {self.quote_identifier(table_name)} "
                f"WHERE {self.quote_identifier(conflict_col)} = {values[0]}) "
                f"INSERT INTO {self.quote_identifier(table_name)} ({col_list}) VALUES ({val_str})"
            )

    def drop_table(self, table_name):
        self.add(f"IF OBJECT_ID('{table_name}', 'U') IS NOT NULL DROP TABLE {self.quote_identifier(table_name)}")


# ============================================================================
# GENERADOR PRINCIPAL
# ============================================================================

ENGINE_MAP = {
    "mysql": MySQLEngine,
    "postgresql": PostgreSQLEngine,
    "sqlite": SQLiteEngine,
    "sqlserver": SQLServerEngine,
}


def generate_database(engine_name, db_name, tables, seeds, title, output_file=None):
    """Generate DDL for a single database. Returns the SQL as a string."""
    if engine_name not in ENGINE_MAP:
        raise ValueError(f"Unknown engine: {engine_name}. Supported: {', '.join(ENGINE_MAP.keys())}")

    engine = ENGINE_MAP[engine_name]()

    engine.header(db_name)
    engine.comment_sql(title)
    engine.comment_sql(f"Engine: {engine_name}")
    engine.comment_sql("Generado por modules/schema_generator.py")
    engine.add_blank()

    engine.drop_database_sql(db_name)
    engine.create_database(db_name)
    engine.use_database(db_name)
    engine.add_blank()

    for table_def in tables:
        engine.table_separator(table_def["name"])
        engine.create_table(table_def)
        engine.create_indexes(table_def)

    engine.add_blank()
    engine.comment_sql("--- Datos iniciales ---")
    for seed in seeds:
        engine.add_blank()
        if "comment" in seed:
            engine.comment_sql(seed["comment"])
        engine.insert_seed(seed["table"], seed["rows"])

    # --- FOOTER ---
    engine.add_blank()
    engine.add_blank()
    engine.comment_sql("=== FIN DEL SCRIPT ===")
    engine.comment_sql(f"Schema generado para engine: {engine_name}")

    sql = "\n".join(engine.statements) + "\n"

    if output_file:
        os.makedirs(os.path.dirname(output_file) or ".", exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(sql)

    return sql


def generate_schema(engine_name, output_file=None):
    """Generate the combined schema (taurus_admin + taurus_wms + taurus_intercambio) for the specified engine."""
    if engine_name not in ENGINE_MAP:
        raise ValueError(f"Unknown engine: {engine_name}. Supported: {', '.join(ENGINE_MAP.keys())}")

    admin_sql = generate_database(
        engine_name, "taurus_admin", ADMIN_TABLES, ADMIN_SEEDS,
        "TAURUS WMS - Schema para taurus_admin",
    )
    wms_sql = generate_database(
        engine_name, "taurus_wms", WMS_TABLES, WMS_SEEDS,
        "TAURUS WMS - Schema para taurus_wms (datos operativos)",
    )
    intercambio_sql = generate_database(
        engine_name, "taurus_intercambio", INTERCAMBIO_TABLES, [],
        "TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos)",
    )

    sql = admin_sql + "\n" + wms_sql + "\n" + intercambio_sql

    if output_file:
        os.makedirs(os.path.dirname(output_file) or ".", exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(sql)

    return sql


def generate_migrations(engine_name, migrations_dir="docs/migrations"):
    """Generate create_admin_<engine>.sql, create_wms_<engine>.sql and create_intercambio_<engine>.sql."""
    generate_database(
        engine_name, "taurus_admin", ADMIN_TABLES, ADMIN_SEEDS,
        "TAURUS WMS - Schema para taurus_admin",
        os.path.join(migrations_dir, f"create_admin_{engine_name}.sql"),
    )
    generate_database(
        engine_name, "taurus_wms", WMS_TABLES, WMS_SEEDS,
        "TAURUS WMS - Schema para taurus_wms (datos operativos)",
        os.path.join(migrations_dir, f"create_wms_{engine_name}.sql"),
    )
    generate_database(
        engine_name, "taurus_intercambio", INTERCAMBIO_TABLES, [],
        "TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos)",
        os.path.join(migrations_dir, f"create_intercambio_{engine_name}.sql"),
    )


def main():
    parser = argparse.ArgumentParser(description="Generador de schema multi-engine para Taurus WMS")
    parser.add_argument("--engine", choices=["mysql", "postgresql", "sqlite", "sqlserver"],
                        help="Motor de BD target")
    parser.add_argument("--all", action="store_true",
                        help="Genera los 4 archivos de schema (mysql, postgresql, sqlite, sqlserver)")
    parser.add_argument("--output", "-o", type=str,
                        help="Archivo de salida (default: stdout)")
    parser.add_argument("--output-dir", type=str, default=".",
                        help="Directorio de salida para --all (default: .)")
    args = parser.parse_args()

    if args.all:
        for eng in ["mysql", "postgresql", "sqlite", "sqlserver"]:
            out_path = os.path.join(args.output_dir, f"schema_{eng}.sql")
            print(f"Generando {out_path} ...")
            generate_schema(eng, out_path)
            print(f"Generando docs/migrations/create_admin_{eng}.sql y create_wms_{eng}.sql ...")
            generate_migrations(eng)
        print("Listo.")
    elif args.engine:
        if args.output:
            generate_schema(args.engine, args.output)
            print(f"Generado: {args.output}")
        else:
            print(generate_schema(args.engine))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
