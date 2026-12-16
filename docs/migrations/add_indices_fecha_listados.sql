-- engine: mysql
-- db: wms
-- Índices por fecha para los listados que filtran Desde/Hasta en el servidor
-- (modules/filtro_fechas.py). Recepciones y pedidos ya tenían el suyo.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si los índices ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'omc'
                  AND index_name = 'idx_omc_fecha') = 0,
               'CREATE INDEX idx_omc_fecha ON omc (fecha_creacion)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_cabecera'
                  AND index_name = 'idx_inventarios_cab_fecha') = 0,
               'CREATE INDEX idx_inventarios_cab_fecha ON inventarios_cabecera (fecha_creacion)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
