-- engine: mysql
-- db: wms
-- stock_movimientos.documento: documento que originó el movimiento. El despacho guarda
-- ahí el nro de pedido, y la salida de Intercambio informa con él los lotes y
-- contenedores despachados (evento "despachado"). Los despachos anteriores se completan
-- desde el detalle ("Salida por despacho del pedido <nro>"), solo al agregar la columna.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si la columna / el índice ya existen.

SET @agregar := (SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_schema = DATABASE() AND table_name = 'stock_movimientos'
                   AND column_name = 'documento') = 0;
SET @sql := IF(@agregar,
               'ALTER TABLE stock_movimientos ADD COLUMN documento VARCHAR(30) NULL AFTER detalle',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @sql := IF(@agregar,
               'UPDATE stock_movimientos SET documento = LEFT(SUBSTRING(detalle, 32), 30) WHERE accion = ''DESPACHO'' AND detalle LIKE ''Salida por despacho del pedido %''',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'stock_movimientos'
                  AND index_name = 'idx_stockmov_documento') = 0,
               'CREATE INDEX idx_stockmov_documento ON stock_movimientos (tenant_id, documento)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
