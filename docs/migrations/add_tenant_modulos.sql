-- engine: mysql
-- db: admin
-- Módulos opcionales por empresa (Intercambio, API, App móvil, Reportes), que el
-- panel admin habilita o deshabilita en la ficha de cada empresa. Sin fila el
-- módulo está habilitado: las empresas existentes siguen con todo.
-- Ver modules/modulos_empresa.py y docs/administracion.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la tabla ya existe.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `tenant_modulos` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `tenant_id` int NOT NULL,
    `modulo` varchar(30) NOT NULL,
    `habilitado` TINYINT(1) NOT NULL DEFAULT TRUE,
    `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_tenant_modulo` (`tenant_id`, `modulo`),
    CONSTRAINT `fk_tenant_modulos_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
