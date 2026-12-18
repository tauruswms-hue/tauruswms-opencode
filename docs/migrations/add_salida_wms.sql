-- engine: mysql
-- db: wms
-- Intercambio de salida: marcas de lo ya publicado hacia taurus_intercambio.
--   recepciones_cabecera.salida_publicada  recepción cerrada ya copiada
--   pedidos_cabecera.salida_estado         último estado del pedido ya copiado
--   stock_movimientos.salida_publicada     ajuste de stock ya copiado
-- La salida empieza a partir de esta migración: lo que ya estaba cerrado, preparado,
-- despachado, anulado o ajustado se marca como publicado (solo cuando la columna se
-- agrega acá), así el primer proceso no vuelca todo el historial.
-- Va junto con add_intercambio_salida.sql (base intercambio).
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las columnas / índices ya existen.

-- recepciones_cabecera.salida_publicada
SET @agregar := (SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_schema = DATABASE() AND table_name = 'recepciones_cabecera'
                   AND column_name = 'salida_publicada') = 0;
SET @sql := IF(@agregar,
               'ALTER TABLE recepciones_cabecera ADD COLUMN salida_publicada TINYINT(1) NOT NULL DEFAULT FALSE AFTER tenant_id',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @sql := IF(@agregar,
               'UPDATE recepciones_cabecera SET salida_publicada = TRUE WHERE estado IN (''Cerrada'', ''Confirmada'')',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'recepciones_cabecera'
                  AND index_name = 'idx_rec_salida') = 0,
               'CREATE INDEX idx_rec_salida ON recepciones_cabecera (estado, salida_publicada)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- pedidos_cabecera.salida_estado
SET @agregar := (SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_schema = DATABASE() AND table_name = 'pedidos_cabecera'
                   AND column_name = 'salida_estado') = 0;
SET @sql := IF(@agregar,
               'ALTER TABLE pedidos_cabecera ADD COLUMN salida_estado varchar(20) NULL AFTER tenant_id',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @sql := IF(@agregar,
               'UPDATE pedidos_cabecera SET salida_estado = estado WHERE estado IN (''Preparado'', ''Despachado'', ''Anulado'')',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- stock_movimientos.salida_publicada
SET @agregar := (SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_schema = DATABASE() AND table_name = 'stock_movimientos'
                   AND column_name = 'salida_publicada') = 0;
SET @sql := IF(@agregar,
               'ALTER TABLE stock_movimientos ADD COLUMN salida_publicada TINYINT(1) NOT NULL DEFAULT FALSE',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @sql := IF(@agregar,
               'UPDATE stock_movimientos SET salida_publicada = TRUE WHERE accion IN (''AJUSTE'', ''AJUSTE_INVENTARIO'', ''IMPORTACION'')',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'stock_movimientos'
                  AND index_name = 'idx_stockmov_salida') = 0,
               'CREATE INDEX idx_stockmov_salida ON stock_movimientos (accion, salida_publicada)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
