-- engine: mysql
-- db: wms
-- Cada renglón de una recepción lleva el contenedor elegido por el usuario.
-- La cabecera mantiene su contenedor principal (legacy) y se usa para backfill.
-- La unicidad pasa a ser (recepcion, contenedor, material, lote, tipo_stock):
-- el mismo material puede recibirse en dos contenedores distintos.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna / el índice ya están como se espera.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_detalle'
                  AND column_name = 'id_contenedor') = 0,
               'ALTER TABLE recepciones_detalle ADD COLUMN id_contenedor varchar(10) NOT NULL DEFAULT '''' AFTER id_material',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

UPDATE recepciones_detalle d
JOIN recepciones_cabecera r ON r.id_recepcion = d.id_recepcion
SET d.id_contenedor = r.id_contenedor
WHERE d.id_contenedor = '' OR d.id_contenedor IS NULL;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_detalle'
                  AND index_name = 'uq_det_recep_mat_lote'
                  AND column_name = 'id_contenedor') = 0,
               'ALTER TABLE recepciones_detalle DROP INDEX uq_det_recep_mat_lote, ADD UNIQUE INDEX uq_det_recep_mat_lote (id_recepcion, id_contenedor, id_material, lote, tipo_stock)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_detalle'
                  AND index_name = 'idx_det_contenedor') = 0,
               'CREATE INDEX idx_det_contenedor ON recepciones_detalle (id_contenedor)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
