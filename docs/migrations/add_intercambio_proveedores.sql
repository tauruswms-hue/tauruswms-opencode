-- engine: mysql
-- db: intercambio
-- Proveedores y asignación material-proveedor por Intercambio: el sistema de gestión
-- carga los proveedores (upsert por código) y qué materiales se reciben de cada uno,
-- con el código del material en el proveedor y el habitual. Las recepciones
-- anunciadas dependen de ambos. Ver docs/integraciones/intercambio.html.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las tablas ya existen.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `intercambio_proveedores` (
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
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY `idx_int_prov_tenant` (`tenant_codigo`),
    KEY `idx_int_prov_estado` (`estado`),
    KEY `idx_int_prov_codigo` (`codigo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `intercambio_material_proveedor` (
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
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY `idx_int_matprov_tenant` (`tenant_codigo`),
    KEY `idx_int_matprov_estado` (`estado`),
    KEY `idx_int_matprov_ref` (`material_codigo`, `proveedor_codigo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
