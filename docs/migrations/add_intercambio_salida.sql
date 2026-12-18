-- engine: mysql
-- db: intercambio
-- Intercambio de salida: el WMS publica lo que el sistema de gestión necesita para
-- facturar y reponer (recepciones cerradas, pedidos preparados / despachados /
-- anulados y ajustes de stock). El sistema de gestión lee las filas pendientes y
-- las marca estado = 'leido'. Ver docs/integraciones/intercambio.html.
-- Va junto con add_salida_wms.sql (base wms).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las tablas ya existen.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `intercambio_salida_recepciones` (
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
    UNIQUE KEY `uk_int_sal_rec` (`tenant_codigo`, `id_recepcion_wms`),
    KEY `idx_int_sal_rec_estado` (`estado`),
    KEY `idx_int_sal_rec_ref` (`proveedor_codigo`, `referencia_externa`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `intercambio_salida_pedidos` (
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
    UNIQUE KEY `uk_int_sal_ped` (`tenant_codigo`, `id_pedido_wms`, `evento`),
    KEY `idx_int_sal_ped_estado` (`estado`),
    KEY `idx_int_sal_ped_nro` (`nro_pedido`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `intercambio_salida_stock` (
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
    UNIQUE KEY `uk_int_sal_stock` (`tenant_codigo`, `id_movimiento_wms`),
    KEY `idx_int_sal_stock_estado` (`estado`),
    KEY `idx_int_sal_stock_material` (`material_codigo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
