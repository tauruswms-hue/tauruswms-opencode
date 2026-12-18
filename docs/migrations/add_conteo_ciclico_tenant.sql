-- engine: mysql
-- db: admin
-- Conteo cíclico: tenants.conteo_ciclico_dias (cada ubicación con stock se cuenta una
-- vez cada N días, de a una tanda diaria; NULL = apagado). Se edita en los parámetros de
-- la empresa del panel admin; lo usa conteo_ciclico.py. Va con add_inventarios_origen.sql
-- (base wms).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna ya existe.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'conteo_ciclico_dias') = 0,
               'ALTER TABLE tenants ADD COLUMN conteo_ciclico_dias INT NULL',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
