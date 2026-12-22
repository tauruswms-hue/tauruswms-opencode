SET NAMES utf8mb4;

-- TAURUS WMS - Schema para taurus_admin;
-- Engine: mysql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_admin;
CREATE DATABASE IF NOT EXISTS taurus_admin CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE taurus_admin;


-- --- admin_usuarios ---;
CREATE TABLE `admin_usuarios` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `username` varchar(50) NOT NULL UNIQUE,
    `password_hash` varchar(255) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `email` varchar(100),
    `rol` ENUM('SUPERADMIN','ADMIN') DEFAULT 'ADMIN',
    `activo` TINYINT(1) DEFAULT TRUE,
    `ultimo_acceso` datetime,
    `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_username` ON `admin_usuarios` (`username`);
CREATE INDEX `idx_rol` ON `admin_usuarios` (`rol`);

-- --- roles ---;
CREATE TABLE `roles` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `nombre` varchar(50) NOT NULL,
    `descripcion` varchar(255),
    `activo` TINYINT(1) DEFAULT TRUE,
    `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_rol_nombre` (`nombre`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_roles_activo` ON `roles` (`activo`);

-- --- tenants ---;
CREATE TABLE `tenants` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(20) NOT NULL UNIQUE,
    `nombre` varchar(100) NOT NULL,
    `razon_social` varchar(200),
    `cuit` varchar(50),
    `direccion` varchar(255),
    `telefono` varchar(50),
    `email` varchar(100),
    `activo` TINYINT(1) DEFAULT TRUE,
    `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `nombredelalmacen` varchar(200),
    `metodosdepicking` text,
    `metodo_picking_default` varchar(20) NOT NULL DEFAULT 'libre',
    `bajostock` decimal(12,3) DEFAULT 0,
    `dias_filtro_fechas` int DEFAULT 30,
    `contexto` text,
    `prompt` text,
    `proveedor_api_ia` text,
    `modelo_api_ia` text,
    `api_key` text,
    `api_token` varchar(255),
    `sesion_version` int NOT NULL DEFAULT 0,
    `intercambio_frecuencia_min` int,
    `intercambio_ultima_corrida` datetime,
    `dias_aviso_vencimiento` int NOT NULL DEFAULT 30,
    `bloquear_vencidos` TINYINT(1) NOT NULL DEFAULT TRUE,
    `conteo_ciclico_dias` int
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_codigo` ON `tenants` (`codigo`);
CREATE INDEX `idx_activo` ON `tenants` (`activo`);

-- --- usuarios ---;
CREATE TABLE `usuarios` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `username` varchar(50) NOT NULL UNIQUE,
    `password_hash` varchar(255) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `email` varchar(100),
    `rol` varchar(50) DEFAULT 'OPERADOR',
    `tenant_id` int NOT NULL,
    `activo` TINYINT(1) DEFAULT TRUE,
    `ultimo_acceso` datetime,
    `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `sidebar_preferences` text,
    `sesion_version` int NOT NULL DEFAULT 0,
    CONSTRAINT `fk_usuarios_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_tenant` ON `usuarios` (`tenant_id`);
CREATE INDEX `idx_rol` ON `usuarios` (`rol`);

-- --- tenant_modulos ---;
CREATE TABLE `tenant_modulos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_id` int NOT NULL,
    `modulo` varchar(30) NOT NULL,
    `habilitado` TINYINT(1) NOT NULL DEFAULT TRUE,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_tenant_modulo` (`tenant_id`, `modulo`),
    CONSTRAINT `fk_tenant_modulos_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --- configuracion ---;
CREATE TABLE `configuracion` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `clave` varchar(100) NOT NULL UNIQUE,
    `valor` text,
    `descripcion` varchar(255),
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_clave` ON `configuracion` (`clave`);

-- --- audit_logs ---;
CREATE TABLE `audit_logs` (
    `id` bigint AUTO_INCREMENT PRIMARY KEY,
    `usuario_id` int,
    `usuario_nombre` varchar(100),
    `accion` varchar(50) NOT NULL,
    `modulo` varchar(100) NOT NULL,
    `detalle` text,
    `ip_address` varchar(45),
    `user_agent` varchar(255),
    `created_at` datetime DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_usuario` ON `audit_logs` (`usuario_id`);
CREATE INDEX `idx_accion` ON `audit_logs` (`accion`);
CREATE INDEX `idx_modulo` ON `audit_logs` (`modulo`);
CREATE INDEX `idx_fecha` ON `audit_logs` (`created_at`);

-- --- roles_rutas ---;
CREATE TABLE `roles_rutas` (
    `rol` varchar(50) NOT NULL,
    `ruta` varchar(255) NOT NULL,
    PRIMARY KEY (`rol`, `ruta`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --- Datos iniciales ---;

-- Roles por defecto del sistema;
INSERT IGNORE INTO `roles` (`nombre`, `descripcion`, `activo`) VALUES ('ADMIN', 'Acceso total a todas las rutas', TRUE);
INSERT IGNORE INTO `roles` (`nombre`, `descripcion`, `activo`) VALUES ('OPERADOR', 'Rutas operativas del WMS', TRUE);
INSERT IGNORE INTO `roles` (`nombre`, `descripcion`, `activo`) VALUES ('CONSULTA', 'Acceso de solo lectura', TRUE);

INSERT IGNORE INTO `configuracion` (`clave`, `valor`, `descripcion`) VALUES ('app_version', '1.0.0', 'Version actual de la aplicacion');
INSERT IGNORE INTO `configuracion` (`clave`, `valor`, `descripcion`) VALUES ('app_name', 'Taurus WMS', 'Nombre de la aplicacion');
INSERT IGNORE INTO `configuracion` (`clave`, `valor`, `descripcion`) VALUES ('mantenimiento', 'false', 'Modo mantenimiento (true/false)');

-- Permisos de rutas por rol;
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('ADMIN', '*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/imagen/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/distribucion/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/materiales/fichas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/ubicaciones/generar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipoubicacion/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/zonas/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/sugeridos');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/tipos-almacenamiento/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/probar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/consola/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/comando/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/indicador/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/consultas/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/mover/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/inventario');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/inventario/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/inventario/crear');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/inventario/equipo/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking/crear');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking/tomar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking/equipo/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/vlm/picking/anular/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clases-pedido/plantilla-datos/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/proveedores/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/clientes/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/categorias/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/unidades/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/transportes/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/rutas/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/nuevo');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/editar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/eliminar_masivo');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/picking_json');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/preparacion/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/preparar_masivo');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/resumen_preparar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/cambiar_ruta_transporte');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/filtros/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/pedidos/contenedor_stock');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/nueva');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/buscar_*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/guardar_item');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/eliminar_item/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/cerrar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/eliminar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/confirmar_stock/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/anular/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/recepciones/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/nueva');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/guardar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/confirmar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/modificar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/anular/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/buscar_*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/omc/tipos_ubicacion');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/despacho');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/despacho/despachar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/despacho/despachar_masivo');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/stockcontable');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/stockcontable/editar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/stockcontable/importar');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/stockcontable/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/stockcontable/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/inventario');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/inventario/crear');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/inventario/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/parametros');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/actualizar_parametros');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/movil');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/movil/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('OPERADOR', '/sidebar-preferences');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/materiales');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/materiales/imagen/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/materiales/distribucion/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/materiales/fichas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/ubicaciones');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/tipoubicacion');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/proveedores');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/clientes');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/categorias');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/unidades');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/transportes');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/rutas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/zonas');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/tipos-almacenamiento');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/consola/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/consultas/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/inventario');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/inventario/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/picking');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/vlm/picking/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/clases-pedido');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/pedidos');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/pedidos/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/pedidos/filtros/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/pedidos/buscar_contenedores');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/pedidos/contenedor_stock');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/recepciones');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/recepciones/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/recepciones/buscar_*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/omc');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/omc/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/omc/buscar_*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/despacho');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/stockcontable');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/stockcontable/exportar/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/stockcontable/plantilla/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/inventario');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/inventario/ver/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/parametros');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/reportes');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/reportes/*');
INSERT IGNORE INTO `roles_rutas` (`rol`, `ruta`) VALUES ('CONSULTA', '/sidebar-preferences');


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: mysql;

SET NAMES utf8mb4;

-- TAURUS WMS - Schema para taurus_wms (datos operativos);
-- Engine: mysql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_wms;
CREATE DATABASE IF NOT EXISTS taurus_wms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE taurus_wms;


-- --- zonas ---;
CREATE TABLE `zonas` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(20) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `descripcion` text,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_zonas_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_zona_activo` ON `zonas` (`activo`);
CREATE INDEX `idx_zonas_tenant` ON `zonas` (`tenant_id`);

-- --- tipoubicacion ---;
CREATE TABLE `tipoubicacion` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `descripcion` varchar(100) NOT NULL,
    `operacion` char(1),
    `soporte_picking` TINYINT(1) NOT NULL DEFAULT FALSE,
    `tenant_id` int
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_tipoubicacion_tenant` ON `tipoubicacion` (`tenant_id`);

-- --- tipos_almacenamiento ---;
CREATE TABLE `tipos_almacenamiento` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(20) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `descripcion` varchar(200),
    `automatizado` TINYINT(1) NOT NULL DEFAULT FALSE,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_tipos_almac_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_tipos_almac_tenant` ON `tipos_almacenamiento` (`tenant_id`);

-- --- categorias ---;
CREATE TABLE `categorias` (
    `id_categoria` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(50),
    `nombre` varchar(100) NOT NULL,
    `descripcion` text,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_categorias_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_categorias_tenant` ON `categorias` (`tenant_id`);

-- --- proveedores ---;
CREATE TABLE `proveedores` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(50),
    `razonsocial` varchar(200) NOT NULL,
    `cuit` varchar(50),
    `direccion` varchar(500),
    `telefono` varchar(50),
    `email` varchar(100),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_proveedores_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_proveedores_tenant` ON `proveedores` (`tenant_id`);

-- --- rutas ---;
CREATE TABLE `rutas` (
    `id_ruta` int AUTO_INCREMENT PRIMARY KEY,
    `nombre_ruta` varchar(100) NOT NULL,
    `descripcion` text,
    `activo` TINYINT(1) DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_rutas_nombre_tenant` (`nombre_ruta`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_rutas_tenant` ON `rutas` (`tenant_id`);

-- --- unidades_medida ---;
CREATE TABLE `unidades_medida` (
    `id_unidad` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(50) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `simbolo` varchar(20),
    `tipo_magnitud` varchar(50) DEFAULT 'CANTIDAD',
    `conversion_a_base` decimal(12,4) DEFAULT 1.0,
    `unidad_base_referencia` varchar(50),
    `decimales_permitidos` int DEFAULT 0,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_unidades_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_unidades_tenant` ON `unidades_medida` (`tenant_id`);

-- --- ubicaciones ---;
CREATE TABLE `ubicaciones` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(50) NOT NULL,
    `nombre` varchar(100),
    `descipcion` varchar(200),
    `tipoubicacion` int,
    `id_tipo_almacenamiento` int,
    `zona` varchar(50),
    `id_zona` int,
    `pasillo` varchar(20),
    `estante` varchar(20),
    `nivel` varchar(20),
    `posicion` varchar(20),
    `coordenadaA` varchar(20),
    `coordenadaB` varchar(20),
    `coordenadaC` varchar(20),
    `coordenadaD` varchar(20),
    `capacidad_maxima` int NOT NULL DEFAULT 0,
    `peso_maximo` decimal(12,3) NOT NULL DEFAULT 0,
    `volumen_maximo` decimal(12,3) NOT NULL DEFAULT 0,
    `ocupado` int NOT NULL DEFAULT 0,
    `disponible_entrada` TINYINT(1) NOT NULL DEFAULT TRUE,
    `disponible_salida` TINYINT(1) NOT NULL DEFAULT TRUE,
    `orden_picking` int NOT NULL DEFAULT 0,
    `indicador` int,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_ubicaciones_codigo_tenant` (`codigo`, `tenant_id`),
    CONSTRAINT `fk_ubicaciones_id_zona` FOREIGN KEY (`id_zona`) REFERENCES `zonas` (`id`) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_ubicaciones_id_tipo_almacenamiento` FOREIGN KEY (`id_tipo_almacenamiento`) REFERENCES `tipos_almacenamiento` (`id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_ubicaciones_tenant` ON `ubicaciones` (`tenant_id`);
CREATE INDEX `idx_ubi_zona` ON `ubicaciones` (`id_zona`);
CREATE INDEX `idx_ubi_tipo` ON `ubicaciones` (`tipoubicacion`);
CREATE INDEX `idx_ubi_tipo_almac` ON `ubicaciones` (`id_tipo_almacenamiento`);

-- --- transportes ---;
CREATE TABLE `transportes` (
    `id_transporte` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(100),
    `razonsocial` varchar(200) NOT NULL,
    `cuit` varchar(50),
    `telefono` varchar(50),
    `email` varchar(100),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `id_muelle_salida` int,
    `tenant_id` int,
    UNIQUE KEY `uk_transportes_codigo_tenant` (`codigo`, `tenant_id`),
    CONSTRAINT `fk_transportes_id_muelle_salida` FOREIGN KEY (`id_muelle_salida`) REFERENCES `ubicaciones` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_transportes_tenant` ON `transportes` (`tenant_id`);

-- --- transporte_rutas ---;
CREATE TABLE `transporte_rutas` (
    `id_transporte` int NOT NULL,
    `id_ruta` int NOT NULL,
    `observaciones` text,
    `tenant_id` int,
    PRIMARY KEY (`id_transporte`, `id_ruta`),
    CONSTRAINT `fk_transporte_rutas_id_transporte` FOREIGN KEY (`id_transporte`) REFERENCES `transportes` (`id_transporte`) ON DELETE CASCADE,
    CONSTRAINT `fk_transporte_rutas_id_ruta` FOREIGN KEY (`id_ruta`) REFERENCES `rutas` (`id_ruta`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_transporte_rutas_tenant` ON `transporte_rutas` (`tenant_id`);

-- --- clientes ---;
CREATE TABLE `clientes` (
    `id_cliente` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(100),
    `razonsocial` varchar(200) NOT NULL,
    `nombre_fantasia` varchar(200),
    `cuit` varchar(50),
    `direccion` varchar(255),
    `localidad` varchar(100),
    `provincia` varchar(100),
    `telefono` varchar(50),
    `email` varchar(100),
    `contacto_nombre` varchar(100),
    `sitio_web` varchar(255),
    `id_ruta` int,
    `id_transporte_predeterminado` int,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_clientes_codigo_tenant` (`codigo`, `tenant_id`),
    CONSTRAINT `fk_clientes_id_ruta` FOREIGN KEY (`id_ruta`) REFERENCES `rutas` (`id_ruta`) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_clientes_id_transporte_predeterminado` FOREIGN KEY (`id_transporte_predeterminado`) REFERENCES `transportes` (`id_transporte`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_clientes_tenant` ON `clientes` (`tenant_id`);

-- --- cliente_contactos ---;
CREATE TABLE `cliente_contactos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_cliente` int NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `apellido` varchar(100),
    `departamento` varchar(100),
    `rol` varchar(100),
    `telefono` varchar(50),
    `email` varchar(100),
    `tenant_id` int,
    CONSTRAINT `fk_cliente_contactos_id_cliente` FOREIGN KEY (`id_cliente`) REFERENCES `clientes` (`id_cliente`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_cliente_contactos_cliente` ON `cliente_contactos` (`id_cliente`);
CREATE INDEX `idx_cliente_contactos_tenant` ON `cliente_contactos` (`tenant_id`);

-- --- materiales ---;
CREATE TABLE `materiales` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(100) NOT NULL,
    `codigo_barras` varchar(100),
    `codigo_alternativo` varchar(100),
    `codigo_proveedor` varchar(100),
    `nombre` varchar(255) NOT NULL,
    `descripcion` text,
    `categoria_id` int,
    `stock_minimo` decimal(12,3) DEFAULT 0,
    `stock_maximo` decimal(12,3) DEFAULT 0,
    `stock_reposicion` decimal(12,3) DEFAULT 0,
    `unidad_medida_id` int,
    `trazabilidad` ENUM('ninguna','lote','serie') NOT NULL DEFAULT 'ninguna',
    `metodo_picking` varchar(20) NOT NULL DEFAULT 'libre',
    `peso_bruto` decimal(10,3),
    `peso_neto` decimal(10,3),
    `volumen` decimal(12,4),
    `volumen_unidad_id` int,
    `imagen_ruta` varchar(500),
    `costo_promedio` decimal(12,4) DEFAULT 0,
    `ultimo_costo` decimal(12,4) DEFAULT 0,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_materiales_codigo_tenant` (`codigo`, `tenant_id`),
    CONSTRAINT `fk_materiales_categoria_id` FOREIGN KEY (`categoria_id`) REFERENCES `categorias` (`id_categoria`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_materiales_tenant` ON `materiales` (`tenant_id`);
CREATE INDEX `idx_mat_categoria` ON `materiales` (`categoria_id`);
CREATE INDEX `idx_mat_codigo_barras` ON `materiales` (`codigo_barras`);

-- --- material_proveedor ---;
CREATE TABLE `material_proveedor` (
    `id_material` int NOT NULL,
    `id_proveedor` int NOT NULL,
    `codigo_referencia_prov` varchar(100),
    `es_habitual` TINYINT(1) NOT NULL DEFAULT FALSE,
    `tenant_id` int,
    PRIMARY KEY (`id_material`, `id_proveedor`),
    CONSTRAINT `fk_material_proveedor_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_material_proveedor_id_proveedor` FOREIGN KEY (`id_proveedor`) REFERENCES `proveedores` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_matprov_tenant` ON `material_proveedor` (`tenant_id`);

-- --- material_presentaciones ---;
CREATE TABLE `material_presentaciones` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_material` int NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `codigo_barras` varchar(20),
    `cantidad_unidades` decimal(10,3) NOT NULL DEFAULT 1.0,
    `peso_bruto` decimal(10,3),
    `peso_neto` decimal(10,3),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_pres_barcode_tenant` (`codigo_barras`, `tenant_id`),
    CONSTRAINT `fk_material_presentaciones_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_matpres_tenant` ON `material_presentaciones` (`tenant_id`);

-- --- stockcontable ---;
CREATE TABLE `stockcontable` (
    `ID` int AUTO_INCREMENT PRIMARY KEY,
    `Ubicacion` int NOT NULL,
    `Material` int NOT NULL,
    `Lote` varchar(100) NOT NULL DEFAULT 'UNICO',
    `TipoStock` ENUM('Libre Venta','Calidad','Bloqueado','Mal Estado') NOT NULL DEFAULT 'Libre Venta',
    `UltimaEntrada` datetime,
    `UltimaSalida` datetime,
    `UltimoMovimiento` datetime,
    `UsuarioUltimoMov` varchar(100),
    `FechaVencimiento` date,
    `StockTotal` decimal(15,4) NOT NULL DEFAULT 0,
    `StockDisponible` decimal(15,4) NOT NULL DEFAULT 0,
    `StockEntrando` decimal(15,4) NOT NULL DEFAULT 0,
    `StockSaliendo` decimal(15,4) NOT NULL DEFAULT 0,
    `IDContenedor` varchar(10) NOT NULL,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_stock_pos` (`Ubicacion`, `Material`, `IDContenedor`),
    CONSTRAINT `fk_stockcontable_Ubicacion` FOREIGN KEY (`Ubicacion`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_stockcontable_Material` FOREIGN KEY (`Material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_material` ON `stockcontable` (`Material`);
CREATE INDEX `idx_ubicacion` ON `stockcontable` (`Ubicacion`);
CREATE INDEX `idx_lote` ON `stockcontable` (`Lote`);
CREATE INDEX `idx_tipo_stock` ON `stockcontable` (`TipoStock`);
CREATE INDEX `idx_contenedor` ON `stockcontable` (`IDContenedor`);
CREATE INDEX `idx_stockcontable_tenant` ON `stockcontable` (`tenant_id`);

-- --- stock_movimientos ---;
CREATE TABLE `stock_movimientos` (
    `id` bigint AUTO_INCREMENT PRIMARY KEY,
    `tenant_id` int,
    `fecha` datetime NOT NULL,
    `usuario` varchar(100),
    `accion` varchar(60) NOT NULL,
    `modulo` varchar(50),
    `id_ubicacion` int,
    `id_material` int,
    `id_contenedor` varchar(10),
    `lote` varchar(100),
    `tipo_stock` varchar(50),
    `cantidad` decimal(15,4),
    `detalle` varchar(500),
    `documento` varchar(30),
    `salida_publicada` TINYINT(1) NOT NULL DEFAULT FALSE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_stockmov_tenant` ON `stock_movimientos` (`tenant_id`);
CREATE INDEX `idx_stockmov_salida` ON `stock_movimientos` (`accion`, `salida_publicada`);
CREATE INDEX `idx_stockmov_fecha` ON `stock_movimientos` (`fecha`);
CREATE INDEX `idx_stockmov_material` ON `stock_movimientos` (`id_material`);
CREATE INDEX `idx_stockmov_ubicacion` ON `stock_movimientos` (`id_ubicacion`);
CREATE INDEX `idx_stockmov_contenedor` ON `stock_movimientos` (`id_contenedor`);
CREATE INDEX `idx_stockmov_documento` ON `stock_movimientos` (`tenant_id`, `documento`);

-- --- clases_pedido ---;
CREATE TABLE `clases_pedido` (
    `id_clase` int AUTO_INCREMENT PRIMARY KEY,
    `nombre` varchar(100) NOT NULL,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `tenant_id` int,
    UNIQUE KEY `uk_clases_pedido_nombre_tenant` (`nombre`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_clases_pedido_tenant` ON `clases_pedido` (`tenant_id`);

-- --- recepciones_cabecera ---;
CREATE TABLE `recepciones_cabecera` (
    `id_recepcion` int AUTO_INCREMENT PRIMARY KEY,
    `numero` varchar(20) NOT NULL,
    `id_proveedor` int NOT NULL,
    `referencia_externa` varchar(50),
    `estado` ENUM('Abierta','Cerrada','Confirmada','Anulada') NOT NULL DEFAULT 'Abierta',
    `id_contenedor` varchar(10) NOT NULL,
    `id_ubicacion_recep` int NOT NULL,
    `id_ubicacion_destino` int,
    `observaciones` text,
    `fecha_recepcion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_cierre` datetime,
    `usuario_creacion` varchar(100) NOT NULL,
    `usuario_cierre` varchar(100),
    `tenant_id` int,
    `salida_publicada` TINYINT(1) NOT NULL DEFAULT FALSE,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_recepciones_numero_tenant` (`numero`, `tenant_id`),
    CONSTRAINT `fk_recepciones_cabecera_id_proveedor` FOREIGN KEY (`id_proveedor`) REFERENCES `proveedores` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_recepciones_cabecera_id_ubicacion_recep` FOREIGN KEY (`id_ubicacion_recep`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_recepciones_cabecera_id_ubicacion_destino` FOREIGN KEY (`id_ubicacion_destino`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_rec_salida` ON `recepciones_cabecera` (`estado`, `salida_publicada`);
CREATE INDEX `idx_rec_proveedor` ON `recepciones_cabecera` (`id_proveedor`);
CREATE INDEX `idx_rec_referencia` ON `recepciones_cabecera` (`id_proveedor`, `referencia_externa`);
CREATE INDEX `idx_rec_estado` ON `recepciones_cabecera` (`estado`);
CREATE INDEX `idx_rec_contenedor` ON `recepciones_cabecera` (`id_contenedor`);
CREATE INDEX `idx_rec_ubicrec` ON `recepciones_cabecera` (`id_ubicacion_recep`);
CREATE INDEX `idx_rec_ubicdest` ON `recepciones_cabecera` (`id_ubicacion_destino`);
CREATE INDEX `idx_rec_fecha` ON `recepciones_cabecera` (`fecha_recepcion`);
CREATE INDEX `idx_recepciones_cab_tenant` ON `recepciones_cabecera` (`tenant_id`);

-- --- recepciones_detalle ---;
CREATE TABLE `recepciones_detalle` (
    `id_detalle` int AUTO_INCREMENT PRIMARY KEY,
    `id_recepcion` int NOT NULL,
    `id_material` int NOT NULL,
    `id_contenedor` varchar(10) NOT NULL DEFAULT '',
    `lote` varchar(100) NOT NULL DEFAULT 'UNICO',
    `fecha_vencimiento` date,
    `cantidad_esperada` decimal(15,4) NOT NULL DEFAULT 0,
    `cantidad_recibida` decimal(15,4) NOT NULL DEFAULT 0,
    `tipo_stock` ENUM('Libre Venta','Calidad','Bloqueado','Mal Estado') NOT NULL DEFAULT 'Libre Venta',
    `observaciones` text,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_det_recep_mat_lote` (`id_recepcion`, `id_contenedor`, `id_material`, `lote`, `tipo_stock`),
    CONSTRAINT `fk_recepciones_detalle_id_recepcion` FOREIGN KEY (`id_recepcion`) REFERENCES `recepciones_cabecera` (`id_recepcion`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_recepciones_detalle_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_det_recepcion` ON `recepciones_detalle` (`id_recepcion`);
CREATE INDEX `idx_det_contenedor` ON `recepciones_detalle` (`id_contenedor`);
CREATE INDEX `idx_det_material` ON `recepciones_detalle` (`id_material`);
CREATE INDEX `idx_det_lote` ON `recepciones_detalle` (`lote`);
CREATE INDEX `idx_recepciones_det_tenant` ON `recepciones_detalle` (`tenant_id`);

-- --- pedidos_cabecera ---;
CREATE TABLE `pedidos_cabecera` (
    `id_pedido` int AUTO_INCREMENT PRIMARY KEY,
    `nro_pedido` varchar(20) NOT NULL,
    `id_cliente` int NOT NULL,
    `id_clase` int,
    `fecha_pedido` date NOT NULL,
    `id_ruta` int,
    `id_transporte` int,
    `direccion_entrega` varchar(255),
    `observaciones` text,
    `estado` varchar(50) NOT NULL DEFAULT 'Pendiente',
    `fecha_despacho` datetime,
    `usuario_despacho` varchar(100),
    `tenant_id` int,
    `salida_estado` varchar(20),
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_pedidos_nro_tenant` (`nro_pedido`, `tenant_id`),
    CONSTRAINT `fk_pedidos_cabecera_id_cliente` FOREIGN KEY (`id_cliente`) REFERENCES `clientes` (`id_cliente`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_cabecera_id_clase` FOREIGN KEY (`id_clase`) REFERENCES `clases_pedido` (`id_clase`) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_cabecera_id_ruta` FOREIGN KEY (`id_ruta`) REFERENCES `rutas` (`id_ruta`) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_cabecera_id_transporte` FOREIGN KEY (`id_transporte`) REFERENCES `transportes` (`id_transporte`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_pedido_cliente` ON `pedidos_cabecera` (`id_cliente`);
CREATE INDEX `idx_pedido_estado` ON `pedidos_cabecera` (`estado`);
CREATE INDEX `idx_pedido_fecha` ON `pedidos_cabecera` (`fecha_pedido`);
CREATE INDEX `idx_pedidos_cab_tenant` ON `pedidos_cabecera` (`tenant_id`);

-- --- pedidos_detalle ---;
CREATE TABLE `pedidos_detalle` (
    `id_detalle` int AUTO_INCREMENT PRIMARY KEY,
    `id_pedido` int NOT NULL,
    `id_material` int NOT NULL,
    `cantidad` decimal(15,4) NOT NULL DEFAULT 0,
    `Cantidad_preparada` decimal(10,2) NOT NULL DEFAULT 0,
    `tipo_stock` varchar(20) NOT NULL DEFAULT 'Libre Venta',
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_pedidos_detalle_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_detalle_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_pd_pedido` ON `pedidos_detalle` (`id_pedido`);
CREATE INDEX `idx_pd_material` ON `pedidos_detalle` (`id_material`);
CREATE INDEX `idx_pedidos_det_tenant` ON `pedidos_detalle` (`tenant_id`);

-- --- pedidos_picking ---;
CREATE TABLE `pedidos_picking` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_pedido` int NOT NULL,
    `id_material` int NOT NULL,
    `lote` varchar(100),
    `tipo_stock` varchar(20) NOT NULL DEFAULT 'Libre Venta',
    `cantidad` decimal(15,4) NOT NULL DEFAULT 0,
    `id_ubicacion_origen` int NOT NULL,
    `contenedor_origen` varchar(10) NOT NULL,
    `id_ubicacion_destino` int NOT NULL,
    `contenedor_destino` varchar(10) NOT NULL,
    `usuario` varchar(100),
    `fecha` datetime NOT NULL,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `fk_pedidos_picking_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_picking_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_ppk_pedido` ON `pedidos_picking` (`id_pedido`);
CREATE INDEX `idx_ppk_contenedor` ON `pedidos_picking` (`contenedor_destino`);
CREATE INDEX `idx_ppk_tenant` ON `pedidos_picking` (`tenant_id`);

-- --- omc ---;
CREATE TABLE `omc` (
    `id_omc` int AUTO_INCREMENT PRIMARY KEY,
    `numero` varchar(20) NOT NULL,
    `id_contenedor` varchar(20),
    `id_contenedor_destino` varchar(20),
    `id_ubicacion_origen` int,
    `id_ubicacion_destino` int NOT NULL,
    `id_recepcion` int,
    `id_pedido` int,
    `estado` ENUM('Pendiente','Confirmada','Anulada') NOT NULL DEFAULT 'Pendiente',
    `observaciones` text,
    `fecha_creacion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_confirmacion` datetime,
    `fecha_anulacion` datetime,
    `usuario_creacion` varchar(100) NOT NULL,
    `usuario_confirmacion` varchar(100),
    `usuario_anulacion` varchar(100),
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_omc_numero_tenant` (`numero`, `tenant_id`),
    CONSTRAINT `fk_omc_id_ubicacion_origen` FOREIGN KEY (`id_ubicacion_origen`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_omc_id_ubicacion_destino` FOREIGN KEY (`id_ubicacion_destino`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_omc_id_recepcion` FOREIGN KEY (`id_recepcion`) REFERENCES `recepciones_cabecera` (`id_recepcion`) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_omc_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_omc_contenedor` ON `omc` (`id_contenedor`);
CREATE INDEX `idx_omc_origen` ON `omc` (`id_ubicacion_origen`);
CREATE INDEX `idx_omc_destino` ON `omc` (`id_ubicacion_destino`);
CREATE INDEX `idx_omc_estado` ON `omc` (`estado`);
CREATE INDEX `idx_omc_recepcion` ON `omc` (`id_recepcion`);
CREATE INDEX `idx_omc_pedido` ON `omc` (`id_pedido`);
CREATE INDEX `idx_omc_tenant` ON `omc` (`tenant_id`);
CREATE INDEX `idx_omc_fecha` ON `omc` (`fecha_creacion`);

-- --- omc_contenedores ---;
CREATE TABLE `omc_contenedores` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_omc` int NOT NULL,
    `id_contenedor` varchar(20) NOT NULL,
    `id_contenedor_destino` varchar(20),
    `id_ubicacion_origen` int NOT NULL,
    `tenant_id` int,
    CONSTRAINT `fk_omc_contenedores_id_omc` FOREIGN KEY (`id_omc`) REFERENCES `omc` (`id_omc`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_omc_contenedores_id_ubicacion_origen` FOREIGN KEY (`id_ubicacion_origen`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_omc_cont_tenant` ON `omc_contenedores` (`tenant_id`);

-- --- vlm_guardados ---;
CREATE TABLE `vlm_guardados` (
    `id_guardado` int AUTO_INCREMENT PRIMARY KEY,
    `numero` varchar(20) NOT NULL,
    `equipo` varchar(20) NOT NULL,
    `id_recepcion` int,
    `estado` ENUM('Pendiente','Confirmado') NOT NULL DEFAULT 'Pendiente',
    `usuario_creacion` varchar(100),
    `fecha_creacion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `usuario_confirmacion` varchar(100),
    `fecha_confirmacion` datetime,
    `boca` int,
    `modo_validar` varchar(10),
    `usuario_plc` varchar(100),
    `id_detalle_en_curso` int,
    `estacion_en_curso` int,
    `aviso` varchar(500),
    `tenant_id` int,
    UNIQUE KEY `uk_vlm_guardados_numero_tenant` (`numero`, `tenant_id`),
    CONSTRAINT `fk_vlm_guardados_id_recepcion` FOREIGN KEY (`id_recepcion`) REFERENCES `recepciones_cabecera` (`id_recepcion`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_guardados_recepcion` ON `vlm_guardados` (`id_recepcion`);
CREATE INDEX `idx_vlm_guardados_tenant` ON `vlm_guardados` (`tenant_id`);

-- --- vlm_guardados_detalle ---;
CREATE TABLE `vlm_guardados_detalle` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_guardado` int NOT NULL,
    `bandeja` varchar(20),
    `id_ubicacion` int NOT NULL,
    `id_material` int NOT NULL,
    `lote` varchar(100) NOT NULL,
    `tipo_stock` varchar(20) NOT NULL,
    `fecha_vencimiento` date,
    `cantidad` decimal(15,4) NOT NULL,
    `id_contenedor_origen` varchar(10) NOT NULL,
    `id_contenedor_destino` varchar(10),
    `modo` varchar(10),
    `estado` ENUM('Pendiente','Guardado') NOT NULL DEFAULT 'Pendiente',
    `usuario_guardado` varchar(100),
    `fecha_guardado` datetime,
    `tenant_id` int,
    CONSTRAINT `fk_vlm_guardados_detalle_id_guardado` FOREIGN KEY (`id_guardado`) REFERENCES `vlm_guardados` (`id_guardado`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_guardados_detalle_id_ubicacion` FOREIGN KEY (`id_ubicacion`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_guardados_detalle_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_det_guardado` ON `vlm_guardados_detalle` (`id_guardado`);
CREATE INDEX `idx_vlm_det_tenant` ON `vlm_guardados_detalle` (`tenant_id`);

-- --- vlm_pickings ---;
CREATE TABLE `vlm_pickings` (
    `id_picking` int AUTO_INCREMENT PRIMARY KEY,
    `numero` varchar(20) NOT NULL,
    `equipo` varchar(20) NOT NULL,
    `estado` ENUM('Pendiente','Terminado','Anulado') NOT NULL DEFAULT 'Pendiente',
    `usuario_creacion` varchar(100),
    `fecha_creacion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `usuario_fin` varchar(100),
    `fecha_fin` datetime,
    `boca` int,
    `usuario_plc` varchar(100),
    `id_detalle_en_curso` int,
    `estacion_en_curso` int,
    `aviso` varchar(500),
    `tenant_id` int,
    UNIQUE KEY `uk_vlm_pickings_numero_tenant` (`numero`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_pickings_equipo_estado` ON `vlm_pickings` (`equipo`, `estado`);
CREATE INDEX `idx_vlm_pickings_tenant` ON `vlm_pickings` (`tenant_id`);

-- --- vlm_pickings_pedidos ---;
CREATE TABLE `vlm_pickings_pedidos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_picking` int NOT NULL,
    `id_pedido` int NOT NULL,
    `cajon` int NOT NULL,
    `contenedor` varchar(10) NOT NULL,
    `tenant_id` int,
    UNIQUE KEY `uk_vlm_pkp_cajon` (`id_picking`, `cajon`),
    UNIQUE KEY `uk_vlm_pkp_pedido` (`id_picking`, `id_pedido`),
    CONSTRAINT `fk_vlm_pickings_pedidos_id_picking` FOREIGN KEY (`id_picking`) REFERENCES `vlm_pickings` (`id_picking`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_pickings_pedidos_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_pkp_pedido` ON `vlm_pickings_pedidos` (`id_pedido`);

-- --- vlm_pickings_detalle ---;
CREATE TABLE `vlm_pickings_detalle` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_picking` int NOT NULL,
    `id_pedido` int NOT NULL,
    `id_detalle_pedido` int NOT NULL,
    `cajon` int NOT NULL,
    `bandeja` varchar(20),
    `id_ubicacion` int NOT NULL,
    `id_material` int NOT NULL,
    `lote` varchar(100) NOT NULL,
    `tipo_stock` varchar(20) NOT NULL,
    `id_contenedor` varchar(10) NOT NULL,
    `contenedor_destino` varchar(10) NOT NULL,
    `cantidad` decimal(15,4) NOT NULL,
    `cantidad_tomada` decimal(15,4),
    `estado` ENUM('Pendiente','Tomado','Anulado') NOT NULL DEFAULT 'Pendiente',
    `usuario` varchar(100),
    `fecha` datetime,
    `tenant_id` int,
    CONSTRAINT `fk_vlm_pickings_detalle_id_picking` FOREIGN KEY (`id_picking`) REFERENCES `vlm_pickings` (`id_picking`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_pickings_detalle_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_pickings_detalle_id_ubicacion` FOREIGN KEY (`id_ubicacion`) REFERENCES `ubicaciones` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_vlm_pickings_detalle_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_pkd_picking` ON `vlm_pickings_detalle` (`id_picking`);
CREATE INDEX `idx_vlm_pkd_pedido` ON `vlm_pickings_detalle` (`id_pedido`);
CREATE INDEX `idx_vlm_pkd_tenant` ON `vlm_pickings_detalle` (`tenant_id`);

-- --- vlm_inventarios ---;
CREATE TABLE `vlm_inventarios` (
    `id_vlm_inventario` int AUTO_INCREMENT PRIMARY KEY,
    `id_inventario` int NOT NULL,
    `numero` varchar(20) NOT NULL,
    `equipo` varchar(20) NOT NULL,
    `estado` ENUM('Pendiente','Terminado') NOT NULL DEFAULT 'Pendiente',
    `usuario_creacion` varchar(100),
    `fecha_creacion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `boca` int,
    `usuario_plc` varchar(100),
    `id_detalle_en_curso` int,
    `estacion_en_curso` int,
    `aviso` varchar(500),
    `tenant_id` int,
    UNIQUE KEY `uk_vlm_inventarios_inventario` (`id_inventario`),
    CONSTRAINT `fk_vlm_inventarios_id_inventario` FOREIGN KEY (`id_inventario`) REFERENCES `inventarios_cabecera` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_inventarios_equipo_estado` ON `vlm_inventarios` (`equipo`, `estado`);
CREATE INDEX `idx_vlm_inventarios_tenant` ON `vlm_inventarios` (`tenant_id`);

-- --- vlm_equipos ---;
CREATE TABLE `vlm_equipos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `codigo` varchar(12) NOT NULL,
    `nombre` varchar(100) NOT NULL,
    `tipo` varchar(20) NOT NULL DEFAULT 'VLM',
    `marca` varchar(60),
    `modelo` varchar(60),
    `bocas` int NOT NULL DEFAULT 1,
    `estaciones_boca1` varchar(7),
    `estaciones_boca2` varchar(7),
    `indicador` varchar(10) NOT NULL DEFAULT 'led',
    `indicador_max` int NOT NULL DEFAULT 32,
    `protocolo` varchar(20) NOT NULL DEFAULT 'manual',
    `host` varchar(100),
    `puerto` int,
    `unit_id` int,
    `timeout_ms` int,
    `intervalo_ms` int,
    `observaciones` varchar(500),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `fecha_alta` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `tenant_id` int,
    UNIQUE KEY `uk_vlm_equipos_codigo_tenant` (`codigo`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_equipos_tenant` ON `vlm_equipos` (`tenant_id`);

-- --- vlm_estado ---;
CREATE TABLE `vlm_estado` (
    `id_equipo` int PRIMARY KEY,
    `conectado` TINYINT(1) NOT NULL DEFAULT FALSE,
    `registros` varchar(255),
    `bandejas` varchar(255),
    `error` varchar(500),
    `validacion_b1` datetime,
    `validacion_b2` datetime,
    `controlador` varchar(100),
    `fecha_lectura` datetime,
    `tenant_id` int,
    CONSTRAINT `fk_vlm_estado_id_equipo` FOREIGN KEY (`id_equipo`) REFERENCES `vlm_equipos` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_estado_tenant` ON `vlm_estado` (`tenant_id`);

-- --- vlm_comandos ---;
CREATE TABLE `vlm_comandos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_equipo` int NOT NULL,
    `tipo` varchar(20) NOT NULL,
    `boca` int NOT NULL DEFAULT 1,
    `valor` int,
    `estado` varchar(12) NOT NULL DEFAULT 'pendiente',
    `error` varchar(500),
    `usuario` varchar(100),
    `fecha_creacion` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_envio` datetime,
    `fecha_fin` datetime,
    `tenant_id` int,
    CONSTRAINT `fk_vlm_comandos_id_equipo` FOREIGN KEY (`id_equipo`) REFERENCES `vlm_equipos` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_vlm_comandos_equipo_estado` ON `vlm_comandos` (`id_equipo`, `estado`);
CREATE INDEX `idx_vlm_comandos_tenant` ON `vlm_comandos` (`tenant_id`);

-- --- inventarios_cabecera ---;
CREATE TABLE `inventarios_cabecera` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `numero` varchar(20) NOT NULL,
    `descripcion` varchar(200),
    `estado` ENUM('Abierto','Cerrado','Ajustado','Anulado') DEFAULT 'Abierto',
    `fecha_creacion` datetime DEFAULT CURRENT_TIMESTAMP,
    `usuario_creacion` varchar(100),
    `fecha_cierre` datetime,
    `usuario_cierre` varchar(100),
    `fecha_anulacion` datetime,
    `usuario_anulacion` varchar(100),
    `fecha_ajuste` datetime,
    `usuario_ajuste` varchar(100),
    `origen` varchar(20) NOT NULL DEFAULT 'manual',
    `tenant_id` int,
    UNIQUE KEY `uk_inventarios_numero_tenant` (`numero`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_inventarios_cab_tenant` ON `inventarios_cabecera` (`tenant_id`);
CREATE INDEX `idx_inventarios_cab_fecha` ON `inventarios_cabecera` (`fecha_creacion`);

-- --- inventarios_detalle ---;
CREATE TABLE `inventarios_detalle` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_inventario` int NOT NULL,
    `id_ubicacion` int NOT NULL,
    `id_material` int NOT NULL,
    `id_contenedor` varchar(20) DEFAULT '',
    `lote` varchar(100) DEFAULT 'UNICO',
    `tipo_stock` varchar(50) DEFAULT 'Libre Venta',
    `stock_sistema` decimal(15,3) DEFAULT 0,
    `stock_contado` decimal(15,3),
    `fecha_conteo` datetime,
    `usuario_conteo` varchar(100),
    `ajuste` decimal(15,3),
    `resultado_ajuste` varchar(200),
    `tenant_id` int,
    CONSTRAINT `fk_inventarios_detalle_id_inventario` FOREIGN KEY (`id_inventario`) REFERENCES `inventarios_cabecera` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_inventarios_det_tenant` ON `inventarios_detalle` (`tenant_id`);

-- --- Datos iniciales ---;

INSERT IGNORE INTO `clases_pedido` (`nombre`, `activo`) VALUES ('Venta', TRUE);
INSERT IGNORE INTO `clases_pedido` (`nombre`, `activo`) VALUES ('Reposicion', TRUE);
INSERT IGNORE INTO `clases_pedido` (`nombre`, `activo`) VALUES ('Muestra', TRUE);
INSERT IGNORE INTO `clases_pedido` (`nombre`, `activo`) VALUES ('Devolucion', TRUE);


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: mysql;

SET NAMES utf8mb4;

-- TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos);
-- Engine: mysql;
-- Generado por modules/schema_generator.py;

DROP DATABASE IF EXISTS taurus_intercambio;
CREATE DATABASE IF NOT EXISTS taurus_intercambio CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE taurus_intercambio;


-- --- intercambio_materiales ---;
CREATE TABLE `intercambio_materiales` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `codigo` varchar(100) NOT NULL,
    `codigo_barras` varchar(100),
    `nombre` varchar(255) NOT NULL,
    `descripcion` text,
    `categoria_codigo` varchar(50),
    `stock_minimo` decimal(12,3) DEFAULT 0,
    `stock_maximo` decimal(12,3) DEFAULT 0,
    `unidad_medida_codigo` varchar(50),
    `trazabilidad` ENUM('ninguna','lote','serie') NOT NULL DEFAULT 'ninguna',
    `metodo_picking` varchar(20) NOT NULL DEFAULT 'libre',
    `peso_bruto` decimal(10,3),
    `peso_neto` decimal(10,3),
    `costo_promedio` decimal(12,4) DEFAULT 0,
    `ultimo_costo` decimal(12,4) DEFAULT 0,
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_material_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_mat_tenant` ON `intercambio_materiales` (`tenant_codigo`);
CREATE INDEX `idx_int_mat_estado` ON `intercambio_materiales` (`estado`);
CREATE INDEX `idx_int_mat_codigo` ON `intercambio_materiales` (`codigo`);

-- --- intercambio_rutas ---;
CREATE TABLE `intercambio_rutas` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `nombre_ruta` varchar(100) NOT NULL,
    `descripcion` text,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_ruta_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_rut_tenant` ON `intercambio_rutas` (`tenant_codigo`);
CREATE INDEX `idx_int_rut_estado` ON `intercambio_rutas` (`estado`);
CREATE INDEX `idx_int_rut_nombre` ON `intercambio_rutas` (`nombre_ruta`);

-- --- intercambio_transportes ---;
CREATE TABLE `intercambio_transportes` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `codigo` varchar(100) NOT NULL,
    `razonsocial` varchar(200) NOT NULL,
    `cuit` varchar(50),
    `telefono` varchar(50),
    `email` varchar(100),
    `muelle_codigo` varchar(50),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_transporte_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_tra_tenant` ON `intercambio_transportes` (`tenant_codigo`);
CREATE INDEX `idx_int_tra_estado` ON `intercambio_transportes` (`estado`);
CREATE INDEX `idx_int_tra_codigo` ON `intercambio_transportes` (`codigo`);

-- --- intercambio_transporte_rutas ---;
CREATE TABLE `intercambio_transporte_rutas` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `transporte_codigo` varchar(100) NOT NULL,
    `ruta_nombre` varchar(100) NOT NULL,
    `observaciones` text,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_trr_tenant` ON `intercambio_transporte_rutas` (`tenant_codigo`);
CREATE INDEX `idx_int_trr_estado` ON `intercambio_transporte_rutas` (`estado`);
CREATE INDEX `idx_int_trr_transporte` ON `intercambio_transporte_rutas` (`transporte_codigo`);
CREATE INDEX `idx_int_trr_ruta` ON `intercambio_transporte_rutas` (`ruta_nombre`);

-- --- intercambio_clientes ---;
CREATE TABLE `intercambio_clientes` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `codigo` varchar(100) NOT NULL,
    `razonsocial` varchar(200) NOT NULL,
    `cuit` varchar(50),
    `direccion` varchar(255),
    `localidad` varchar(100),
    `provincia` varchar(100),
    `telefono` varchar(50),
    `email` varchar(100),
    `contacto_nombre` varchar(100),
    `ruta_nombre` varchar(100),
    `transporte_codigo` varchar(100),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_cliente_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_cli_tenant` ON `intercambio_clientes` (`tenant_codigo`);
CREATE INDEX `idx_int_cli_estado` ON `intercambio_clientes` (`estado`);
CREATE INDEX `idx_int_cli_codigo` ON `intercambio_clientes` (`codigo`);

-- --- intercambio_pedidos ---;
CREATE TABLE `intercambio_pedidos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `nro_pedido` varchar(20) NOT NULL,
    `cliente_codigo` varchar(100) NOT NULL,
    `clase_nombre` varchar(100),
    `fecha_pedido` date NOT NULL,
    `ruta_nombre` varchar(100),
    `transporte_codigo` varchar(100),
    `direccion_entrega` varchar(255),
    `observaciones` text,
    `estado_pedido` varchar(50) NOT NULL DEFAULT 'Pendiente',
    `items_json` text,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_pedido_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_ped_tenant` ON `intercambio_pedidos` (`tenant_codigo`);
CREATE INDEX `idx_int_ped_estado` ON `intercambio_pedidos` (`estado`);
CREATE INDEX `idx_int_ped_nro` ON `intercambio_pedidos` (`nro_pedido`);

-- --- intercambio_proveedores ---;
CREATE TABLE `intercambio_proveedores` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `codigo` varchar(50) NOT NULL,
    `razonsocial` varchar(200) NOT NULL,
    `cuit` varchar(50),
    `direccion` varchar(500),
    `telefono` varchar(50),
    `email` varchar(100),
    `activo` TINYINT(1) NOT NULL DEFAULT TRUE,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_proveedor_wms` int,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_prov_tenant` ON `intercambio_proveedores` (`tenant_codigo`);
CREATE INDEX `idx_int_prov_estado` ON `intercambio_proveedores` (`estado`);
CREATE INDEX `idx_int_prov_codigo` ON `intercambio_proveedores` (`codigo`);

-- --- intercambio_material_proveedor ---;
CREATE TABLE `intercambio_material_proveedor` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `material_codigo` varchar(100) NOT NULL,
    `proveedor_codigo` varchar(50) NOT NULL,
    `codigo_referencia_prov` varchar(100),
    `es_habitual` TINYINT(1) NOT NULL DEFAULT FALSE,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_matprov_tenant` ON `intercambio_material_proveedor` (`tenant_codigo`);
CREATE INDEX `idx_int_matprov_estado` ON `intercambio_material_proveedor` (`estado`);
CREATE INDEX `idx_int_matprov_ref` ON `intercambio_material_proveedor` (`material_codigo`, `proveedor_codigo`);

-- --- intercambio_recepciones ---;
CREATE TABLE `intercambio_recepciones` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `proveedor_codigo` varchar(50) NOT NULL,
    `referencia_externa` varchar(50) NOT NULL,
    `ubicacion_recep_codigo` varchar(100),
    `ubicacion_destino_codigo` varchar(100),
    `observaciones` text,
    `items_json` text,
    `accion` varchar(20) NOT NULL DEFAULT 'alta',
    `estado` ENUM('pendiente','procesado','error') NOT NULL DEFAULT 'pendiente',
    `intentos` int NOT NULL DEFAULT 0,
    `error_mensaje` text,
    `id_recepcion_wms` int,
    `numero_recepcion_wms` varchar(30),
    `fecha_carga` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_procesado` datetime,
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_rec_tenant` ON `intercambio_recepciones` (`tenant_codigo`);
CREATE INDEX `idx_int_rec_estado` ON `intercambio_recepciones` (`estado`);
CREATE INDEX `idx_int_rec_ref` ON `intercambio_recepciones` (`proveedor_codigo`, `referencia_externa`);

-- --- intercambio_salida_recepciones ---;
CREATE TABLE `intercambio_salida_recepciones` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `id_recepcion_wms` int NOT NULL,
    `numero_recepcion` varchar(30) NOT NULL,
    `proveedor_codigo` varchar(50) NOT NULL,
    `referencia_externa` varchar(50),
    `fecha_cierre` datetime,
    `usuario_cierre` varchar(100),
    `items_json` text NOT NULL,
    `estado` ENUM('pendiente','leido') NOT NULL DEFAULT 'pendiente',
    `fecha_generado` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_leido` datetime,
    UNIQUE KEY `uk_int_sal_rec` (`tenant_codigo`, `id_recepcion_wms`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_sal_rec_estado` ON `intercambio_salida_recepciones` (`estado`);
CREATE INDEX `idx_int_sal_rec_ref` ON `intercambio_salida_recepciones` (`proveedor_codigo`, `referencia_externa`);

-- --- intercambio_salida_pedidos ---;
CREATE TABLE `intercambio_salida_pedidos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `id_pedido_wms` int NOT NULL,
    `nro_pedido` varchar(20) NOT NULL,
    `cliente_codigo` varchar(100) NOT NULL,
    `evento` ENUM('preparado','despachado','anulado') NOT NULL,
    `fecha_evento` datetime,
    `usuario` varchar(100),
    `items_json` text NOT NULL,
    `estado` ENUM('pendiente','leido') NOT NULL DEFAULT 'pendiente',
    `fecha_generado` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_leido` datetime,
    UNIQUE KEY `uk_int_sal_ped` (`tenant_codigo`, `id_pedido_wms`, `evento`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_sal_ped_estado` ON `intercambio_salida_pedidos` (`estado`);
CREATE INDEX `idx_int_sal_ped_nro` ON `intercambio_salida_pedidos` (`nro_pedido`);

-- --- intercambio_salida_stock ---;
CREATE TABLE `intercambio_salida_stock` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_codigo` varchar(20) NOT NULL,
    `id_movimiento_wms` bigint NOT NULL,
    `tipo` varchar(30) NOT NULL,
    `fecha_movimiento` datetime NOT NULL,
    `usuario` varchar(100),
    `material_codigo` varchar(100),
    `ubicacion_codigo` varchar(100),
    `contenedor` varchar(10),
    `lote` varchar(100),
    `tipo_stock` varchar(50),
    `cantidad` decimal(15,4) NOT NULL,
    `detalle` varchar(500),
    `estado` ENUM('pendiente','leido') NOT NULL DEFAULT 'pendiente',
    `fecha_generado` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `fecha_leido` datetime,
    UNIQUE KEY `uk_int_sal_stock` (`tenant_codigo`, `id_movimiento_wms`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_sal_stock_estado` ON `intercambio_salida_stock` (`estado`);
CREATE INDEX `idx_int_sal_stock_material` ON `intercambio_salida_stock` (`material_codigo`);

-- --- intercambio_log ---;
CREATE TABLE `intercambio_log` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `modulo` varchar(50) NOT NULL,
    `tenant_codigo` varchar(20),
    `resultado` varchar(20) NOT NULL DEFAULT 'ok',
    `registros_procesados` int NOT NULL DEFAULT 0,
    `registros_error` int NOT NULL DEFAULT 0,
    `detalle` text,
    `usuario` varchar(100),
    `fecha` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE INDEX `idx_int_log_modulo` ON `intercambio_log` (`modulo`);
CREATE INDEX `idx_int_log_fecha` ON `intercambio_log` (`fecha`);
CREATE INDEX `idx_int_log_tenant` ON `intercambio_log` (`tenant_codigo`);

-- --- Datos iniciales ---;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: mysql;
