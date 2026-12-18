-- SQL Server schema for taurus_intercambio;

-- TAURUS WMS - Schema para taurus_intercambio (interfaces con sistemas externos);
-- Engine: sqlserver;
-- Generado por modules/schema_generator.py;

IF EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_intercambio');
DROP DATABASE [taurus_intercambio];
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_intercambio');
CREATE DATABASE [taurus_intercambio];
USE [taurus_intercambio];


-- --- intercambio_materiales ---;
CREATE TABLE [intercambio_materiales] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [codigo] NVARCHAR(100) NOT NULL,
    [codigo_barras] NVARCHAR(100),
    [nombre] NVARCHAR(255) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [categoria_codigo] NVARCHAR(50),
    [stock_minimo] decimal(12,3) DEFAULT 0,
    [stock_maximo] decimal(12,3) DEFAULT 0,
    [unidad_medida_codigo] NVARCHAR(50),
    [trazabilidad] NVARCHAR(50) NOT NULL DEFAULT 'ninguna',
    [metodo_picking] NVARCHAR(20) NOT NULL DEFAULT 'libre',
    [peso_bruto] decimal(10,3),
    [peso_neto] decimal(10,3),
    [costo_promedio] decimal(12,4) DEFAULT 0,
    [ultimo_costo] decimal(12,4) DEFAULT 0,
    [activo] BIT NOT NULL DEFAULT 1,
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_material_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_mat_tenant] ON [intercambio_materiales] ([tenant_codigo]);
CREATE INDEX [idx_int_mat_estado] ON [intercambio_materiales] ([estado]);
CREATE INDEX [idx_int_mat_codigo] ON [intercambio_materiales] ([codigo]);

-- --- intercambio_rutas ---;
CREATE TABLE [intercambio_rutas] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [nombre_ruta] NVARCHAR(100) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_ruta_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_rut_tenant] ON [intercambio_rutas] ([tenant_codigo]);
CREATE INDEX [idx_int_rut_estado] ON [intercambio_rutas] ([estado]);
CREATE INDEX [idx_int_rut_nombre] ON [intercambio_rutas] ([nombre_ruta]);

-- --- intercambio_transportes ---;
CREATE TABLE [intercambio_transportes] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [codigo] NVARCHAR(100) NOT NULL,
    [razonsocial] NVARCHAR(200) NOT NULL,
    [cuit] NVARCHAR(50),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [muelle_codigo] NVARCHAR(50),
    [activo] BIT NOT NULL DEFAULT 1,
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_transporte_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_tra_tenant] ON [intercambio_transportes] ([tenant_codigo]);
CREATE INDEX [idx_int_tra_estado] ON [intercambio_transportes] ([estado]);
CREATE INDEX [idx_int_tra_codigo] ON [intercambio_transportes] ([codigo]);

-- --- intercambio_transporte_rutas ---;
CREATE TABLE [intercambio_transporte_rutas] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [transporte_codigo] NVARCHAR(100) NOT NULL,
    [ruta_nombre] NVARCHAR(100) NOT NULL,
    [observaciones] NVARCHAR(MAX),
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_trr_tenant] ON [intercambio_transporte_rutas] ([tenant_codigo]);
CREATE INDEX [idx_int_trr_estado] ON [intercambio_transporte_rutas] ([estado]);
CREATE INDEX [idx_int_trr_transporte] ON [intercambio_transporte_rutas] ([transporte_codigo]);
CREATE INDEX [idx_int_trr_ruta] ON [intercambio_transporte_rutas] ([ruta_nombre]);

-- --- intercambio_clientes ---;
CREATE TABLE [intercambio_clientes] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [codigo] NVARCHAR(100) NOT NULL,
    [razonsocial] NVARCHAR(200) NOT NULL,
    [cuit] NVARCHAR(50),
    [direccion] NVARCHAR(255),
    [localidad] NVARCHAR(100),
    [provincia] NVARCHAR(100),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [contacto_nombre] NVARCHAR(100),
    [ruta_nombre] NVARCHAR(100),
    [transporte_codigo] NVARCHAR(100),
    [activo] BIT NOT NULL DEFAULT 1,
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_cliente_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_cli_tenant] ON [intercambio_clientes] ([tenant_codigo]);
CREATE INDEX [idx_int_cli_estado] ON [intercambio_clientes] ([estado]);
CREATE INDEX [idx_int_cli_codigo] ON [intercambio_clientes] ([codigo]);

-- --- intercambio_pedidos ---;
CREATE TABLE [intercambio_pedidos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [nro_pedido] NVARCHAR(20) NOT NULL,
    [cliente_codigo] NVARCHAR(100) NOT NULL,
    [clase_nombre] NVARCHAR(100),
    [fecha_pedido] DATE NOT NULL,
    [ruta_nombre] NVARCHAR(100),
    [transporte_codigo] NVARCHAR(100),
    [direccion_entrega] NVARCHAR(255),
    [observaciones] NVARCHAR(MAX),
    [estado_pedido] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [items_json] NVARCHAR(MAX),
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_pedido_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_ped_tenant] ON [intercambio_pedidos] ([tenant_codigo]);
CREATE INDEX [idx_int_ped_estado] ON [intercambio_pedidos] ([estado]);
CREATE INDEX [idx_int_ped_nro] ON [intercambio_pedidos] ([nro_pedido]);

-- --- intercambio_proveedores ---;
CREATE TABLE [intercambio_proveedores] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [codigo] NVARCHAR(50) NOT NULL,
    [razonsocial] NVARCHAR(200) NOT NULL,
    [cuit] NVARCHAR(50),
    [direccion] NVARCHAR(500),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [activo] BIT NOT NULL DEFAULT 1,
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_proveedor_wms] INT,
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_prov_tenant] ON [intercambio_proveedores] ([tenant_codigo]);
CREATE INDEX [idx_int_prov_estado] ON [intercambio_proveedores] ([estado]);
CREATE INDEX [idx_int_prov_codigo] ON [intercambio_proveedores] ([codigo]);

-- --- intercambio_material_proveedor ---;
CREATE TABLE [intercambio_material_proveedor] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [material_codigo] NVARCHAR(100) NOT NULL,
    [proveedor_codigo] NVARCHAR(50) NOT NULL,
    [codigo_referencia_prov] NVARCHAR(100),
    [es_habitual] BIT NOT NULL DEFAULT 0,
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_matprov_tenant] ON [intercambio_material_proveedor] ([tenant_codigo]);
CREATE INDEX [idx_int_matprov_estado] ON [intercambio_material_proveedor] ([estado]);
CREATE INDEX [idx_int_matprov_ref] ON [intercambio_material_proveedor] ([material_codigo], [proveedor_codigo]);

-- --- intercambio_recepciones ---;
CREATE TABLE [intercambio_recepciones] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [proveedor_codigo] NVARCHAR(50) NOT NULL,
    [referencia_externa] NVARCHAR(50) NOT NULL,
    [ubicacion_recep_codigo] NVARCHAR(100),
    [ubicacion_destino_codigo] NVARCHAR(100),
    [observaciones] NVARCHAR(MAX),
    [items_json] NVARCHAR(MAX),
    [accion] NVARCHAR(20) NOT NULL DEFAULT 'alta',
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [intentos] INT NOT NULL DEFAULT 0,
    [error_mensaje] NVARCHAR(MAX),
    [id_recepcion_wms] INT,
    [numero_recepcion_wms] NVARCHAR(30),
    [fecha_carga] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_procesado] DATETIME2,
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_rec_tenant] ON [intercambio_recepciones] ([tenant_codigo]);
CREATE INDEX [idx_int_rec_estado] ON [intercambio_recepciones] ([estado]);
CREATE INDEX [idx_int_rec_ref] ON [intercambio_recepciones] ([proveedor_codigo], [referencia_externa]);

-- --- intercambio_salida_recepciones ---;
CREATE TABLE [intercambio_salida_recepciones] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [id_recepcion_wms] INT NOT NULL,
    [numero_recepcion] NVARCHAR(30) NOT NULL,
    [proveedor_codigo] NVARCHAR(50) NOT NULL,
    [referencia_externa] NVARCHAR(50),
    [fecha_cierre] DATETIME2,
    [usuario_cierre] NVARCHAR(100),
    [items_json] NVARCHAR(MAX) NOT NULL,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [fecha_generado] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_leido] DATETIME2
);
CREATE UNIQUE INDEX [uk_int_sal_rec] ON [intercambio_salida_recepciones] ([tenant_codigo], [id_recepcion_wms]);
CREATE INDEX [idx_int_sal_rec_estado] ON [intercambio_salida_recepciones] ([estado]);
CREATE INDEX [idx_int_sal_rec_ref] ON [intercambio_salida_recepciones] ([proveedor_codigo], [referencia_externa]);

-- --- intercambio_salida_pedidos ---;
CREATE TABLE [intercambio_salida_pedidos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [id_pedido_wms] INT NOT NULL,
    [nro_pedido] NVARCHAR(20) NOT NULL,
    [cliente_codigo] NVARCHAR(100) NOT NULL,
    [evento] NVARCHAR(50) NOT NULL,
    [fecha_evento] DATETIME2,
    [usuario] NVARCHAR(100),
    [items_json] NVARCHAR(MAX) NOT NULL,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [fecha_generado] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_leido] DATETIME2
);
CREATE UNIQUE INDEX [uk_int_sal_ped] ON [intercambio_salida_pedidos] ([tenant_codigo], [id_pedido_wms], [evento]);
CREATE INDEX [idx_int_sal_ped_estado] ON [intercambio_salida_pedidos] ([estado]);
CREATE INDEX [idx_int_sal_ped_nro] ON [intercambio_salida_pedidos] ([nro_pedido]);

-- --- intercambio_salida_stock ---;
CREATE TABLE [intercambio_salida_stock] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_codigo] NVARCHAR(20) NOT NULL,
    [id_movimiento_wms] BIGINT NOT NULL,
    [tipo] NVARCHAR(30) NOT NULL,
    [fecha_movimiento] DATETIME2 NOT NULL,
    [usuario] NVARCHAR(100),
    [material_codigo] NVARCHAR(100),
    [ubicacion_codigo] NVARCHAR(100),
    [contenedor] NVARCHAR(10),
    [lote] NVARCHAR(100),
    [tipo_stock] NVARCHAR(50),
    [cantidad] decimal(15,4) NOT NULL,
    [detalle] NVARCHAR(500),
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'pendiente',
    [fecha_generado] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_leido] DATETIME2
);
CREATE UNIQUE INDEX [uk_int_sal_stock] ON [intercambio_salida_stock] ([tenant_codigo], [id_movimiento_wms]);
CREATE INDEX [idx_int_sal_stock_estado] ON [intercambio_salida_stock] ([estado]);
CREATE INDEX [idx_int_sal_stock_material] ON [intercambio_salida_stock] ([material_codigo]);

-- --- intercambio_log ---;
CREATE TABLE [intercambio_log] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [modulo] NVARCHAR(50) NOT NULL,
    [tenant_codigo] NVARCHAR(20),
    [resultado] NVARCHAR(20) NOT NULL DEFAULT 'ok',
    [registros_procesados] INT NOT NULL DEFAULT 0,
    [registros_error] INT NOT NULL DEFAULT 0,
    [detalle] NVARCHAR(MAX),
    [usuario] NVARCHAR(100),
    [fecha] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_int_log_modulo] ON [intercambio_log] ([modulo]);
CREATE INDEX [idx_int_log_fecha] ON [intercambio_log] ([fecha]);
CREATE INDEX [idx_int_log_tenant] ON [intercambio_log] ([tenant_codigo]);

-- --- Datos iniciales ---;


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlserver;
