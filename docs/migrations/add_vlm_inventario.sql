-- engine: mysql
-- db: wms
-- VLM fase 4 (modules/vlm_consultas.py): inventario de los compartimentos de un VLM / carrusel, que el
-- PLC puede recorrer bandeja por bandeja (modules/vlm_operaciones.py; Validar = el conteo coincide).
CREATE TABLE IF NOT EXISTS vlm_inventarios (
    id_vlm_inventario INT NOT NULL AUTO_INCREMENT,
    id_inventario INT NOT NULL,
    numero VARCHAR(20) NOT NULL,
    equipo VARCHAR(20) NOT NULL,
    estado ENUM('Pendiente','Terminado') NOT NULL DEFAULT 'Pendiente',
    usuario_creacion VARCHAR(100) NULL,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    boca INT NULL,
    usuario_plc VARCHAR(100) NULL,
    id_detalle_en_curso INT NULL,
    estacion_en_curso INT NULL,
    aviso VARCHAR(500) NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id_vlm_inventario),
    UNIQUE KEY uk_vlm_inventarios_inventario (id_inventario),
    KEY idx_vlm_inventarios_equipo_estado (equipo, estado),
    KEY idx_vlm_inventarios_tenant (tenant_id),
    CONSTRAINT fk_vlm_inventarios_id_inventario FOREIGN KEY (id_inventario)
        REFERENCES inventarios_cabecera (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
