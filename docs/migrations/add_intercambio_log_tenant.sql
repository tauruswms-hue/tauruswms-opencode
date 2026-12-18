-- engine: mysql
-- db: intercambio
-- Empresa de cada ejecución del historial de Intercambio: la pantalla del WMS
-- muestra a cada empresa solo sus ejecuciones (antes veía las de todas, con sus
-- referencias y mensajes de error). Las filas anteriores quedan sin empresa y
-- solo se ven desde el panel admin.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna / el índice ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'intercambio_log'
                  AND column_name = 'tenant_codigo') = 0,
               'ALTER TABLE intercambio_log ADD COLUMN tenant_codigo varchar(20) NULL AFTER modulo',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'intercambio_log'
                  AND index_name = 'idx_int_log_tenant') = 0,
               'CREATE INDEX idx_int_log_tenant ON intercambio_log (tenant_codigo)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
