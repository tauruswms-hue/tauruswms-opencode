-- PostgreSQL schema for taurus_admin;

-- TAURUS WMS - Schema para taurus_admin;
-- Engine: postgresql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_admin;
CREATE DATABASE taurus_admin;
\connect taurus_admin;


-- --- admin_usuarios ---;
CREATE TABLE "admin_usuarios" (
    "id" SERIAL,
    "username" VARCHAR(50) NOT NULL UNIQUE,
    "password_hash" VARCHAR(255) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "email" VARCHAR(100),
    "rol" VARCHAR(50) DEFAULT 'ADMIN' CHECK ("rol" IN ('SUPERADMIN','ADMIN')),
    "activo" BOOLEAN DEFAULT TRUE,
    "ultimo_acceso" datetime,
    "created_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_username" ON "admin_usuarios" ("username");
CREATE INDEX "idx_rol" ON "admin_usuarios" ("rol");

-- --- roles ---;
CREATE TABLE "roles" (
    "id" SERIAL,
    "nombre" VARCHAR(50) NOT NULL,
    "descripcion" VARCHAR(255),
    "activo" BOOLEAN DEFAULT TRUE,
    "created_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX "uk_rol_nombre" ON "roles" ("nombre");
CREATE INDEX "idx_roles_activo" ON "roles" ("activo");

-- --- tenants ---;
CREATE TABLE "tenants" (
    "id" SERIAL,
    "codigo" VARCHAR(20) NOT NULL UNIQUE,
    "nombre" VARCHAR(100) NOT NULL,
    "razon_social" VARCHAR(200),
    "cuit" VARCHAR(50),
    "direccion" VARCHAR(255),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "activo" BOOLEAN DEFAULT TRUE,
    "created_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "nombredelalmacen" VARCHAR(200),
    "metodosdepicking" text,
    "metodo_picking_default" VARCHAR(20) NOT NULL DEFAULT 'libre',
    "bajostock" decimal(12,3) DEFAULT 0,
    "dias_filtro_fechas" INTEGER DEFAULT 30,
    "contexto" text,
    "prompt" text,
    "proveedor_api_ia" text,
    "modelo_api_ia" text,
    "api_key" text,
    "api_token" VARCHAR(255),
    "sesion_version" INTEGER NOT NULL DEFAULT 0,
    "intercambio_frecuencia_min" INTEGER,
    "intercambio_ultima_corrida" datetime,
    "dias_aviso_vencimiento" INTEGER NOT NULL DEFAULT 30,
    "bloquear_vencidos" BOOLEAN NOT NULL DEFAULT TRUE,
    "conteo_ciclico_dias" INTEGER
);
CREATE INDEX "idx_codigo" ON "tenants" ("codigo");
CREATE INDEX "idx_activo" ON "tenants" ("activo");

-- --- usuarios ---;
CREATE TABLE "usuarios" (
    "id" SERIAL,
    "username" VARCHAR(50) NOT NULL UNIQUE,
    "password_hash" VARCHAR(255) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "email" VARCHAR(100),
    "rol" VARCHAR(50) DEFAULT 'OPERADOR',
    "tenant_id" INTEGER NOT NULL,
    "activo" BOOLEAN DEFAULT TRUE,
    "ultimo_acceso" datetime,
    "created_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP,
    "sidebar_preferences" text,
    "sesion_version" INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT "fk_usuarios_tenant_id" FOREIGN KEY ("tenant_id") REFERENCES "tenants" ("id") ON DELETE CASCADE
);
CREATE INDEX "idx_tenant" ON "usuarios" ("tenant_id");
CREATE INDEX "idx_rol" ON "usuarios" ("rol");

-- --- tenant_modulos ---;
CREATE TABLE "tenant_modulos" (
    "id" SERIAL,
    "tenant_id" INTEGER NOT NULL,
    "modulo" VARCHAR(30) NOT NULL,
    "habilitado" BOOLEAN NOT NULL DEFAULT TRUE,
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_tenant_modulos_tenant_id" FOREIGN KEY ("tenant_id") REFERENCES "tenants" ("id") ON DELETE CASCADE
);
CREATE UNIQUE INDEX "uk_tenant_modulo" ON "tenant_modulos" ("tenant_id", "modulo");

-- --- configuracion ---;
CREATE TABLE "configuracion" (
    "id" SERIAL,
    "clave" VARCHAR(100) NOT NULL UNIQUE,
    "valor" text,
    "descripcion" VARCHAR(255),
    "updated_at" datetime DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_clave" ON "configuracion" ("clave");

-- --- audit_logs ---;
CREATE TABLE "audit_logs" (
    "id" BIGSERIAL,
    "usuario_id" INTEGER,
    "usuario_nombre" VARCHAR(100),
    "accion" VARCHAR(50) NOT NULL,
    "modulo" VARCHAR(100) NOT NULL,
    "detalle" text,
    "ip_address" VARCHAR(45),
    "user_agent" VARCHAR(255),
    "created_at" datetime DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_usuario" ON "audit_logs" ("usuario_id");
CREATE INDEX "idx_accion" ON "audit_logs" ("accion");
CREATE INDEX "idx_modulo" ON "audit_logs" ("modulo");
CREATE INDEX "idx_fecha" ON "audit_logs" ("created_at");

-- --- roles_rutas ---;
CREATE TABLE "roles_rutas" (
    "rol" VARCHAR(50) NOT NULL,
    "ruta" VARCHAR(255) NOT NULL,
    PRIMARY KEY ("rol", "ruta")
);

-- --- Datos iniciales ---;

-- Roles por defecto del sistema;
INSERT INTO "roles" ("nombre", "descripcion", "activo") VALUES ('ADMIN', 'Acceso total a todas las rutas', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO "roles" ("nombre", "descripcion", "activo") VALUES ('OPERADOR', 'Rutas operativas del WMS', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO "roles" ("nombre", "descripcion", "activo") VALUES ('CONSULTA', 'Acceso de solo lectura', TRUE) ON CONFLICT DO NOTHING;

INSERT INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('app_version', '1.0.0', 'Version actual de la aplicacion') ON CONFLICT DO NOTHING;
INSERT INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('app_name', 'Taurus WMS', 'Nombre de la aplicacion') ON CONFLICT DO NOTHING;
INSERT INTO "configuracion" ("clave", "valor", "descripcion") VALUES ('mantenimiento', 'false', 'Modo mantenimiento (true/false)') ON CONFLICT DO NOTHING;

-- Permisos de rutas por rol;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('ADMIN', '*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/imagen/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/distribucion/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/materiales/fichas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/ubicaciones/generar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipoubicacion/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/zonas/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/sugeridos') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/tipos-almacenamiento/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/probar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/consola/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/comando/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/indicador/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/consultas/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/mover/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/crear') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/inventario/equipo/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/crear') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/tomar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/equipo/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/vlm/picking/anular/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clases-pedido/plantilla-datos/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/proveedores/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/clientes/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/categorias/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/unidades/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/transportes/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/rutas/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/nuevo') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/editar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/eliminar_masivo') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/picking_json') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/preparacion/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/preparar_masivo') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/resumen_preparar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/cambiar_ruta_transporte') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/filtros/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/pedidos/contenedor_stock') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/nueva') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/buscar_*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/guardar_item') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/eliminar_item/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/cerrar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/eliminar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/confirmar_stock/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/anular/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/recepciones/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/nueva') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/guardar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/confirmar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/modificar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/anular/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/buscar_*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/omc/tipos_ubicacion') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho/despachar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/despacho/despachar_masivo') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/editar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/importar') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/stockcontable/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario/crear') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/inventario/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/parametros') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/actualizar_parametros') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/movil') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/movil/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('OPERADOR', '/sidebar-preferences') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/imagen/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/distribucion/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/materiales/fichas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/ubicaciones') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/tipoubicacion') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/proveedores') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/clientes') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/categorias') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/unidades') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/transportes') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/rutas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/zonas') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/tipos-almacenamiento') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/consola/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/consultas/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/inventario') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/inventario/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/picking') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/vlm/picking/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/clases-pedido') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/filtros/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/buscar_contenedores') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/pedidos/contenedor_stock') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/recepciones/buscar_*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/omc/buscar_*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/despacho') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable/exportar/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/stockcontable/plantilla/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/inventario') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/inventario/ver/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/parametros') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/reportes') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/reportes/*') ON CONFLICT DO NOTHING;
INSERT INTO "roles_rutas" ("rol", "ruta") VALUES ('CONSULTA', '/sidebar-preferences') ON CONFLICT DO NOTHING;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: postgresql;

-- PostgreSQL schema for taurus_wms;

-- TAURUS WMS - Schema para taurus_wms (datos operativos);
-- Engine: postgresql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_wms;
CREATE DATABASE taurus_wms;
\connect taurus_wms;


-- --- zonas ---;
CREATE TABLE "zonas" (
    "id" SERIAL,
    "codigo" VARCHAR(20) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "descripcion" text,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX "uk_zonas_codigo_tenant" ON "zonas" ("codigo", "tenant_id");
CREATE INDEX "idx_zona_activo" ON "zonas" ("activo");
CREATE INDEX "idx_zonas_tenant" ON "zonas" ("tenant_id");

-- --- tipoubicacion ---;
CREATE TABLE "tipoubicacion" (
    "id" SERIAL,
    "descripcion" VARCHAR(100) NOT NULL,
    "operacion" char(1),
    "soporte_picking" BOOLEAN NOT NULL DEFAULT FALSE,
    "tenant_id" INTEGER
);
CREATE INDEX "idx_tipoubicacion_tenant" ON "tipoubicacion" ("tenant_id");

-- --- tipos_almacenamiento ---;
CREATE TABLE "tipos_almacenamiento" (
    "id" SERIAL,
    "codigo" VARCHAR(20) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "descripcion" VARCHAR(200),
    "automatizado" BOOLEAN NOT NULL DEFAULT FALSE,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER
);
CREATE INDEX "idx_tipos_almac_tenant" ON "tipos_almacenamiento" ("tenant_id");
CREATE UNIQUE INDEX "uk_tipos_almac_codigo_tenant" ON "tipos_almacenamiento" ("codigo", "tenant_id");

-- --- categorias ---;
CREATE TABLE "categorias" (
    "id_categoria" SERIAL,
    "codigo" VARCHAR(50),
    "nombre" VARCHAR(100) NOT NULL,
    "descripcion" text,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_categorias_tenant" ON "categorias" ("tenant_id");
CREATE UNIQUE INDEX "uk_categorias_codigo_tenant" ON "categorias" ("codigo", "tenant_id");

-- --- proveedores ---;
CREATE TABLE "proveedores" (
    "id" SERIAL,
    "codigo" VARCHAR(50),
    "razonsocial" VARCHAR(200) NOT NULL,
    "cuit" VARCHAR(50),
    "direccion" VARCHAR(500),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_proveedores_tenant" ON "proveedores" ("tenant_id");
CREATE UNIQUE INDEX "uk_proveedores_codigo_tenant" ON "proveedores" ("codigo", "tenant_id");

-- --- rutas ---;
CREATE TABLE "rutas" (
    "id_ruta" SERIAL,
    "nombre_ruta" VARCHAR(100) NOT NULL,
    "descripcion" text,
    "activo" BOOLEAN DEFAULT TRUE,
    "tenant_id" INTEGER
);
CREATE INDEX "idx_rutas_tenant" ON "rutas" ("tenant_id");
CREATE UNIQUE INDEX "uk_rutas_nombre_tenant" ON "rutas" ("nombre_ruta", "tenant_id");

-- --- unidades_medida ---;
CREATE TABLE "unidades_medida" (
    "id_unidad" SERIAL,
    "codigo" VARCHAR(50) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "simbolo" VARCHAR(20),
    "tipo_magnitud" VARCHAR(50) DEFAULT 'CANTIDAD',
    "conversion_a_base" decimal(12,4) DEFAULT 1.0,
    "unidad_base_referencia" VARCHAR(50),
    "decimales_permitidos" INTEGER DEFAULT 0,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER
);
CREATE INDEX "idx_unidades_tenant" ON "unidades_medida" ("tenant_id");
CREATE UNIQUE INDEX "uk_unidades_codigo_tenant" ON "unidades_medida" ("codigo", "tenant_id");

-- --- ubicaciones ---;
CREATE TABLE "ubicaciones" (
    "id" SERIAL,
    "codigo" VARCHAR(50) NOT NULL,
    "nombre" VARCHAR(100),
    "descipcion" VARCHAR(200),
    "tipoubicacion" INTEGER,
    "id_tipo_almacenamiento" INTEGER,
    "zona" VARCHAR(50),
    "id_zona" INTEGER,
    "pasillo" VARCHAR(20),
    "estante" VARCHAR(20),
    "nivel" VARCHAR(20),
    "posicion" VARCHAR(20),
    "coordenadaA" VARCHAR(20),
    "coordenadaB" VARCHAR(20),
    "coordenadaC" VARCHAR(20),
    "coordenadaD" VARCHAR(20),
    "capacidad_maxima" INTEGER NOT NULL DEFAULT 0,
    "peso_maximo" decimal(12,3) NOT NULL DEFAULT 0,
    "volumen_maximo" decimal(12,3) NOT NULL DEFAULT 0,
    "ocupado" INTEGER NOT NULL DEFAULT 0,
    "disponible_entrada" BOOLEAN NOT NULL DEFAULT TRUE,
    "disponible_salida" BOOLEAN NOT NULL DEFAULT TRUE,
    "orden_picking" INTEGER NOT NULL DEFAULT 0,
    "indicador" INTEGER,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_ubicaciones_id_zona" FOREIGN KEY ("id_zona") REFERENCES "zonas" ("id") ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT "fk_ubicaciones_id_tipo_almacenamiento" FOREIGN KEY ("id_tipo_almacenamiento") REFERENCES "tipos_almacenamiento" ("id") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX "idx_ubicaciones_tenant" ON "ubicaciones" ("tenant_id");
CREATE UNIQUE INDEX "uk_ubicaciones_codigo_tenant" ON "ubicaciones" ("codigo", "tenant_id");
CREATE INDEX "idx_ubi_zona" ON "ubicaciones" ("id_zona");
CREATE INDEX "idx_ubi_tipo" ON "ubicaciones" ("tipoubicacion");
CREATE INDEX "idx_ubi_tipo_almac" ON "ubicaciones" ("id_tipo_almacenamiento");

-- --- transportes ---;
CREATE TABLE "transportes" (
    "id_transporte" SERIAL,
    "codigo" VARCHAR(100),
    "razonsocial" VARCHAR(200) NOT NULL,
    "cuit" VARCHAR(50),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "id_muelle_salida" INTEGER,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_transportes_id_muelle_salida" FOREIGN KEY ("id_muelle_salida") REFERENCES "ubicaciones" ("id")
);
CREATE INDEX "idx_transportes_tenant" ON "transportes" ("tenant_id");
CREATE UNIQUE INDEX "uk_transportes_codigo_tenant" ON "transportes" ("codigo", "tenant_id");

-- --- transporte_rutas ---;
CREATE TABLE "transporte_rutas" (
    "id_transporte" INTEGER NOT NULL,
    "id_ruta" INTEGER NOT NULL,
    "observaciones" text,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_transporte", "id_ruta"),
    CONSTRAINT "fk_transporte_rutas_id_transporte" FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE CASCADE,
    CONSTRAINT "fk_transporte_rutas_id_ruta" FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE CASCADE
);
CREATE INDEX "idx_transporte_rutas_tenant" ON "transporte_rutas" ("tenant_id");

-- --- clientes ---;
CREATE TABLE "clientes" (
    "id_cliente" SERIAL,
    "codigo" VARCHAR(100),
    "razonsocial" VARCHAR(200) NOT NULL,
    "nombre_fantasia" VARCHAR(200),
    "cuit" VARCHAR(50),
    "direccion" VARCHAR(255),
    "localidad" VARCHAR(100),
    "provincia" VARCHAR(100),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "contacto_nombre" VARCHAR(100),
    "sitio_web" VARCHAR(255),
    "id_ruta" INTEGER,
    "id_transporte_predeterminado" INTEGER,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_clientes_id_ruta" FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT "fk_clientes_id_transporte_predeterminado" FOREIGN KEY ("id_transporte_predeterminado") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX "idx_clientes_tenant" ON "clientes" ("tenant_id");
CREATE UNIQUE INDEX "uk_clientes_codigo_tenant" ON "clientes" ("codigo", "tenant_id");

-- --- cliente_contactos ---;
CREATE TABLE "cliente_contactos" (
    "id" SERIAL,
    "id_cliente" INTEGER NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "apellido" VARCHAR(100),
    "departamento" VARCHAR(100),
    "rol" VARCHAR(100),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "tenant_id" INTEGER,
    CONSTRAINT "fk_cliente_contactos_id_cliente" FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE CASCADE
);
CREATE INDEX "idx_cliente_contactos_cliente" ON "cliente_contactos" ("id_cliente");
CREATE INDEX "idx_cliente_contactos_tenant" ON "cliente_contactos" ("tenant_id");

-- --- materiales ---;
CREATE TABLE "materiales" (
    "id" SERIAL,
    "codigo" VARCHAR(100) NOT NULL,
    "codigo_barras" VARCHAR(100),
    "codigo_alternativo" VARCHAR(100),
    "codigo_proveedor" VARCHAR(100),
    "nombre" VARCHAR(255) NOT NULL,
    "descripcion" text,
    "categoria_id" INTEGER,
    "stock_minimo" decimal(12,3) DEFAULT 0,
    "stock_maximo" decimal(12,3) DEFAULT 0,
    "stock_reposicion" decimal(12,3) DEFAULT 0,
    "unidad_medida_id" INTEGER,
    "trazabilidad" VARCHAR(50) NOT NULL DEFAULT 'ninguna' CHECK ("trazabilidad" IN ('ninguna','lote','serie')),
    "metodo_picking" VARCHAR(20) NOT NULL DEFAULT 'libre',
    "peso_bruto" decimal(10,3),
    "peso_neto" decimal(10,3),
    "volumen" decimal(12,4),
    "volumen_unidad_id" INTEGER,
    "imagen_ruta" VARCHAR(500),
    "costo_promedio" decimal(12,4) DEFAULT 0,
    "ultimo_costo" decimal(12,4) DEFAULT 0,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_materiales_categoria_id" FOREIGN KEY ("categoria_id") REFERENCES "categorias" ("id_categoria") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX "idx_materiales_tenant" ON "materiales" ("tenant_id");
CREATE INDEX "idx_mat_categoria" ON "materiales" ("categoria_id");
CREATE INDEX "idx_mat_codigo_barras" ON "materiales" ("codigo_barras");
CREATE UNIQUE INDEX "uk_materiales_codigo_tenant" ON "materiales" ("codigo", "tenant_id");

-- --- material_proveedor ---;
CREATE TABLE "material_proveedor" (
    "id_material" INTEGER NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "codigo_referencia_prov" VARCHAR(100),
    "es_habitual" BOOLEAN NOT NULL DEFAULT FALSE,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_material", "id_proveedor"),
    CONSTRAINT "fk_material_proveedor_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_material_proveedor_id_proveedor" FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX "idx_matprov_tenant" ON "material_proveedor" ("tenant_id");

-- --- material_presentaciones ---;
CREATE TABLE "material_presentaciones" (
    "id" SERIAL,
    "id_material" INTEGER NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "codigo_barras" VARCHAR(20),
    "cantidad_unidades" decimal(10,3) NOT NULL DEFAULT 1.0,
    "peso_bruto" decimal(10,3),
    "peso_neto" decimal(10,3),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_material_presentaciones_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE
);
CREATE UNIQUE INDEX "uk_pres_barcode_tenant" ON "material_presentaciones" ("codigo_barras", "tenant_id");
CREATE INDEX "idx_matpres_tenant" ON "material_presentaciones" ("tenant_id");

-- --- stockcontable ---;
CREATE TABLE "stockcontable" (
    "ID" SERIAL,
    "Ubicacion" INTEGER NOT NULL,
    "Material" INTEGER NOT NULL,
    "Lote" VARCHAR(100) NOT NULL DEFAULT 'UNICO',
    "TipoStock" VARCHAR(50) NOT NULL DEFAULT 'Libre Venta' CHECK ("TipoStock" IN ('Libre Venta','Calidad','Bloqueado','Mal Estado')),
    "UltimaEntrada" datetime,
    "UltimaSalida" datetime,
    "UltimoMovimiento" datetime,
    "UsuarioUltimoMov" VARCHAR(100),
    "FechaVencimiento" date,
    "StockTotal" decimal(15,4) NOT NULL DEFAULT 0,
    "StockDisponible" decimal(15,4) NOT NULL DEFAULT 0,
    "StockEntrando" decimal(15,4) NOT NULL DEFAULT 0,
    "StockSaliendo" decimal(15,4) NOT NULL DEFAULT 0,
    "IDContenedor" VARCHAR(10) NOT NULL,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_stockcontable_Ubicacion" FOREIGN KEY ("Ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_stockcontable_Material" FOREIGN KEY ("Material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uq_stock_pos" ON "stockcontable" ("Ubicacion", "Material", "IDContenedor");
CREATE INDEX "idx_material" ON "stockcontable" ("Material");
CREATE INDEX "idx_ubicacion" ON "stockcontable" ("Ubicacion");
CREATE INDEX "idx_lote" ON "stockcontable" ("Lote");
CREATE INDEX "idx_tipo_stock" ON "stockcontable" ("TipoStock");
CREATE INDEX "idx_contenedor" ON "stockcontable" ("IDContenedor");
CREATE INDEX "idx_stockcontable_tenant" ON "stockcontable" ("tenant_id");

-- --- stock_movimientos ---;
CREATE TABLE "stock_movimientos" (
    "id" BIGSERIAL,
    "tenant_id" INTEGER,
    "fecha" datetime NOT NULL,
    "usuario" VARCHAR(100),
    "accion" VARCHAR(60) NOT NULL,
    "modulo" VARCHAR(50),
    "id_ubicacion" INTEGER,
    "id_material" INTEGER,
    "id_contenedor" VARCHAR(10),
    "lote" VARCHAR(100),
    "tipo_stock" VARCHAR(50),
    "cantidad" decimal(15,4),
    "detalle" VARCHAR(500),
    "documento" VARCHAR(30),
    "salida_publicada" BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_stockmov_tenant" ON "stock_movimientos" ("tenant_id");
CREATE INDEX "idx_stockmov_salida" ON "stock_movimientos" ("accion", "salida_publicada");
CREATE INDEX "idx_stockmov_fecha" ON "stock_movimientos" ("fecha");
CREATE INDEX "idx_stockmov_material" ON "stock_movimientos" ("id_material");
CREATE INDEX "idx_stockmov_ubicacion" ON "stock_movimientos" ("id_ubicacion");
CREATE INDEX "idx_stockmov_contenedor" ON "stock_movimientos" ("id_contenedor");
CREATE INDEX "idx_stockmov_documento" ON "stock_movimientos" ("tenant_id", "documento");

-- --- clases_pedido ---;
CREATE TABLE "clases_pedido" (
    "id_clase" SERIAL,
    "nombre" VARCHAR(100) NOT NULL,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "tenant_id" INTEGER
);
CREATE INDEX "idx_clases_pedido_tenant" ON "clases_pedido" ("tenant_id");
CREATE UNIQUE INDEX "uk_clases_pedido_nombre_tenant" ON "clases_pedido" ("nombre", "tenant_id");

-- --- recepciones_cabecera ---;
CREATE TABLE "recepciones_cabecera" (
    "id_recepcion" SERIAL,
    "numero" VARCHAR(20) NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "referencia_externa" VARCHAR(50),
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Abierta' CHECK ("estado" IN ('Abierta','Cerrada','Confirmada','Anulada')),
    "id_contenedor" VARCHAR(10) NOT NULL,
    "id_ubicacion_recep" INTEGER NOT NULL,
    "id_ubicacion_destino" INTEGER,
    "observaciones" text,
    "fecha_recepcion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_cierre" datetime,
    "usuario_creacion" VARCHAR(100) NOT NULL,
    "usuario_cierre" VARCHAR(100),
    "tenant_id" INTEGER,
    "salida_publicada" BOOLEAN NOT NULL DEFAULT FALSE,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_recepciones_cabecera_id_proveedor" FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_recepciones_cabecera_id_ubicacion_recep" FOREIGN KEY ("id_ubicacion_recep") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_recepciones_cabecera_id_ubicacion_destino" FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_rec_salida" ON "recepciones_cabecera" ("estado", "salida_publicada");
CREATE UNIQUE INDEX "uk_recepciones_numero_tenant" ON "recepciones_cabecera" ("numero", "tenant_id");
CREATE INDEX "idx_rec_proveedor" ON "recepciones_cabecera" ("id_proveedor");
CREATE INDEX "idx_rec_referencia" ON "recepciones_cabecera" ("id_proveedor", "referencia_externa");
CREATE INDEX "idx_rec_estado" ON "recepciones_cabecera" ("estado");
CREATE INDEX "idx_rec_contenedor" ON "recepciones_cabecera" ("id_contenedor");
CREATE INDEX "idx_rec_ubicrec" ON "recepciones_cabecera" ("id_ubicacion_recep");
CREATE INDEX "idx_rec_ubicdest" ON "recepciones_cabecera" ("id_ubicacion_destino");
CREATE INDEX "idx_rec_fecha" ON "recepciones_cabecera" ("fecha_recepcion");
CREATE INDEX "idx_recepciones_cab_tenant" ON "recepciones_cabecera" ("tenant_id");

-- --- recepciones_detalle ---;
CREATE TABLE "recepciones_detalle" (
    "id_detalle" SERIAL,
    "id_recepcion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" VARCHAR(10) NOT NULL DEFAULT '',
    "lote" VARCHAR(100) NOT NULL DEFAULT 'UNICO',
    "fecha_vencimiento" date,
    "cantidad_esperada" decimal(15,4) NOT NULL DEFAULT 0,
    "cantidad_recibida" decimal(15,4) NOT NULL DEFAULT 0,
    "tipo_stock" VARCHAR(50) NOT NULL DEFAULT 'Libre Venta' CHECK ("tipo_stock" IN ('Libre Venta','Calidad','Bloqueado','Mal Estado')),
    "observaciones" text,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_recepciones_detalle_id_recepcion" FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_recepciones_detalle_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uq_det_recep_mat_lote" ON "recepciones_detalle" ("id_recepcion", "id_contenedor", "id_material", "lote", "tipo_stock");
CREATE INDEX "idx_det_recepcion" ON "recepciones_detalle" ("id_recepcion");
CREATE INDEX "idx_det_contenedor" ON "recepciones_detalle" ("id_contenedor");
CREATE INDEX "idx_det_material" ON "recepciones_detalle" ("id_material");
CREATE INDEX "idx_det_lote" ON "recepciones_detalle" ("lote");
CREATE INDEX "idx_recepciones_det_tenant" ON "recepciones_detalle" ("tenant_id");

-- --- pedidos_cabecera ---;
CREATE TABLE "pedidos_cabecera" (
    "id_pedido" SERIAL,
    "nro_pedido" VARCHAR(20) NOT NULL,
    "id_cliente" INTEGER NOT NULL,
    "id_clase" INTEGER,
    "fecha_pedido" date NOT NULL,
    "id_ruta" INTEGER,
    "id_transporte" INTEGER,
    "direccion_entrega" VARCHAR(255),
    "observaciones" text,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    "fecha_despacho" datetime,
    "usuario_despacho" VARCHAR(100),
    "tenant_id" INTEGER,
    "salida_estado" VARCHAR(20),
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_pedidos_cabecera_id_cliente" FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_pedidos_cabecera_id_clase" FOREIGN KEY ("id_clase") REFERENCES "clases_pedido" ("id_clase") ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT "fk_pedidos_cabecera_id_ruta" FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT "fk_pedidos_cabecera_id_transporte" FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uk_pedidos_nro_tenant" ON "pedidos_cabecera" ("nro_pedido", "tenant_id");
CREATE INDEX "idx_pedido_cliente" ON "pedidos_cabecera" ("id_cliente");
CREATE INDEX "idx_pedido_estado" ON "pedidos_cabecera" ("estado");
CREATE INDEX "idx_pedido_fecha" ON "pedidos_cabecera" ("fecha_pedido");
CREATE INDEX "idx_pedidos_cab_tenant" ON "pedidos_cabecera" ("tenant_id");

-- --- pedidos_detalle ---;
CREATE TABLE "pedidos_detalle" (
    "id_detalle" SERIAL,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "cantidad" decimal(15,4) NOT NULL DEFAULT 0,
    "Cantidad_preparada" decimal(10,2) NOT NULL DEFAULT 0,
    "tipo_stock" VARCHAR(20) NOT NULL DEFAULT 'Libre Venta',
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_pedidos_detalle_id_pedido" FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_pedidos_detalle_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_pd_pedido" ON "pedidos_detalle" ("id_pedido");
CREATE INDEX "idx_pd_material" ON "pedidos_detalle" ("id_material");
CREATE INDEX "idx_pedidos_det_tenant" ON "pedidos_detalle" ("tenant_id");

-- --- pedidos_picking ---;
CREATE TABLE "pedidos_picking" (
    "id" SERIAL,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" VARCHAR(100),
    "tipo_stock" VARCHAR(20) NOT NULL DEFAULT 'Libre Venta',
    "cantidad" decimal(15,4) NOT NULL DEFAULT 0,
    "id_ubicacion_origen" INTEGER NOT NULL,
    "contenedor_origen" VARCHAR(10) NOT NULL,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "contenedor_destino" VARCHAR(10) NOT NULL,
    "usuario" VARCHAR(100),
    "fecha" datetime NOT NULL,
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_pedidos_picking_id_pedido" FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_pedidos_picking_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_ppk_pedido" ON "pedidos_picking" ("id_pedido");
CREATE INDEX "idx_ppk_contenedor" ON "pedidos_picking" ("contenedor_destino");
CREATE INDEX "idx_ppk_tenant" ON "pedidos_picking" ("tenant_id");

-- --- omc ---;
CREATE TABLE "omc" (
    "id_omc" SERIAL,
    "numero" VARCHAR(20) NOT NULL,
    "id_contenedor" VARCHAR(20),
    "id_contenedor_destino" VARCHAR(20),
    "id_ubicacion_origen" INTEGER,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "id_recepcion" INTEGER,
    "id_pedido" INTEGER,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Confirmada','Anulada')),
    "observaciones" text,
    "fecha_creacion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_confirmacion" datetime,
    "fecha_anulacion" datetime,
    "usuario_creacion" VARCHAR(100) NOT NULL,
    "usuario_confirmacion" VARCHAR(100),
    "usuario_anulacion" VARCHAR(100),
    "tenant_id" INTEGER,
    "created_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "fk_omc_id_ubicacion_origen" FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_omc_id_ubicacion_destino" FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_omc_id_recepcion" FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT "fk_omc_id_pedido" FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uk_omc_numero_tenant" ON "omc" ("numero", "tenant_id");
CREATE INDEX "idx_omc_contenedor" ON "omc" ("id_contenedor");
CREATE INDEX "idx_omc_origen" ON "omc" ("id_ubicacion_origen");
CREATE INDEX "idx_omc_destino" ON "omc" ("id_ubicacion_destino");
CREATE INDEX "idx_omc_estado" ON "omc" ("estado");
CREATE INDEX "idx_omc_recepcion" ON "omc" ("id_recepcion");
CREATE INDEX "idx_omc_pedido" ON "omc" ("id_pedido");
CREATE INDEX "idx_omc_tenant" ON "omc" ("tenant_id");
CREATE INDEX "idx_omc_fecha" ON "omc" ("fecha_creacion");

-- --- omc_contenedores ---;
CREATE TABLE "omc_contenedores" (
    "id" SERIAL,
    "id_omc" INTEGER NOT NULL,
    "id_contenedor" VARCHAR(20) NOT NULL,
    "id_contenedor_destino" VARCHAR(20),
    "id_ubicacion_origen" INTEGER NOT NULL,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_omc_contenedores_id_omc" FOREIGN KEY ("id_omc") REFERENCES "omc" ("id_omc") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_omc_contenedores_id_ubicacion_origen" FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_omc_cont_tenant" ON "omc_contenedores" ("tenant_id");

-- --- vlm_guardados ---;
CREATE TABLE "vlm_guardados" (
    "id_guardado" SERIAL,
    "numero" VARCHAR(20) NOT NULL,
    "equipo" VARCHAR(20) NOT NULL,
    "id_recepcion" INTEGER,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Confirmado')),
    "usuario_creacion" VARCHAR(100),
    "fecha_creacion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "usuario_confirmacion" VARCHAR(100),
    "fecha_confirmacion" datetime,
    "boca" INTEGER,
    "modo_validar" VARCHAR(10),
    "usuario_plc" VARCHAR(100),
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" VARCHAR(500),
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_guardados_id_recepcion" FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uk_vlm_guardados_numero_tenant" ON "vlm_guardados" ("numero", "tenant_id");
CREATE INDEX "idx_vlm_guardados_recepcion" ON "vlm_guardados" ("id_recepcion");
CREATE INDEX "idx_vlm_guardados_tenant" ON "vlm_guardados" ("tenant_id");

-- --- vlm_guardados_detalle ---;
CREATE TABLE "vlm_guardados_detalle" (
    "id" SERIAL,
    "id_guardado" INTEGER NOT NULL,
    "bandeja" VARCHAR(20),
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" VARCHAR(100) NOT NULL,
    "tipo_stock" VARCHAR(20) NOT NULL,
    "fecha_vencimiento" date,
    "cantidad" decimal(15,4) NOT NULL,
    "id_contenedor_origen" VARCHAR(10) NOT NULL,
    "id_contenedor_destino" VARCHAR(10),
    "modo" VARCHAR(10),
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Guardado')),
    "usuario_guardado" VARCHAR(100),
    "fecha_guardado" datetime,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_guardados_detalle_id_guardado" FOREIGN KEY ("id_guardado") REFERENCES "vlm_guardados" ("id_guardado") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_guardados_detalle_id_ubicacion" FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_guardados_detalle_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_vlm_det_guardado" ON "vlm_guardados_detalle" ("id_guardado");
CREATE INDEX "idx_vlm_det_tenant" ON "vlm_guardados_detalle" ("tenant_id");

-- --- vlm_pickings ---;
CREATE TABLE "vlm_pickings" (
    "id_picking" SERIAL,
    "numero" VARCHAR(20) NOT NULL,
    "equipo" VARCHAR(20) NOT NULL,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Terminado','Anulado')),
    "usuario_creacion" VARCHAR(100),
    "fecha_creacion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "usuario_fin" VARCHAR(100),
    "fecha_fin" datetime,
    "boca" INTEGER,
    "usuario_plc" VARCHAR(100),
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" VARCHAR(500),
    "tenant_id" INTEGER
);
CREATE UNIQUE INDEX "uk_vlm_pickings_numero_tenant" ON "vlm_pickings" ("numero", "tenant_id");
CREATE INDEX "idx_vlm_pickings_equipo_estado" ON "vlm_pickings" ("equipo", "estado");
CREATE INDEX "idx_vlm_pickings_tenant" ON "vlm_pickings" ("tenant_id");

-- --- vlm_pickings_pedidos ---;
CREATE TABLE "vlm_pickings_pedidos" (
    "id" SERIAL,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "contenedor" VARCHAR(10) NOT NULL,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_pickings_pedidos_id_picking" FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_pickings_pedidos_id_pedido" FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uk_vlm_pkp_cajon" ON "vlm_pickings_pedidos" ("id_picking", "cajon");
CREATE UNIQUE INDEX "uk_vlm_pkp_pedido" ON "vlm_pickings_pedidos" ("id_picking", "id_pedido");
CREATE INDEX "idx_vlm_pkp_pedido" ON "vlm_pickings_pedidos" ("id_pedido");

-- --- vlm_pickings_detalle ---;
CREATE TABLE "vlm_pickings_detalle" (
    "id" SERIAL,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "id_detalle_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "bandeja" VARCHAR(20),
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" VARCHAR(100) NOT NULL,
    "tipo_stock" VARCHAR(20) NOT NULL,
    "id_contenedor" VARCHAR(10) NOT NULL,
    "contenedor_destino" VARCHAR(10) NOT NULL,
    "cantidad" decimal(15,4) NOT NULL,
    "cantidad_tomada" decimal(15,4),
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Tomado','Anulado')),
    "usuario" VARCHAR(100),
    "fecha" datetime,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_pickings_detalle_id_picking" FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_pickings_detalle_id_pedido" FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_pickings_detalle_id_ubicacion" FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT "fk_vlm_pickings_detalle_id_material" FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX "idx_vlm_pkd_picking" ON "vlm_pickings_detalle" ("id_picking");
CREATE INDEX "idx_vlm_pkd_pedido" ON "vlm_pickings_detalle" ("id_pedido");
CREATE INDEX "idx_vlm_pkd_tenant" ON "vlm_pickings_detalle" ("tenant_id");

-- --- vlm_equipos ---;
CREATE TABLE "vlm_equipos" (
    "id" SERIAL,
    "codigo" VARCHAR(12) NOT NULL,
    "nombre" VARCHAR(100) NOT NULL,
    "tipo" VARCHAR(20) NOT NULL DEFAULT 'VLM',
    "marca" VARCHAR(60),
    "modelo" VARCHAR(60),
    "bocas" INTEGER NOT NULL DEFAULT 1,
    "estaciones_boca1" VARCHAR(7),
    "estaciones_boca2" VARCHAR(7),
    "indicador" VARCHAR(10) NOT NULL DEFAULT 'led',
    "indicador_max" INTEGER NOT NULL DEFAULT 32,
    "protocolo" VARCHAR(20) NOT NULL DEFAULT 'manual',
    "host" VARCHAR(100),
    "puerto" INTEGER,
    "unit_id" INTEGER,
    "timeout_ms" INTEGER,
    "intervalo_ms" INTEGER,
    "observaciones" VARCHAR(500),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "fecha_alta" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "tenant_id" INTEGER
);
CREATE UNIQUE INDEX "uk_vlm_equipos_codigo_tenant" ON "vlm_equipos" ("codigo", "tenant_id");
CREATE INDEX "idx_vlm_equipos_tenant" ON "vlm_equipos" ("tenant_id");

-- --- vlm_estado ---;
CREATE TABLE "vlm_estado" (
    "id_equipo" INTEGER PRIMARY KEY,
    "conectado" BOOLEAN NOT NULL DEFAULT FALSE,
    "registros" VARCHAR(255),
    "bandejas" VARCHAR(255),
    "error" VARCHAR(500),
    "validacion_b1" datetime,
    "validacion_b2" datetime,
    "controlador" VARCHAR(100),
    "fecha_lectura" datetime,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_estado_id_equipo" FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX "idx_vlm_estado_tenant" ON "vlm_estado" ("tenant_id");

-- --- vlm_comandos ---;
CREATE TABLE "vlm_comandos" (
    "id" SERIAL,
    "id_equipo" INTEGER NOT NULL,
    "tipo" VARCHAR(20) NOT NULL,
    "boca" INTEGER NOT NULL DEFAULT 1,
    "valor" INTEGER,
    "estado" VARCHAR(12) NOT NULL DEFAULT 'pendiente',
    "error" VARCHAR(500),
    "usuario" VARCHAR(100),
    "fecha_creacion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_envio" datetime,
    "fecha_fin" datetime,
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_comandos_id_equipo" FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX "idx_vlm_comandos_equipo_estado" ON "vlm_comandos" ("id_equipo", "estado");
CREATE INDEX "idx_vlm_comandos_tenant" ON "vlm_comandos" ("tenant_id");

-- --- inventarios_cabecera ---;
CREATE TABLE "inventarios_cabecera" (
    "id" SERIAL,
    "numero" VARCHAR(20) NOT NULL,
    "descripcion" VARCHAR(200),
    "estado" VARCHAR(50) DEFAULT 'Abierto' CHECK ("estado" IN ('Abierto','Cerrado','Ajustado','Anulado')),
    "fecha_creacion" datetime DEFAULT CURRENT_TIMESTAMP,
    "usuario_creacion" VARCHAR(100),
    "fecha_cierre" datetime,
    "usuario_cierre" VARCHAR(100),
    "fecha_anulacion" datetime,
    "usuario_anulacion" VARCHAR(100),
    "fecha_ajuste" datetime,
    "usuario_ajuste" VARCHAR(100),
    "origen" VARCHAR(20) NOT NULL DEFAULT 'manual',
    "tenant_id" INTEGER
);
CREATE INDEX "idx_inventarios_cab_tenant" ON "inventarios_cabecera" ("tenant_id");
CREATE INDEX "idx_inventarios_cab_fecha" ON "inventarios_cabecera" ("fecha_creacion");
CREATE UNIQUE INDEX "uk_inventarios_numero_tenant" ON "inventarios_cabecera" ("numero", "tenant_id");

-- --- inventarios_detalle ---;
CREATE TABLE "inventarios_detalle" (
    "id" SERIAL,
    "id_inventario" INTEGER NOT NULL,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" VARCHAR(20) DEFAULT '',
    "lote" VARCHAR(100) DEFAULT 'UNICO',
    "tipo_stock" VARCHAR(50) DEFAULT 'Libre Venta',
    "stock_sistema" decimal(15,3) DEFAULT 0,
    "stock_contado" decimal(15,3),
    "fecha_conteo" datetime,
    "usuario_conteo" VARCHAR(100),
    "ajuste" decimal(15,3),
    "resultado_ajuste" VARCHAR(200),
    "tenant_id" INTEGER,
    CONSTRAINT "fk_inventarios_detalle_id_inventario" FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE
);
CREATE INDEX "idx_inventarios_det_tenant" ON "inventarios_detalle" ("tenant_id");

-- --- vlm_inventarios ---;
CREATE TABLE "vlm_inventarios" (
    "id_vlm_inventario" SERIAL,
    "id_inventario" INTEGER NOT NULL,
    "numero" VARCHAR(20) NOT NULL,
    "equipo" VARCHAR(20) NOT NULL,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'Pendiente' CHECK ("estado" IN ('Pendiente','Terminado')),
    "usuario_creacion" VARCHAR(100),
    "fecha_creacion" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "boca" INTEGER,
    "usuario_plc" VARCHAR(100),
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" VARCHAR(500),
    "tenant_id" INTEGER,
    CONSTRAINT "fk_vlm_inventarios_id_inventario" FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "uk_vlm_inventarios_inventario" ON "vlm_inventarios" ("id_inventario");
CREATE INDEX "idx_vlm_inventarios_equipo_estado" ON "vlm_inventarios" ("equipo", "estado");
CREATE INDEX "idx_vlm_inventarios_tenant" ON "vlm_inventarios" ("tenant_id");

-- --- Datos iniciales ---;

INSERT INTO "clases_pedido" ("nombre", "activo") VALUES ('Venta', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO "clases_pedido" ("nombre", "activo") VALUES ('Reposicion', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO "clases_pedido" ("nombre", "activo") VALUES ('Muestra', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO "clases_pedido" ("nombre", "activo") VALUES ('Devolucion', TRUE) ON CONFLICT DO NOTHING;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: postgresql;

-- PostgreSQL schema for taurus_intercambio;

-- TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos);
-- Engine: postgresql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_intercambio;
CREATE DATABASE taurus_intercambio;
\connect taurus_intercambio;


-- --- intercambio_materiales ---;
CREATE TABLE "intercambio_materiales" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "codigo" VARCHAR(100) NOT NULL,
    "codigo_barras" VARCHAR(100),
    "nombre" VARCHAR(255) NOT NULL,
    "descripcion" text,
    "categoria_codigo" VARCHAR(50),
    "stock_minimo" decimal(12,3) DEFAULT 0,
    "stock_maximo" decimal(12,3) DEFAULT 0,
    "unidad_medida_codigo" VARCHAR(50),
    "trazabilidad" VARCHAR(50) NOT NULL DEFAULT 'ninguna' CHECK ("trazabilidad" IN ('ninguna','lote','serie')),
    "metodo_picking" VARCHAR(20) NOT NULL DEFAULT 'libre',
    "peso_bruto" decimal(10,3),
    "peso_neto" decimal(10,3),
    "costo_promedio" decimal(12,4) DEFAULT 0,
    "ultimo_costo" decimal(12,4) DEFAULT 0,
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_material_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_mat_tenant" ON "intercambio_materiales" ("tenant_codigo");
CREATE INDEX "idx_int_mat_estado" ON "intercambio_materiales" ("estado");
CREATE INDEX "idx_int_mat_codigo" ON "intercambio_materiales" ("codigo");

-- --- intercambio_rutas ---;
CREATE TABLE "intercambio_rutas" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "nombre_ruta" VARCHAR(100) NOT NULL,
    "descripcion" text,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_ruta_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_rut_tenant" ON "intercambio_rutas" ("tenant_codigo");
CREATE INDEX "idx_int_rut_estado" ON "intercambio_rutas" ("estado");
CREATE INDEX "idx_int_rut_nombre" ON "intercambio_rutas" ("nombre_ruta");

-- --- intercambio_transportes ---;
CREATE TABLE "intercambio_transportes" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "codigo" VARCHAR(100) NOT NULL,
    "razonsocial" VARCHAR(200) NOT NULL,
    "cuit" VARCHAR(50),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "muelle_codigo" VARCHAR(50),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_transporte_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_tra_tenant" ON "intercambio_transportes" ("tenant_codigo");
CREATE INDEX "idx_int_tra_estado" ON "intercambio_transportes" ("estado");
CREATE INDEX "idx_int_tra_codigo" ON "intercambio_transportes" ("codigo");

-- --- intercambio_transporte_rutas ---;
CREATE TABLE "intercambio_transporte_rutas" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "transporte_codigo" VARCHAR(100) NOT NULL,
    "ruta_nombre" VARCHAR(100) NOT NULL,
    "observaciones" text,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_trr_tenant" ON "intercambio_transporte_rutas" ("tenant_codigo");
CREATE INDEX "idx_int_trr_estado" ON "intercambio_transporte_rutas" ("estado");
CREATE INDEX "idx_int_trr_transporte" ON "intercambio_transporte_rutas" ("transporte_codigo");
CREATE INDEX "idx_int_trr_ruta" ON "intercambio_transporte_rutas" ("ruta_nombre");

-- --- intercambio_clientes ---;
CREATE TABLE "intercambio_clientes" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "codigo" VARCHAR(100) NOT NULL,
    "razonsocial" VARCHAR(200) NOT NULL,
    "cuit" VARCHAR(50),
    "direccion" VARCHAR(255),
    "localidad" VARCHAR(100),
    "provincia" VARCHAR(100),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "contacto_nombre" VARCHAR(100),
    "ruta_nombre" VARCHAR(100),
    "transporte_codigo" VARCHAR(100),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_cliente_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_cli_tenant" ON "intercambio_clientes" ("tenant_codigo");
CREATE INDEX "idx_int_cli_estado" ON "intercambio_clientes" ("estado");
CREATE INDEX "idx_int_cli_codigo" ON "intercambio_clientes" ("codigo");

-- --- intercambio_pedidos ---;
CREATE TABLE "intercambio_pedidos" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "nro_pedido" VARCHAR(20) NOT NULL,
    "cliente_codigo" VARCHAR(100) NOT NULL,
    "clase_nombre" VARCHAR(100),
    "fecha_pedido" date NOT NULL,
    "ruta_nombre" VARCHAR(100),
    "transporte_codigo" VARCHAR(100),
    "direccion_entrega" VARCHAR(255),
    "observaciones" text,
    "estado_pedido" VARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    "items_json" text,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_pedido_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_ped_tenant" ON "intercambio_pedidos" ("tenant_codigo");
CREATE INDEX "idx_int_ped_estado" ON "intercambio_pedidos" ("estado");
CREATE INDEX "idx_int_ped_nro" ON "intercambio_pedidos" ("nro_pedido");

-- --- intercambio_proveedores ---;
CREATE TABLE "intercambio_proveedores" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "codigo" VARCHAR(50) NOT NULL,
    "razonsocial" VARCHAR(200) NOT NULL,
    "cuit" VARCHAR(50),
    "direccion" VARCHAR(500),
    "telefono" VARCHAR(50),
    "email" VARCHAR(100),
    "activo" BOOLEAN NOT NULL DEFAULT TRUE,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_proveedor_wms" INTEGER,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_prov_tenant" ON "intercambio_proveedores" ("tenant_codigo");
CREATE INDEX "idx_int_prov_estado" ON "intercambio_proveedores" ("estado");
CREATE INDEX "idx_int_prov_codigo" ON "intercambio_proveedores" ("codigo");

-- --- intercambio_material_proveedor ---;
CREATE TABLE "intercambio_material_proveedor" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "material_codigo" VARCHAR(100) NOT NULL,
    "proveedor_codigo" VARCHAR(50) NOT NULL,
    "codigo_referencia_prov" VARCHAR(100),
    "es_habitual" BOOLEAN NOT NULL DEFAULT FALSE,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_matprov_tenant" ON "intercambio_material_proveedor" ("tenant_codigo");
CREATE INDEX "idx_int_matprov_estado" ON "intercambio_material_proveedor" ("estado");
CREATE INDEX "idx_int_matprov_ref" ON "intercambio_material_proveedor" ("material_codigo", "proveedor_codigo");

-- --- intercambio_recepciones ---;
CREATE TABLE "intercambio_recepciones" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "proveedor_codigo" VARCHAR(50) NOT NULL,
    "referencia_externa" VARCHAR(50) NOT NULL,
    "ubicacion_recep_codigo" VARCHAR(100),
    "ubicacion_destino_codigo" VARCHAR(100),
    "observaciones" text,
    "items_json" text,
    "accion" VARCHAR(20) NOT NULL DEFAULT 'alta',
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','procesado','error')),
    "intentos" INTEGER NOT NULL DEFAULT 0,
    "error_mensaje" text,
    "id_recepcion_wms" INTEGER,
    "numero_recepcion_wms" VARCHAR(30),
    "fecha_carga" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_procesado" datetime,
    "updated_at" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_rec_tenant" ON "intercambio_recepciones" ("tenant_codigo");
CREATE INDEX "idx_int_rec_estado" ON "intercambio_recepciones" ("estado");
CREATE INDEX "idx_int_rec_ref" ON "intercambio_recepciones" ("proveedor_codigo", "referencia_externa");

-- --- intercambio_salida_recepciones ---;
CREATE TABLE "intercambio_salida_recepciones" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "id_recepcion_wms" INTEGER NOT NULL,
    "numero_recepcion" VARCHAR(30) NOT NULL,
    "proveedor_codigo" VARCHAR(50) NOT NULL,
    "referencia_externa" VARCHAR(50),
    "fecha_cierre" datetime,
    "usuario_cierre" VARCHAR(100),
    "items_json" text NOT NULL,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','leido')),
    "fecha_generado" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_leido" datetime
);
CREATE UNIQUE INDEX "uk_int_sal_rec" ON "intercambio_salida_recepciones" ("tenant_codigo", "id_recepcion_wms");
CREATE INDEX "idx_int_sal_rec_estado" ON "intercambio_salida_recepciones" ("estado");
CREATE INDEX "idx_int_sal_rec_ref" ON "intercambio_salida_recepciones" ("proveedor_codigo", "referencia_externa");

-- --- intercambio_salida_pedidos ---;
CREATE TABLE "intercambio_salida_pedidos" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "id_pedido_wms" INTEGER NOT NULL,
    "nro_pedido" VARCHAR(20) NOT NULL,
    "cliente_codigo" VARCHAR(100) NOT NULL,
    "evento" VARCHAR(50) NOT NULL CHECK ("evento" IN ('preparado','despachado','anulado')),
    "fecha_evento" datetime,
    "usuario" VARCHAR(100),
    "items_json" text NOT NULL,
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','leido')),
    "fecha_generado" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_leido" datetime
);
CREATE UNIQUE INDEX "uk_int_sal_ped" ON "intercambio_salida_pedidos" ("tenant_codigo", "id_pedido_wms", "evento");
CREATE INDEX "idx_int_sal_ped_estado" ON "intercambio_salida_pedidos" ("estado");
CREATE INDEX "idx_int_sal_ped_nro" ON "intercambio_salida_pedidos" ("nro_pedido");

-- --- intercambio_salida_stock ---;
CREATE TABLE "intercambio_salida_stock" (
    "id" SERIAL,
    "tenant_codigo" VARCHAR(20) NOT NULL,
    "id_movimiento_wms" BIGSERIAL NOT NULL,
    "tipo" VARCHAR(30) NOT NULL,
    "fecha_movimiento" datetime NOT NULL,
    "usuario" VARCHAR(100),
    "material_codigo" VARCHAR(100),
    "ubicacion_codigo" VARCHAR(100),
    "contenedor" VARCHAR(10),
    "lote" VARCHAR(100),
    "tipo_stock" VARCHAR(50),
    "cantidad" decimal(15,4) NOT NULL,
    "detalle" VARCHAR(500),
    "estado" VARCHAR(50) NOT NULL DEFAULT 'pendiente' CHECK ("estado" IN ('pendiente','leido')),
    "fecha_generado" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "fecha_leido" datetime
);
CREATE UNIQUE INDEX "uk_int_sal_stock" ON "intercambio_salida_stock" ("tenant_codigo", "id_movimiento_wms");
CREATE INDEX "idx_int_sal_stock_estado" ON "intercambio_salida_stock" ("estado");
CREATE INDEX "idx_int_sal_stock_material" ON "intercambio_salida_stock" ("material_codigo");

-- --- intercambio_log ---;
CREATE TABLE "intercambio_log" (
    "id" SERIAL,
    "modulo" VARCHAR(50) NOT NULL,
    "tenant_codigo" VARCHAR(20),
    "resultado" VARCHAR(20) NOT NULL DEFAULT 'ok',
    "registros_procesados" INTEGER NOT NULL DEFAULT 0,
    "registros_error" INTEGER NOT NULL DEFAULT 0,
    "detalle" text,
    "usuario" VARCHAR(100),
    "fecha" datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "idx_int_log_modulo" ON "intercambio_log" ("modulo");
CREATE INDEX "idx_int_log_fecha" ON "intercambio_log" ("fecha");
CREATE INDEX "idx_int_log_tenant" ON "intercambio_log" ("tenant_codigo");

-- --- Datos iniciales ---;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: postgresql;
