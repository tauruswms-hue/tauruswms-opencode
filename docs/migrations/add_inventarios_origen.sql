-- engine: mysql
-- db: wms
-- inventarios_cabecera.origen: 'manual' (los de siempre) o 'ciclico' (conteo cíclico
-- programado, modules/conteo_ciclico.py). Los inventarios existentes quedan 'manual'.
-- Va con add_conteo_ciclico_tenant.sql (base admin).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna ya existe.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_cabecera'
                  AND column_name = 'origen') = 0,
               'ALTER TABLE inventarios_cabecera ADD COLUMN origen VARCHAR(20) NOT NULL DEFAULT ''manual'' AFTER usuario_ajuste',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
