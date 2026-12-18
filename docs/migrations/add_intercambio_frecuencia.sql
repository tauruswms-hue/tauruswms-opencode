-- engine: mysql
-- db: admin
-- Intercambio programado por empresa: tenants.intercambio_frecuencia_min (NULL = en
-- cada corrida de la tarea programada, 0 = solo manual, N = como mucho cada N minutos)
-- y tenants.intercambio_ultima_corrida (última corrida programada que la procesó).
-- Se configura en la ficha de la empresa del panel admin; ver procesar_intercambio.py.
-- Sin valor, todas las empresas siguen como hasta ahora.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las columnas ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'intercambio_frecuencia_min') = 0,
               'ALTER TABLE tenants ADD COLUMN intercambio_frecuencia_min INT NULL',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'intercambio_ultima_corrida') = 0,
               'ALTER TABLE tenants ADD COLUMN intercambio_ultima_corrida DATETIME NULL',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
