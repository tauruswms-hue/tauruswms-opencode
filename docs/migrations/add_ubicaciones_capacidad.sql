-- engine: mysql
-- db: wms
-- Capacidad de ubicaciones: ubicaciones.peso_maximo (kg) y ubicaciones.volumen_maximo (m³),
-- además de capacidad_maxima (unidades). 0 = sin límite, así las existentes no cambian.
-- Crear o modificar una OMC controla que el destino no los supere (modules/capacidad.py).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las columnas ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'ubicaciones'
                  AND column_name = 'peso_maximo') = 0,
               'ALTER TABLE ubicaciones ADD COLUMN peso_maximo DECIMAL(12,3) NOT NULL DEFAULT 0 AFTER capacidad_maxima',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'ubicaciones'
                  AND column_name = 'volumen_maximo') = 0,
               'ALTER TABLE ubicaciones ADD COLUMN volumen_maximo DECIMAL(12,3) NOT NULL DEFAULT 0 AFTER peso_maximo',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
