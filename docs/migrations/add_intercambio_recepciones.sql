-- engine: mysql
-- db: intercambio
-- Recepciones por Intercambio: el sistema de gestión anuncia los remitos u órdenes de
-- compra a recibir (cabecera + items_json), con la misma clave que la API
-- (proveedor_codigo + referencia_externa). Ver docs/integraciones/intercambio.html.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la tabla ya existe.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `intercambio_recepciones` (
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
    `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY `idx_int_rec_tenant` (`tenant_codigo`),
    KEY `idx_int_rec_estado` (`estado`),
    KEY `idx_int_rec_ref` (`proveedor_codigo`, `referencia_externa`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
