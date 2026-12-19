-- engine: mysql
-- db: wms
-- Guardado en VLM / carrusel al cerrar una recepción (modules/vlm.py): la cabecera con el equipo y un
-- renglón por material y contenedor, asignado a un compartimento (ubicación) del equipo.
CREATE TABLE IF NOT EXISTS vlm_guardados (
    id_guardado INT NOT NULL AUTO_INCREMENT,
    numero VARCHAR(20) NOT NULL,
    equipo VARCHAR(20) NOT NULL,
    id_recepcion INT NULL,
    estado ENUM('Pendiente','Confirmado') NOT NULL DEFAULT 'Pendiente',
    usuario_creacion VARCHAR(100) NULL,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario_confirmacion VARCHAR(100) NULL,
    fecha_confirmacion DATETIME NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id_guardado),
    UNIQUE KEY uk_vlm_guardados_numero_tenant (numero, tenant_id),
    KEY idx_vlm_guardados_recepcion (id_recepcion),
    KEY idx_vlm_guardados_tenant (tenant_id),
    CONSTRAINT fk_vlm_guardados_id_recepcion FOREIGN KEY (id_recepcion)
        REFERENCES recepciones_cabecera (id_recepcion) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vlm_guardados_detalle (
    id INT NOT NULL AUTO_INCREMENT,
    id_guardado INT NOT NULL,
    bandeja VARCHAR(20) NULL,
    id_ubicacion INT NOT NULL,
    id_material INT NOT NULL,
    lote VARCHAR(100) NOT NULL,
    tipo_stock VARCHAR(20) NOT NULL,
    fecha_vencimiento DATE NULL,
    cantidad DECIMAL(15,4) NOT NULL,
    id_contenedor_origen VARCHAR(10) NOT NULL,
    id_contenedor_destino VARCHAR(10) NULL,
    modo VARCHAR(10) NULL,
    estado ENUM('Pendiente','Guardado') NOT NULL DEFAULT 'Pendiente',
    usuario_guardado VARCHAR(100) NULL,
    fecha_guardado DATETIME NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id),
    KEY idx_vlm_det_guardado (id_guardado),
    KEY idx_vlm_det_tenant (tenant_id),
    CONSTRAINT fk_vlm_guardados_detalle_id_guardado FOREIGN KEY (id_guardado)
        REFERENCES vlm_guardados (id_guardado) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_guardados_detalle_id_ubicacion FOREIGN KEY (id_ubicacion)
        REFERENCES ubicaciones (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_guardados_detalle_id_material FOREIGN KEY (id_material)
        REFERENCES materiales (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
