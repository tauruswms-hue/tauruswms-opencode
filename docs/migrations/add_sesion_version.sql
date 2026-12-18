-- engine: mysql
-- db: admin
-- Cerrar sesiones desde el panel admin: usuarios.sesion_version y
-- tenants.sesion_version. El panel sube la del usuario (o la de la empresa, para
-- todos sus usuarios) y el WMS corta en el próximo clic las sesiones abiertas
-- con la versión anterior. Cambiar la contraseña desde el panel también la sube.
-- La DDL multi-engine ya se regeneró; esta migración cubre instalaciones MySQL
-- existentes y no hace nada si las columnas ya existen.

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'usuarios'
                  AND column_name = 'sesion_version') = 0,
               'ALTER TABLE usuarios ADD COLUMN sesion_version INT NOT NULL DEFAULT 0',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := IF((SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = 'tenants'
                  AND column_name = 'sesion_version') = 0,
               'ALTER TABLE tenants ADD COLUMN sesion_version INT NOT NULL DEFAULT 0',
               'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
