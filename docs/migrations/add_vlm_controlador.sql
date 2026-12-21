-- engine: mysql
-- db: wms
-- VLM fase 1 (modules/vlm_plc.py, vlm_controlador.py): el equipo se configura con el perfil DH Systems /
-- PLC Fatek por Modbus TCP (mapa de registros fijo), con bocas, estaciones por boca e indicador de
-- posicion; el controlador deja el estado leido en vlm_estado y ejecuta la cola vlm_comandos; cada
-- compartimento puede tener su LED (ubicaciones.indicador).
UPDATE vlm_equipos SET protocolo = 'manual' WHERE protocolo NOT IN ('manual', 'modbus_tcp');

ALTER TABLE vlm_equipos
    CHANGE COLUMN aberturas bocas INT NOT NULL DEFAULT 1,
    ADD COLUMN estaciones_boca1 VARCHAR(7) NULL AFTER bocas,
    ADD COLUMN estaciones_boca2 VARCHAR(7) NULL AFTER estaciones_boca1,
    ADD COLUMN indicador VARCHAR(10) NOT NULL DEFAULT 'led' AFTER estaciones_boca2,
    ADD COLUMN indicador_max INT NOT NULL DEFAULT 32 AFTER indicador,
    ADD COLUMN intervalo_ms INT NULL AFTER timeout_ms,
    DROP COLUMN puerto_serie,
    DROP COLUMN baudios,
    DROP COLUMN paridad,
    DROP COLUMN mapa_registros;

UPDATE vlm_equipos SET bocas = 2 WHERE bocas > 2;
UPDATE vlm_equipos SET estaciones_boca1 = '1' WHERE estaciones_boca1 IS NULL;
UPDATE vlm_equipos SET estaciones_boca2 = '2' WHERE bocas = 2 AND estaciones_boca2 IS NULL;

ALTER TABLE ubicaciones ADD COLUMN indicador INT NULL AFTER orden_picking;

CREATE TABLE IF NOT EXISTS vlm_estado (
    id_equipo INT NOT NULL,
    conectado TINYINT(1) NOT NULL DEFAULT 0,
    registros VARCHAR(255) NULL,
    bandejas VARCHAR(255) NULL,
    error VARCHAR(500) NULL,
    validacion_b1 DATETIME NULL,
    validacion_b2 DATETIME NULL,
    controlador VARCHAR(100) NULL,
    fecha_lectura DATETIME NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id_equipo),
    KEY idx_vlm_estado_tenant (tenant_id),
    CONSTRAINT fk_vlm_estado_id_equipo FOREIGN KEY (id_equipo)
        REFERENCES vlm_equipos (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vlm_comandos (
    id INT NOT NULL AUTO_INCREMENT,
    id_equipo INT NOT NULL,
    tipo VARCHAR(20) NOT NULL,
    boca INT NOT NULL DEFAULT 1,
    valor INT NULL,
    estado VARCHAR(12) NOT NULL DEFAULT 'pendiente',
    error VARCHAR(500) NULL,
    usuario VARCHAR(100) NULL,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_envio DATETIME NULL,
    fecha_fin DATETIME NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id),
    KEY idx_vlm_comandos_equipo_estado (id_equipo, estado),
    KEY idx_vlm_comandos_tenant (tenant_id),
    CONSTRAINT fk_vlm_comandos_id_equipo FOREIGN KEY (id_equipo)
        REFERENCES vlm_equipos (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
