-- engine: mysql
-- db: wms
-- Referencia externa de la recepción (remito, orden de compra o el número que use
-- el sistema de origen). Opcional. La app no deja repetirla para el mismo proveedor
-- entre recepciones no anuladas, y la API la usa para que reintentar un alta no
-- cree una recepción duplicada.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna / el índice ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_cabecera'
                  AND column_name = 'referencia_externa') = 0,
               'ALTER TABLE recepciones_cabecera ADD COLUMN referencia_externa varchar(50) NULL AFTER id_proveedor',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_cabecera'
                  AND index_name = 'idx_rec_referencia') = 0,
               'CREATE INDEX idx_rec_referencia ON recepciones_cabecera (id_proveedor, referencia_externa)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
