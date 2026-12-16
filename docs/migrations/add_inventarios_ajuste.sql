-- engine: mysql
-- db: wms
-- Ajuste de stock desde un inventario cerrado.
--   inventarios_cabecera: estado 'Ajustado' (Abierto -> Cerrado -> Ajustado) y
--     fecha / usuario del ajuste.
--   inventarios_detalle: cantidad aplicada al stock (NULL = la línea no se
--     ajustó) y el resultado de cada línea (ajustada, sin diferencia, no contada,
--     el stock cambió desde que se creó el inventario...).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si ya está aplicada.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_cabecera' AND column_name = 'estado'
                  AND BINARY column_type <> 'enum(''Abierto'',''Cerrado'',''Ajustado'',''Anulado'')') > 0,
               'ALTER TABLE inventarios_cabecera MODIFY COLUMN estado ENUM(''Abierto'',''Cerrado'',''Ajustado'',''Anulado'') NULL DEFAULT ''Abierto''',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_cabecera'
                  AND column_name = 'fecha_ajuste') = 0,
               'ALTER TABLE inventarios_cabecera ADD COLUMN fecha_ajuste datetime NULL AFTER usuario_anulacion',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_cabecera'
                  AND column_name = 'usuario_ajuste') = 0,
               'ALTER TABLE inventarios_cabecera ADD COLUMN usuario_ajuste varchar(100) NULL AFTER fecha_ajuste',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_detalle'
                  AND column_name = 'ajuste') = 0,
               'ALTER TABLE inventarios_detalle ADD COLUMN ajuste decimal(15,3) NULL AFTER usuario_conteo',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'inventarios_detalle'
                  AND column_name = 'resultado_ajuste') = 0,
               'ALTER TABLE inventarios_detalle ADD COLUMN resultado_ajuste varchar(200) NULL AFTER ajuste',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
