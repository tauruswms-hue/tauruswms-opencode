-- SQLite schema for taurus_admin;
PRAGMA foreign_keys = ON;

-- TAURUS WMS - Schema para taurus_admin;
-- Engine: sqlite;
-- Generado por modules/schema_generator.py;

-- SQLite: database is a file, drop by deleting the file: taurus_admin.db;


-- --- admin_usuarios ---;
CREATE TABLE IF NOT EXISTS "admin_usuarios" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "username" TEXT NOT NULL UNIQUE,
    "password_hash" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "email" TEXT,
    "rol" TEXT DEFAULT 'ADMIN',
    "activo" INTEGER DEFAULT 1,
    "ultimo_acceso" TEXT,
    "created_at" TEXT DEFAULT (datetime('now')),
    "updated_at" TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_username" ON "admin_usuarios" ("username");
CREATE INDEX IF NOT EXISTS "idx_rol" ON "admin_usuarios" ("rol");

-- --- roles ---;
CREATE TABLE IF NOT EXISTS "roles" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nombre" TEXT NOT NULL,
    "descripcion" TEXT,
    "activo" INTEGER DEFAULT 1,
    "created_at" TEXT DEFAULT (datetime('now')),
    "updated_at" TEXT DEFAULT (datetime('now')),
    UNIQUE ("nombre")
);
CREATE INDEX IF NOT EXISTS "idx_roles_activo" ON "roles" ("activo");

-- --- tenants ---;
CREATE TABLE IF NOT EXISTS "tenants" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL UNIQUE,
    "nombre" TEXT NOT NULL,
    "razon_social" TEXT,
    "cuit" TEXT,
    "direccion" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER DEFAULT 1,
    "created_at" TEXT DEFAULT (datetime('now')),
    "updated_at" TEXT DEFAULT (datetime('now')),
    "nombredelalmacen" TEXT,
    "metodosdepicking" text,
    "metodo_picking_default" TEXT NOT NULL DEFAULT 'libre',
    "bajostock" REAL DEFAULT 0,
    "dias_filtro_fechas" INTEGER DEFAULT 30,
    "contexto" text,
    "prompt" text,
    "proveedor_api_ia" text,
    "modelo_api_ia" text,
    "api_key" text,
    "api_token" TEXT,
    "sesion_version" INTEGER NOT NULL DEFAULT 0,
    "intercambio_frecuencia_min" INTEGER,
    "intercambio_ultima_corrida" TEXT,
    "dias_aviso_vencimiento" INTEGER NOT NULL DEFAULT 30,
    "bloquear_vencidos" INTEGER NOT NULL DEFAULT 1,
    "conteo_ciclico_dias" INTEGER
);
CREATE INDEX IF NOT EXISTS "idx_codigo" ON "tenants" ("codigo");
CREATE INDEX IF NOT EXISTS "idx_activo" ON "tenants" ("activo");

-- --- usuarios ---;
CREATE TABLE IF NOT EXISTS "usuarios" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "username" TEXT NOT NULL UNIQUE,
    "password_hash" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "email" TEXT,
    "rol" TEXT DEFAULT 'OPERADOR',
    "tenant_id" INTEGER NOT NULL,
    "activo" INTEGER DEFAULT 1,
    "ultimo_acceso" TEXT,
    "created_at" TEXT DEFAULT (datetime('now')),
    "updated_at" TEXT DEFAULT (datetime('now')),
    "sidebar_preferences" text,
    "sesion_version" INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY ("tenant_id") REFERENCES "tenants" ("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_tenant" ON "usuarios" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_rol" ON "usuarios" ("rol");

-- --- tenant_modulos ---;
CREATE TABLE IF NOT EXISTS "tenant_modulos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_id" INTEGER NOT NULL,
    "modulo" TEXT NOT NULL,
    "habilitado" INTEGER NOT NULL DEFAULT 1,
    "updated_at" TEXT DEFAULT (datetime('now')),
    UNIQUE ("tenant_id", "modulo"),
    FOREIGN KEY ("tenant_id") REFERENCES "tenants" ("id") ON DELETE CASCADE
);

-- --- configuracion ---;
CREATE TABLE IF NOT EXISTS "configuracion" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "clave" TEXT NOT NULL UNIQUE,
    "valor" text,
    "descripcion" TEXT,
    "updated_at" TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_clave" ON "configuracion" ("clave");

-- --- audit_logs ---;
CREATE TABLE IF NOT EXISTS "audit_logs" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "usuario_id" INTEGER,
    "usuario_nombre" TEXT,
    "accion" TEXT NOT NULL,
    "modulo" TEXT NOT NULL,
    "detalle" text,
    "ip_address" TEXT,
    "user_agent" TEXT,
    "created_at" TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_usuario" ON "audit_logs" ("usuario_id");
CREATE INDEX IF NOT EXISTS "idx_accion" ON "audit_logs" ("accion");
CREATE INDEX IF NOT EXISTS "idx_modulo" ON "audit_logs" ("modulo");
CREATE INDEX IF NOT EXISTS "idx_fecha" ON "audit_logs" ("created_at");

-- --- roles_rutas ---;
CREATE TABLE IF NOT EXISTS "roles_rutas" (
    "rol" TEXT NOT NULL,
    "ruta" TEXT NOT NULL,
    PRIMARY KEY ("rol", "ruta")
);

-- --- Datos iniciales ---;

-- Roles por defecto del sistema;
INSERT OR IGNORE INTO "roles" ("nombre", "descripcion", "activo") VALUES ('ADMIN', 'Acceso total a todas las rutas', 1);
INSERT OR IGNORE INTO "roles" ("nombre", "descripcion", "activo") VALUES ('OPERADOR', 'Rutas operativas del WMS', 1);
INSERT OR IGNORE INTO "roles" ("nombre", "descripcion", "activo") VALUES ('CONSULTA', 'Acceso de solo lectura', 1);

INSERT OR IGNORE INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('app_version', '1.0.0', 'Version actual de la aplicacion');
INSERT OR IGNORE INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('app_name', 'Taurus WMS', 'Nombre de la aplicacion');
INSERT OR IGNORE INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('mantenimiento', 'false', 'Modo mantenimiento (true/false)');

-- Permisos de rutas por rol;
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('ADMIN', '*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/imagen/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/distribucion/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/fichas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/generar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/sugeridos');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/probar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/consola/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/comando/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/indicador/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/consultas/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/mover/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/crear');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/equipo/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/crear');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/tomar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/equipo/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/anular/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/plantilla-datos/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/nuevo');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/editar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/eliminar_masivo');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/picking_json');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/preparacion/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/preparar_masivo');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/resumen_preparar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/cambiar_ruta_transporte');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/filtros/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/contenedor_stock');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/nueva');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/buscar_*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/guardar_item');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/eliminar_item/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/cerrar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/eliminar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/confirmar_stock/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/anular/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/nueva');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/guardar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/confirmar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/modificar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/anular/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/buscar_*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/tipos_ubicacion');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho/despachar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho/despachar_masivo');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/editar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/importar');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario/crear');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/parametros');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/actualizar_parametros');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/movil');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/movil/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/sidebar-preferences');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/imagen/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/distribucion/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/fichas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/ubicaciones');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/tipoubicacion');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/proveedores');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/clientes');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/categorias');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/unidades');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/transportes');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/rutas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/zonas');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/tipos-almacenamiento');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/consola/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/consultas/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/inventario');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/inventario/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/picking');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/picking/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/clases-pedido');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/filtros/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/buscar_contenedores');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/contenedor_stock');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones/buscar_*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc/buscar_*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/despacho');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable/exportar/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable/plantilla/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/inventario');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/inventario/ver/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/parametros');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/reportes');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/reportes/*');
INSERT OR IGNORE INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/sidebar-preferences');


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlite;

-- SQLite schema for taurus_wms;
PRAGMA foreign_keys = ON;

-- TAURUS WMS - Schema para taurus_wms (datos operativos);
-- Engine: sqlite;
-- Generado por modules/schema_generator.py;

-- SQLite: database is a file, drop by deleting the file: taurus_wms.db;


-- --- zonas ---;
CREATE TABLE IF NOT EXISTS "zonas" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_zona_activo" ON "zonas" ("activo");
CREATE INDEX IF NOT EXISTS "idx_zonas_tenant" ON "zonas" ("tenant_id");

-- --- tipoubicacion ---;
CREATE TABLE IF NOT EXISTS "tipoubicacion" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "descripcion" TEXT NOT NULL,
    "operacion" char(1),
    "soporte_picking" INTEGER NOT NULL DEFAULT 0,
    "tenant_id" INTEGER
);
CREATE INDEX IF NOT EXISTS "idx_tipoubicacion_tenant" ON "tipoubicacion" ("tenant_id");

-- --- tipos_almacenamiento ---;
CREATE TABLE IF NOT EXISTS "tipos_almacenamiento" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "descripcion" TEXT,
    "automatizado" INTEGER NOT NULL DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_tipos_almac_tenant" ON "tipos_almacenamiento" ("tenant_id");

-- --- categorias ---;
CREATE TABLE IF NOT EXISTS "categorias" (
    "id_categoria" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_categorias_tenant" ON "categorias" ("tenant_id");

-- --- proveedores ---;
CREATE TABLE IF NOT EXISTS "proveedores" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "direccion" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_proveedores_tenant" ON "proveedores" ("tenant_id");

-- --- rutas ---;
CREATE TABLE IF NOT EXISTS "rutas" (
    "id_ruta" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nombre_ruta" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("nombre_ruta", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_rutas_tenant" ON "rutas" ("tenant_id");

-- --- unidades_medida ---;
CREATE TABLE IF NOT EXISTS "unidades_medida" (
    "id_unidad" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "simbolo" TEXT,
    "tipo_magnitud" TEXT DEFAULT 'CANTIDAD',
    "conversion_a_base" REAL DEFAULT 1.0,
    "unidad_base_referencia" TEXT,
    "decimales_permitidos" INTEGER DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_unidades_tenant" ON "unidades_medida" ("tenant_id");

-- --- ubicaciones ---;
CREATE TABLE IF NOT EXISTS "ubicaciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT,
    "descipcion" TEXT,
    "tipoubicacion" INTEGER,
    "id_tipo_almacenamiento" INTEGER,
    "zona" TEXT,
    "id_zona" INTEGER,
    "pasillo" TEXT,
    "estante" TEXT,
    "nivel" TEXT,
    "posicion" TEXT,
    "coordenadaA" TEXT,
    "coordenadaB" TEXT,
    "coordenadaC" TEXT,
    "coordenadaD" TEXT,
    "capacidad_maxima" INTEGER NOT NULL DEFAULT 0,
    "peso_maximo" REAL NOT NULL DEFAULT 0,
    "volumen_maximo" REAL NOT NULL DEFAULT 0,
    "ocupado" INTEGER NOT NULL DEFAULT 0,
    "disponible_entrada" INTEGER NOT NULL DEFAULT 1,
    "disponible_salida" INTEGER NOT NULL DEFAULT 1,
    "orden_picking" INTEGER NOT NULL DEFAULT 0,
    "indicador" INTEGER,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_zona") REFERENCES "zonas" ("id") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_tipo_almacenamiento") REFERENCES "tipos_almacenamiento" ("id") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_ubicaciones_tenant" ON "ubicaciones" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_ubi_zona" ON "ubicaciones" ("id_zona");
CREATE INDEX IF NOT EXISTS "idx_ubi_tipo" ON "ubicaciones" ("tipoubicacion");
CREATE INDEX IF NOT EXISTS "idx_ubi_tipo_almac" ON "ubicaciones" ("id_tipo_almacenamiento");

-- --- transportes ---;
CREATE TABLE IF NOT EXISTS "transportes" (
    "id_transporte" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "id_muelle_salida" INTEGER,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_muelle_salida") REFERENCES "ubicaciones" ("id")
);
CREATE INDEX IF NOT EXISTS "idx_transportes_tenant" ON "transportes" ("tenant_id");

-- --- transporte_rutas ---;
CREATE TABLE IF NOT EXISTS "transporte_rutas" (
    "id_transporte" INTEGER NOT NULL,
    "id_ruta" INTEGER NOT NULL,
    "observaciones" text,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_transporte", "id_ruta"),
    FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE CASCADE,
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_transporte_rutas_tenant" ON "transporte_rutas" ("tenant_id");

-- --- clientes ---;
CREATE TABLE IF NOT EXISTS "clientes" (
    "id_cliente" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "nombre_fantasia" TEXT,
    "cuit" TEXT,
    "direccion" TEXT,
    "localidad" TEXT,
    "provincia" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "contacto_nombre" TEXT,
    "sitio_web" TEXT,
    "id_ruta" INTEGER,
    "id_transporte_predeterminado" INTEGER,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_transporte_predeterminado") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_clientes_tenant" ON "clientes" ("tenant_id");

-- --- cliente_contactos ---;
CREATE TABLE IF NOT EXISTS "cliente_contactos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_cliente" INTEGER NOT NULL,
    "nombre" TEXT NOT NULL,
    "apellido" TEXT,
    "departamento" TEXT,
    "rol" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_cliente_contactos_cliente" ON "cliente_contactos" ("id_cliente");
CREATE INDEX IF NOT EXISTS "idx_cliente_contactos_tenant" ON "cliente_contactos" ("tenant_id");

-- --- materiales ---;
CREATE TABLE IF NOT EXISTS "materiales" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "codigo_barras" TEXT,
    "codigo_alternativo" TEXT,
    "codigo_proveedor" TEXT,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "categoria_id" INTEGER,
    "stock_minimo" REAL DEFAULT 0,
    "stock_maximo" REAL DEFAULT 0,
    "stock_reposicion" REAL DEFAULT 0,
    "unidad_medida_id" INTEGER,
    "trazabilidad" TEXT NOT NULL DEFAULT 'ninguna',
    "metodo_picking" TEXT NOT NULL DEFAULT 'libre',
    "peso_bruto" REAL,
    "peso_neto" REAL,
    "volumen" REAL,
    "volumen_unidad_id" INTEGER,
    "imagen_ruta" TEXT,
    "costo_promedio" REAL DEFAULT 0,
    "ultimo_costo" REAL DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("categoria_id") REFERENCES "categorias" ("id_categoria") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_materiales_tenant" ON "materiales" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_mat_categoria" ON "materiales" ("categoria_id");
CREATE INDEX IF NOT EXISTS "idx_mat_codigo_barras" ON "materiales" ("codigo_barras");

-- --- material_proveedor ---;
CREATE TABLE IF NOT EXISTS "material_proveedor" (
    "id_material" INTEGER NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "codigo_referencia_prov" TEXT,
    "es_habitual" INTEGER NOT NULL DEFAULT 0,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_material", "id_proveedor"),
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_matprov_tenant" ON "material_proveedor" ("tenant_id");

-- --- material_presentaciones ---;
CREATE TABLE IF NOT EXISTS "material_presentaciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_material" INTEGER NOT NULL,
    "nombre" TEXT NOT NULL,
    "codigo_barras" TEXT,
    "cantidad_unidades" REAL NOT NULL DEFAULT 1.0,
    "peso_bruto" REAL,
    "peso_neto" REAL,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo_barras", "tenant_id"),
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_matpres_tenant" ON "material_presentaciones" ("tenant_id");

-- --- stockcontable ---;
CREATE TABLE IF NOT EXISTS "stockcontable" (
    "ID" INTEGER PRIMARY KEY AUTOINCREMENT,
    "Ubicacion" INTEGER NOT NULL,
    "Material" INTEGER NOT NULL,
    "Lote" TEXT NOT NULL DEFAULT 'UNICO',
    "TipoStock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "UltimaEntrada" TEXT,
    "UltimaSalida" TEXT,
    "UltimoMovimiento" TEXT,
    "UsuarioUltimoMov" TEXT,
    "FechaVencimiento" TEXT,
    "StockTotal" REAL NOT NULL DEFAULT 0,
    "StockDisponible" REAL NOT NULL DEFAULT 0,
    "StockEntrando" REAL NOT NULL DEFAULT 0,
    "StockSaliendo" REAL NOT NULL DEFAULT 0,
    "IDContenedor" TEXT NOT NULL,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("Ubicacion", "Material", "IDContenedor"),
    FOREIGN KEY ("Ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("Material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_material" ON "stockcontable" ("Material");
CREATE INDEX IF NOT EXISTS "idx_ubicacion" ON "stockcontable" ("Ubicacion");
CREATE INDEX IF NOT EXISTS "idx_lote" ON "stockcontable" ("Lote");
CREATE INDEX IF NOT EXISTS "idx_tipo_stock" ON "stockcontable" ("TipoStock");
CREATE INDEX IF NOT EXISTS "idx_contenedor" ON "stockcontable" ("IDContenedor");
CREATE INDEX IF NOT EXISTS "idx_stockcontable_tenant" ON "stockcontable" ("tenant_id");

-- --- stock_movimientos ---;
CREATE TABLE IF NOT EXISTS "stock_movimientos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_id" INTEGER,
    "fecha" TEXT NOT NULL,
    "usuario" TEXT,
    "accion" TEXT NOT NULL,
    "modulo" TEXT,
    "id_ubicacion" INTEGER,
    "id_material" INTEGER,
    "id_contenedor" TEXT,
    "lote" TEXT,
    "tipo_stock" TEXT,
    "cantidad" REAL,
    "detalle" TEXT,
    "documento" TEXT,
    "salida_publicada" INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS "idx_stockmov_tenant" ON "stock_movimientos" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_stockmov_salida" ON "stock_movimientos" ("accion", "salida_publicada");
CREATE INDEX IF NOT EXISTS "idx_stockmov_fecha" ON "stock_movimientos" ("fecha");
CREATE INDEX IF NOT EXISTS "idx_stockmov_material" ON "stock_movimientos" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_stockmov_ubicacion" ON "stock_movimientos" ("id_ubicacion");
CREATE INDEX IF NOT EXISTS "idx_stockmov_contenedor" ON "stock_movimientos" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_stockmov_documento" ON "stock_movimientos" ("tenant_id", "documento");

-- --- clases_pedido ---;
CREATE TABLE IF NOT EXISTS "clases_pedido" (
    "id_clase" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nombre" TEXT NOT NULL,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("nombre", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_clases_pedido_tenant" ON "clases_pedido" ("tenant_id");

-- --- recepciones_cabecera ---;
CREATE TABLE IF NOT EXISTS "recepciones_cabecera" (
    "id_recepcion" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "referencia_externa" TEXT,
    "estado" TEXT NOT NULL DEFAULT 'Abierta',
    "id_contenedor" TEXT NOT NULL,
    "id_ubicacion_recep" INTEGER NOT NULL,
    "id_ubicacion_destino" INTEGER,
    "observaciones" text,
    "fecha_recepcion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_cierre" TEXT,
    "usuario_creacion" TEXT NOT NULL,
    "usuario_cierre" TEXT,
    "tenant_id" INTEGER,
    "salida_publicada" INTEGER NOT NULL DEFAULT 0,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_recep") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_rec_salida" ON "recepciones_cabecera" ("estado", "salida_publicada");
CREATE INDEX IF NOT EXISTS "idx_rec_proveedor" ON "recepciones_cabecera" ("id_proveedor");
CREATE INDEX IF NOT EXISTS "idx_rec_referencia" ON "recepciones_cabecera" ("id_proveedor", "referencia_externa");
CREATE INDEX IF NOT EXISTS "idx_rec_estado" ON "recepciones_cabecera" ("estado");
CREATE INDEX IF NOT EXISTS "idx_rec_contenedor" ON "recepciones_cabecera" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_rec_ubicrec" ON "recepciones_cabecera" ("id_ubicacion_recep");
CREATE INDEX IF NOT EXISTS "idx_rec_ubicdest" ON "recepciones_cabecera" ("id_ubicacion_destino");
CREATE INDEX IF NOT EXISTS "idx_rec_fecha" ON "recepciones_cabecera" ("fecha_recepcion");
CREATE INDEX IF NOT EXISTS "idx_recepciones_cab_tenant" ON "recepciones_cabecera" ("tenant_id");

-- --- recepciones_detalle ---;
CREATE TABLE IF NOT EXISTS "recepciones_detalle" (
    "id_detalle" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_recepcion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" TEXT NOT NULL DEFAULT '',
    "lote" TEXT NOT NULL DEFAULT 'UNICO',
    "fecha_vencimiento" TEXT,
    "cantidad_esperada" REAL NOT NULL DEFAULT 0,
    "cantidad_recibida" REAL NOT NULL DEFAULT 0,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "observaciones" text,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("id_recepcion", "id_contenedor", "id_material", "lote", "tipo_stock"),
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_det_recepcion" ON "recepciones_detalle" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_det_contenedor" ON "recepciones_detalle" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_det_material" ON "recepciones_detalle" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_det_lote" ON "recepciones_detalle" ("lote");
CREATE INDEX IF NOT EXISTS "idx_recepciones_det_tenant" ON "recepciones_detalle" ("tenant_id");

-- --- pedidos_cabecera ---;
CREATE TABLE IF NOT EXISTS "pedidos_cabecera" (
    "id_pedido" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nro_pedido" TEXT NOT NULL,
    "id_cliente" INTEGER NOT NULL,
    "id_clase" INTEGER,
    "fecha_pedido" TEXT NOT NULL,
    "id_ruta" INTEGER,
    "id_transporte" INTEGER,
    "direccion_entrega" TEXT,
    "observaciones" text,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "fecha_despacho" TEXT,
    "usuario_despacho" TEXT,
    "tenant_id" INTEGER,
    "salida_estado" TEXT,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("nro_pedido", "tenant_id"),
    FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_clase") REFERENCES "clases_pedido" ("id_clase") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_pedido_cliente" ON "pedidos_cabecera" ("id_cliente");
CREATE INDEX IF NOT EXISTS "idx_pedido_estado" ON "pedidos_cabecera" ("estado");
CREATE INDEX IF NOT EXISTS "idx_pedido_fecha" ON "pedidos_cabecera" ("fecha_pedido");
CREATE INDEX IF NOT EXISTS "idx_pedidos_cab_tenant" ON "pedidos_cabecera" ("tenant_id");

-- --- pedidos_detalle ---;
CREATE TABLE IF NOT EXISTS "pedidos_detalle" (
    "id_detalle" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "cantidad" REAL NOT NULL DEFAULT 0,
    "Cantidad_preparada" REAL NOT NULL DEFAULT 0,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_pd_pedido" ON "pedidos_detalle" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_pd_material" ON "pedidos_detalle" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_pedidos_det_tenant" ON "pedidos_detalle" ("tenant_id");

-- --- pedidos_picking ---;
CREATE TABLE IF NOT EXISTS "pedidos_picking" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "cantidad" REAL NOT NULL DEFAULT 0,
    "id_ubicacion_origen" INTEGER NOT NULL,
    "contenedor_origen" TEXT NOT NULL,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "contenedor_destino" TEXT NOT NULL,
    "usuario" TEXT,
    "fecha" TEXT NOT NULL,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_ppk_pedido" ON "pedidos_picking" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_ppk_contenedor" ON "pedidos_picking" ("contenedor_destino");
CREATE INDEX IF NOT EXISTS "idx_ppk_tenant" ON "pedidos_picking" ("tenant_id");

-- --- omc ---;
CREATE TABLE IF NOT EXISTS "omc" (
    "id_omc" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "id_contenedor" TEXT,
    "id_contenedor_destino" TEXT,
    "id_ubicacion_origen" INTEGER,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "id_recepcion" INTEGER,
    "id_pedido" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "observaciones" text,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_confirmacion" TEXT,
    "fecha_anulacion" TEXT,
    "usuario_creacion" TEXT NOT NULL,
    "usuario_confirmacion" TEXT,
    "usuario_anulacion" TEXT,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_omc_contenedor" ON "omc" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_omc_origen" ON "omc" ("id_ubicacion_origen");
CREATE INDEX IF NOT EXISTS "idx_omc_destino" ON "omc" ("id_ubicacion_destino");
CREATE INDEX IF NOT EXISTS "idx_omc_estado" ON "omc" ("estado");
CREATE INDEX IF NOT EXISTS "idx_omc_recepcion" ON "omc" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_omc_pedido" ON "omc" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_omc_tenant" ON "omc" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_omc_fecha" ON "omc" ("fecha_creacion");

-- --- omc_contenedores ---;
CREATE TABLE IF NOT EXISTS "omc_contenedores" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_omc" INTEGER NOT NULL,
    "id_contenedor" TEXT NOT NULL,
    "id_contenedor_destino" TEXT,
    "id_ubicacion_origen" INTEGER NOT NULL,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_omc") REFERENCES "omc" ("id_omc") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_omc_cont_tenant" ON "omc_contenedores" ("tenant_id");

-- --- vlm_guardados ---;
CREATE TABLE IF NOT EXISTS "vlm_guardados" (
    "id_guardado" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "id_recepcion" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "usuario_confirmacion" TEXT,
    "fecha_confirmacion" TEXT,
    "boca" INTEGER,
    "modo_validar" TEXT,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_guardados_recepcion" ON "vlm_guardados" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_vlm_guardados_tenant" ON "vlm_guardados" ("tenant_id");

-- --- vlm_guardados_detalle ---;
CREATE TABLE IF NOT EXISTS "vlm_guardados_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_guardado" INTEGER NOT NULL,
    "bandeja" TEXT,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT NOT NULL,
    "tipo_stock" TEXT NOT NULL,
    "fecha_vencimiento" TEXT,
    "cantidad" REAL NOT NULL,
    "id_contenedor_origen" TEXT NOT NULL,
    "id_contenedor_destino" TEXT,
    "modo" TEXT,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_guardado" TEXT,
    "fecha_guardado" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_guardado") REFERENCES "vlm_guardados" ("id_guardado") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_det_guardado" ON "vlm_guardados_detalle" ("id_guardado");
CREATE INDEX IF NOT EXISTS "idx_vlm_det_tenant" ON "vlm_guardados_detalle" ("tenant_id");

-- --- vlm_pickings ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings" (
    "id_picking" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "usuario_fin" TEXT,
    "fecha_fin" TEXT,
    "boca" INTEGER,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pickings_equipo_estado" ON "vlm_pickings" ("equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_pickings_tenant" ON "vlm_pickings" ("tenant_id");

-- --- vlm_pickings_pedidos ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings_pedidos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "contenedor" TEXT NOT NULL,
    "tenant_id" INTEGER,
    UNIQUE ("id_picking", "cajon"),
    UNIQUE ("id_picking", "id_pedido"),
    FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pkp_pedido" ON "vlm_pickings_pedidos" ("id_pedido");

-- --- vlm_pickings_detalle ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "id_detalle_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "bandeja" TEXT,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT NOT NULL,
    "tipo_stock" TEXT NOT NULL,
    "id_contenedor" TEXT NOT NULL,
    "contenedor_destino" TEXT NOT NULL,
    "cantidad" REAL NOT NULL,
    "cantidad_tomada" REAL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario" TEXT,
    "fecha" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_picking" ON "vlm_pickings_detalle" ("id_picking");
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_pedido" ON "vlm_pickings_detalle" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_tenant" ON "vlm_pickings_detalle" ("tenant_id");

-- --- vlm_inventarios ---;
CREATE TABLE IF NOT EXISTS "vlm_inventarios" (
    "id_vlm_inventario" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_inventario" INTEGER NOT NULL,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "boca" INTEGER,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("id_inventario"),
    FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_inventarios_equipo_estado" ON "vlm_inventarios" ("equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_inventarios_tenant" ON "vlm_inventarios" ("tenant_id");

-- --- vlm_equipos ---;
CREATE TABLE IF NOT EXISTS "vlm_equipos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "tipo" TEXT NOT NULL DEFAULT 'VLM',
    "marca" TEXT,
    "modelo" TEXT,
    "bocas" INTEGER NOT NULL DEFAULT 1,
    "estaciones_boca1" TEXT,
    "estaciones_boca2" TEXT,
    "indicador" TEXT NOT NULL DEFAULT 'led',
    "indicador_max" INTEGER NOT NULL DEFAULT 32,
    "protocolo" TEXT NOT NULL DEFAULT 'manual',
    "host" TEXT,
    "puerto" INTEGER,
    "unit_id" INTEGER,
    "timeout_ms" INTEGER,
    "intervalo_ms" INTEGER,
    "observaciones" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "fecha_alta" TEXT NOT NULL DEFAULT (datetime('now')),
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_vlm_equipos_tenant" ON "vlm_equipos" ("tenant_id");

-- --- vlm_estado ---;
CREATE TABLE IF NOT EXISTS "vlm_estado" (
    "id_equipo" INTEGER PRIMARY KEY,
    "conectado" INTEGER NOT NULL DEFAULT 0,
    "registros" TEXT,
    "bandejas" TEXT,
    "error" TEXT,
    "validacion_b1" TEXT,
    "validacion_b2" TEXT,
    "controlador" TEXT,
    "fecha_lectura" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_estado_tenant" ON "vlm_estado" ("tenant_id");

-- --- vlm_comandos ---;
CREATE TABLE IF NOT EXISTS "vlm_comandos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_equipo" INTEGER NOT NULL,
    "tipo" TEXT NOT NULL,
    "boca" INTEGER NOT NULL DEFAULT 1,
    "valor" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "error" TEXT,
    "usuario" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_envio" TEXT,
    "fecha_fin" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_comandos_equipo_estado" ON "vlm_comandos" ("id_equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_comandos_tenant" ON "vlm_comandos" ("tenant_id");

-- --- inventarios_cabecera ---;
CREATE TABLE IF NOT EXISTS "inventarios_cabecera" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "descripcion" TEXT,
    "estado" TEXT DEFAULT 'Abierto',
    "fecha_creacion" TEXT DEFAULT (datetime('now')),
    "usuario_creacion" TEXT,
    "fecha_cierre" TEXT,
    "usuario_cierre" TEXT,
    "fecha_anulacion" TEXT,
    "usuario_anulacion" TEXT,
    "fecha_ajuste" TEXT,
    "usuario_ajuste" TEXT,
    "origen" TEXT NOT NULL DEFAULT 'manual',
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_inventarios_cab_tenant" ON "inventarios_cabecera" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_inventarios_cab_fecha" ON "inventarios_cabecera" ("fecha_creacion");

-- --- inventarios_detalle ---;
CREATE TABLE IF NOT EXISTS "inventarios_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_inventario" INTEGER NOT NULL,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" TEXT DEFAULT '',
    "lote" TEXT DEFAULT 'UNICO',
    "tipo_stock" TEXT DEFAULT 'Libre Venta',
    "stock_sistema" REAL DEFAULT 0,
    "stock_contado" REAL,
    "fecha_conteo" TEXT,
    "usuario_conteo" TEXT,
    "ajuste" REAL,
    "resultado_ajuste" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_inventarios_det_tenant" ON "inventarios_detalle" ("tenant_id");

-- --- Datos iniciales ---;

INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Venta', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Reposicion', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Muestra', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Devolucion', 1);


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlite;

-- SQLite schema for taurus_intercambio;
PRAGMA foreign_keys = ON;

-- TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos);
-- Engine: sqlite;
-- Generado por modules/schema_generator.py;

-- SQLite: database is a file, drop by deleting the file: taurus_intercambio.db;


-- --- intercambio_materiales ---;
CREATE TABLE IF NOT EXISTS "intercambio_materiales" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "codigo" TEXT NOT NULL,
    "codigo_barras" TEXT,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "categoria_codigo" TEXT,
    "stock_minimo" REAL DEFAULT 0,
    "stock_maximo" REAL DEFAULT 0,
    "unidad_medida_codigo" TEXT,
    "trazabilidad" TEXT NOT NULL DEFAULT 'ninguna',
    "metodo_picking" TEXT NOT NULL DEFAULT 'libre',
    "peso_bruto" REAL,
    "peso_neto" REAL,
    "costo_promedio" REAL DEFAULT 0,
    "ultimo_costo" REAL DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_material_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_mat_tenant" ON "intercambio_materiales" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_mat_estado" ON "intercambio_materiales" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_mat_codigo" ON "intercambio_materiales" ("codigo");

-- --- intercambio_rutas ---;
CREATE TABLE IF NOT EXISTS "intercambio_rutas" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "nombre_ruta" TEXT NOT NULL,
    "descripcion" text,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_ruta_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_rut_tenant" ON "intercambio_rutas" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_rut_estado" ON "intercambio_rutas" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_rut_nombre" ON "intercambio_rutas" ("nombre_ruta");

-- --- intercambio_transportes ---;
CREATE TABLE IF NOT EXISTS "intercambio_transportes" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "codigo" TEXT NOT NULL,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "muelle_codigo" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_transporte_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_tra_tenant" ON "intercambio_transportes" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_tra_estado" ON "intercambio_transportes" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_tra_codigo" ON "intercambio_transportes" ("codigo");

-- --- intercambio_transporte_rutas ---;
CREATE TABLE IF NOT EXISTS "intercambio_transporte_rutas" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "transporte_codigo" TEXT NOT NULL,
    "ruta_nombre" TEXT NOT NULL,
    "observaciones" text,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_trr_tenant" ON "intercambio_transporte_rutas" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_trr_estado" ON "intercambio_transporte_rutas" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_trr_transporte" ON "intercambio_transporte_rutas" ("transporte_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_trr_ruta" ON "intercambio_transporte_rutas" ("ruta_nombre");

-- --- intercambio_clientes ---;
CREATE TABLE IF NOT EXISTS "intercambio_clientes" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "codigo" TEXT NOT NULL,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "direccion" TEXT,
    "localidad" TEXT,
    "provincia" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "contacto_nombre" TEXT,
    "ruta_nombre" TEXT,
    "transporte_codigo" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_cliente_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_cli_tenant" ON "intercambio_clientes" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_cli_estado" ON "intercambio_clientes" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_cli_codigo" ON "intercambio_clientes" ("codigo");

-- --- intercambio_pedidos ---;
CREATE TABLE IF NOT EXISTS "intercambio_pedidos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "nro_pedido" TEXT NOT NULL,
    "cliente_codigo" TEXT NOT NULL,
    "clase_nombre" TEXT,
    "fecha_pedido" TEXT NOT NULL,
    "ruta_nombre" TEXT,
    "transporte_codigo" TEXT,
    "direccion_entrega" TEXT,
    "observaciones" text,
    "estado_pedido" TEXT NOT NULL DEFAULT 'Pendiente',
    "items_json" text,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_pedido_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_ped_tenant" ON "intercambio_pedidos" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_ped_estado" ON "intercambio_pedidos" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_ped_nro" ON "intercambio_pedidos" ("nro_pedido");

-- --- intercambio_proveedores ---;
CREATE TABLE IF NOT EXISTS "intercambio_proveedores" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "codigo" TEXT NOT NULL,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "direccion" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_proveedor_wms" INTEGER,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_prov_tenant" ON "intercambio_proveedores" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_prov_estado" ON "intercambio_proveedores" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_prov_codigo" ON "intercambio_proveedores" ("codigo");

-- --- intercambio_material_proveedor ---;
CREATE TABLE IF NOT EXISTS "intercambio_material_proveedor" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "material_codigo" TEXT NOT NULL,
    "proveedor_codigo" TEXT NOT NULL,
    "codigo_referencia_prov" TEXT,
    "es_habitual" INTEGER NOT NULL DEFAULT 0,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_matprov_tenant" ON "intercambio_material_proveedor" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_matprov_estado" ON "intercambio_material_proveedor" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_matprov_ref" ON "intercambio_material_proveedor" ("material_codigo", "proveedor_codigo");

-- --- intercambio_recepciones ---;
CREATE TABLE IF NOT EXISTS "intercambio_recepciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "proveedor_codigo" TEXT NOT NULL,
    "referencia_externa" TEXT NOT NULL,
    "ubicacion_recep_codigo" TEXT,
    "ubicacion_destino_codigo" TEXT,
    "observaciones" text,
    "items_json" text,
    "accion" TEXT NOT NULL DEFAULT 'alta',
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_recepcion_wms" INTEGER,
    "numero_recepcion_wms" TEXT,
    "fecha_carga" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_procesado" TEXT,
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_rec_tenant" ON "intercambio_recepciones" ("tenant_codigo");
CREATE INDEX IF NOT EXISTS "idx_int_rec_estado" ON "intercambio_recepciones" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_rec_ref" ON "intercambio_recepciones" ("proveedor_codigo", "referencia_externa");

-- --- intercambio_salida_recepciones ---;
CREATE TABLE IF NOT EXISTS "intercambio_salida_recepciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "id_recepcion_wms" INTEGER NOT NULL,
    "numero_recepcion" TEXT NOT NULL,
    "proveedor_codigo" TEXT NOT NULL,
    "referencia_externa" TEXT,
    "fecha_cierre" TEXT,
    "usuario_cierre" TEXT,
    "items_json" text NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "fecha_generado" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_leido" TEXT,
    UNIQUE ("tenant_codigo", "id_recepcion_wms")
);
CREATE INDEX IF NOT EXISTS "idx_int_sal_rec_estado" ON "intercambio_salida_recepciones" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_sal_rec_ref" ON "intercambio_salida_recepciones" ("proveedor_codigo", "referencia_externa");

-- --- intercambio_salida_pedidos ---;
CREATE TABLE IF NOT EXISTS "intercambio_salida_pedidos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "id_pedido_wms" INTEGER NOT NULL,
    "nro_pedido" TEXT NOT NULL,
    "cliente_codigo" TEXT NOT NULL,
    "evento" TEXT NOT NULL,
    "fecha_evento" TEXT,
    "usuario" TEXT,
    "items_json" text NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "fecha_generado" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_leido" TEXT,
    UNIQUE ("tenant_codigo", "id_pedido_wms", "evento")
);
CREATE INDEX IF NOT EXISTS "idx_int_sal_ped_estado" ON "intercambio_salida_pedidos" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_sal_ped_nro" ON "intercambio_salida_pedidos" ("nro_pedido");

-- --- intercambio_salida_stock ---;
CREATE TABLE IF NOT EXISTS "intercambio_salida_stock" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_codigo" TEXT NOT NULL,
    "id_movimiento_wms" INTEGER NOT NULL,
    "tipo" TEXT NOT NULL,
    "fecha_movimiento" TEXT NOT NULL,
    "usuario" TEXT,
    "material_codigo" TEXT,
    "ubicacion_codigo" TEXT,
    "contenedor" TEXT,
    "lote" TEXT,
    "tipo_stock" TEXT,
    "cantidad" REAL NOT NULL,
    "detalle" TEXT,
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "fecha_generado" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_leido" TEXT,
    UNIQUE ("tenant_codigo", "id_movimiento_wms")
);
CREATE INDEX IF NOT EXISTS "idx_int_sal_stock_estado" ON "intercambio_salida_stock" ("estado");
CREATE INDEX IF NOT EXISTS "idx_int_sal_stock_material" ON "intercambio_salida_stock" ("material_codigo");

-- --- intercambio_log ---;
CREATE TABLE IF NOT EXISTS "intercambio_log" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "modulo" TEXT NOT NULL,
    "tenant_codigo" TEXT,
    "resultado" TEXT NOT NULL DEFAULT 'ok',
    "registros_procesados" INTEGER NOT NULL DEFAULT 0,
    "registros_error" INTEGER NOT NULL DEFAULT 0,
    "detalle" text,
    "usuario" TEXT,
    "fecha" TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS "idx_int_log_modulo" ON "intercambio_log" ("modulo");
CREATE INDEX IF NOT EXISTS "idx_int_log_fecha" ON "intercambio_log" ("fecha");
CREATE INDEX IF NOT EXISTS "idx_int_log_tenant" ON "intercambio_log" ("tenant_codigo");

-- --- Datos iniciales ---;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlite;
