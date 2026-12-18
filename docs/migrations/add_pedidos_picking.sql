-- engine: mysql
-- db: wms
-- Picking registrado sobre un pedido en Trabajo (G2): qué se tomó de qué contenedor y a qué
-- contenedor de salida del muelle fue. Lo carga /pedidos/preparacion/<id> (modules/preparacion.py)
-- y el despacho saca del muelle esos contenedores, además de los que dejaron las OMC del pedido.
CREATE TABLE IF NOT EXISTS `pedidos_picking` (
    `id` int AUTO_INCREMENT PRIMARY KEY,
    `id_pedido` int NOT NULL,
    `id_material` int NOT NULL,
    `lote` varchar(100),
    `tipo_stock` varchar(20) NOT NULL DEFAULT 'Libre Venta',
    `cantidad` decimal(15,4) NOT NULL DEFAULT 0,
    `id_ubicacion_origen` int NOT NULL,
    `contenedor_origen` varchar(10) NOT NULL,
    `id_ubicacion_destino` int NOT NULL,
    `contenedor_destino` varchar(10) NOT NULL,
    `usuario` varchar(100),
    `fecha` datetime NOT NULL,
    `tenant_id` int,
    `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `fk_pedidos_picking_id_pedido` FOREIGN KEY (`id_pedido`) REFERENCES `pedidos_cabecera` (`id_pedido`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_pedidos_picking_id_material` FOREIGN KEY (`id_material`) REFERENCES `materiales` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX `idx_ppk_pedido` (`id_pedido`),
    INDEX `idx_ppk_contenedor` (`contenedor_destino`),
    INDEX `idx_ppk_tenant` (`tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
