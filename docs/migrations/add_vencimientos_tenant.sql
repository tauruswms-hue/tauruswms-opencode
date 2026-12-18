-- engine: mysql
-- db: admin
-- Vencimientos por empresa: tenants.dias_aviso_vencimiento (anticipación del aviso de
-- lotes próximos a vencer, 30 por defecto) y tenants.bloquear_vencidos (la tarea
-- bloquear_vencidos.py pasa a Bloqueado el stock vencido; encendido por defecto).
-- Se editan en los parámetros de la empresa del panel admin; ver modules/vencimientos.py.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las columnas ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'dias_aviso_vencimiento') = 0,
               'ALTER TABLE tenants ADD COLUMN dias_aviso_vencimiento INT NOT NULL DEFAULT 30',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'bloquear_vencidos') = 0,
               'ALTER TABLE tenants ADD COLUMN bloquear_vencidos TINYINT(1) NOT NULL DEFAULT TRUE',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
