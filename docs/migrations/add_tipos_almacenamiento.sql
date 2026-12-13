-- engine: mysql
-- db: wms
-- Tipo de almacenamiento: estructura física de la ubicación (rack, mezzanine,
-- VLM, carrusel, piso...) como catálogo por tenant, descriptivo y separado del
-- tipo de ubicación (que define el uso: recepción, muelle o almacenamiento).
-- La DDL multi-engine ya se regeneró (schema_generator, WMS_TABLES); esta
-- migración cubre las instalaciones MySQL existentes. Se puede correr más de
-- una vez: la tabla usa IF NOT EXISTS y la columna se agrega solo si falta.
CREATE TABLE IF NOT EXISTS tipos_almacenamiento (
  id           INT           NOT NULL AUTO_INCREMENT,
  codigo       VARCHAR(20)   NOT NULL,
  nombre       VARCHAR(100)  NOT NULL,
  descripcion  VARCHAR(200)  NULL,
  automatizado TINYINT(1)    NOT NULL DEFAULT 0,
  activo       TINYINT(1)    NOT NULL DEFAULT 1,
  tenant_id    INT           NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_tipos_almac_codigo_tenant (codigo, tenant_id),
  KEY idx_tipos_almac_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'ubicaciones'
                  AND column_name = 'id_tipo_almacenamiento') = 0,
               'ALTER TABLE ubicaciones ADD COLUMN id_tipo_almacenamiento INT NULL AFTER tipoubicacion',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE() AND table_name = 'ubicaciones'
                  AND index_name = 'idx_ubi_tipo_almac') = 0,
               'CREATE INDEX idx_ubi_tipo_almac ON ubicaciones (id_tipo_almacenamiento)',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.table_constraints
                WHERE table_schema = DATABASE() AND table_name = 'ubicaciones'
                  AND constraint_name = 'fk_ubicaciones_id_tipo_almacenamiento') = 0,
               'ALTER TABLE ubicaciones ADD CONSTRAINT fk_ubicaciones_id_tipo_almacenamiento FOREIGN KEY (id_tipo_almacenamiento) REFERENCES tipos_almacenamiento (id) ON DELETE SET NULL ON UPDATE CASCADE',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
