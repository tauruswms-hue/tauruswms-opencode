-- engine: mysql
-- db: wms
-- VLM fase 3 (modules/vlm_picking.py): picking de pedidos desde un VLM / carrusel. Varios pedidos en
-- Trabajo, cada uno en un cajon (LED de destino); el stock de los compartimentos queda reservado
-- (StockSaliendo) hasta tomarlo. Con el PLC lo maneja el controlador (modules/vlm_operaciones.py).
CREATE TABLE IF NOT EXISTS vlm_pickings (
    id_picking INT NOT NULL AUTO_INCREMENT,
    numero VARCHAR(20) NOT NULL,
    equipo VARCHAR(20) NOT NULL,
    estado ENUM('Pendiente','Terminado','Anulado') NOT NULL DEFAULT 'Pendiente',
    usuario_creacion VARCHAR(100) NULL,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario_fin VARCHAR(100) NULL,
    fecha_fin DATETIME NULL,
    boca INT NULL,
    usuario_plc VARCHAR(100) NULL,
    id_detalle_en_curso INT NULL,
    estacion_en_curso INT NULL,
    aviso VARCHAR(500) NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id_picking),
    UNIQUE KEY uk_vlm_pickings_numero_tenant (numero, tenant_id),
    KEY idx_vlm_pickings_equipo_estado (equipo, estado),
    KEY idx_vlm_pickings_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vlm_pickings_pedidos (
    id INT NOT NULL AUTO_INCREMENT,
    id_picking INT NOT NULL,
    id_pedido INT NOT NULL,
    cajon INT NOT NULL,
    contenedor VARCHAR(10) NOT NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_vlm_pkp_cajon (id_picking, cajon),
    UNIQUE KEY uk_vlm_pkp_pedido (id_picking, id_pedido),
    KEY idx_vlm_pkp_pedido (id_pedido),
    CONSTRAINT fk_vlm_pickings_pedidos_id_picking FOREIGN KEY (id_picking)
        REFERENCES vlm_pickings (id_picking) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_pickings_pedidos_id_pedido FOREIGN KEY (id_pedido)
        REFERENCES pedidos_cabecera (id_pedido) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vlm_pickings_detalle (
    id INT NOT NULL AUTO_INCREMENT,
    id_picking INT NOT NULL,
    id_pedido INT NOT NULL,
    id_detalle_pedido INT NOT NULL,
    cajon INT NOT NULL,
    bandeja VARCHAR(20) NULL,
    id_ubicacion INT NOT NULL,
    id_material INT NOT NULL,
    lote VARCHAR(100) NOT NULL,
    tipo_stock VARCHAR(20) NOT NULL,
    id_contenedor VARCHAR(10) NOT NULL,
    contenedor_destino VARCHAR(10) NOT NULL,
    cantidad DECIMAL(15,4) NOT NULL,
    cantidad_tomada DECIMAL(15,4) NULL,
    estado ENUM('Pendiente','Tomado','Anulado') NOT NULL DEFAULT 'Pendiente',
    usuario VARCHAR(100) NULL,
    fecha DATETIME NULL,
    tenant_id INT NULL,
    PRIMARY KEY (id),
    KEY idx_vlm_pkd_picking (id_picking),
    KEY idx_vlm_pkd_pedido (id_pedido),
    KEY idx_vlm_pkd_tenant (tenant_id),
    CONSTRAINT fk_vlm_pickings_detalle_id_picking FOREIGN KEY (id_picking)
        REFERENCES vlm_pickings (id_picking) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_pickings_detalle_id_pedido FOREIGN KEY (id_pedido)
        REFERENCES pedidos_cabecera (id_pedido) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_pickings_detalle_id_ubicacion FOREIGN KEY (id_ubicacion)
        REFERENCES ubicaciones (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_vlm_pickings_detalle_id_material FOREIGN KEY (id_material)
        REFERENCES materiales (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
