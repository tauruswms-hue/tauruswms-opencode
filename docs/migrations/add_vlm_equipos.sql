-- engine: mysql
-- db: wms
-- Configuración de cada VLM / carrusel (Almacén > VLM / Carruseles, modules/vlm_equipos.py): nombre,
-- tipo, marca, aberturas, conexión con el PLC (Modbus TCP / RTU) y mapa de registros.
CREATE TABLE IF NOT EXISTS vlm_equipos (
    id INT NOT NULL AUTO_INCREMENT,
    codigo VARCHAR(12) NOT NULL,
    nombre VARCHAR(100) NOT NULL,
    tipo VARCHAR(20) NOT NULL DEFAULT 'VLM',
    marca VARCHAR(60) NULL,
    modelo VARCHAR(60) NULL,
    aberturas INT NOT NULL DEFAULT 1,
    protocolo VARCHAR(20) NOT NULL DEFAULT 'manual',
    host VARCHAR(100) NULL,
    puerto INT NULL,
    unit_id INT NULL,
    puerto_serie VARCHAR(30) NULL,
    baudios INT NULL,
    paridad VARCHAR(1) NULL,
    timeout_ms INT NULL,
    mapa_registros TEXT NULL,
    observaciones VARCHAR(500) NULL,
    activo TINYINT(1) NOT NULL DEFAULT 1,
    fecha_alta DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tenant_id INT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_vlm_equipos_codigo_tenant (codigo, tenant_id),
    KEY idx_vlm_equipos_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
