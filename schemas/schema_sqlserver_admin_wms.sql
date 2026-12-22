-- SQL Server schema for taurus_admin;

-- TAURUS WMS - Schema para taurus_admin;
-- Engine: sqlserver;
-- Generado por modules/schema_generator.py;

IF EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_admin');
DROP DATABASE [taurus_admin];
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_admin');
CREATE DATABASE [taurus_admin];
USE [taurus_admin];


-- --- admin_usuarios ---;
CREATE TABLE [admin_usuarios] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [username] NVARCHAR(50) NOT NULL UNIQUE,
    [password_hash] NVARCHAR(255) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [email] NVARCHAR(100),
    [rol] NVARCHAR(50) DEFAULT 'ADMIN',
    [activo] BIT DEFAULT 1,
    [ultimo_acceso] DATETIME2,
    [created_at] DATETIME2 DEFAULT GETDATE(),
    [updated_at] DATETIME2 DEFAULT GETDATE()
);
CREATE INDEX [idx_username] ON [admin_usuarios] ([username]);
CREATE INDEX [idx_rol] ON [admin_usuarios] ([rol]);

-- --- roles ---;
CREATE TABLE [roles] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [nombre] NVARCHAR(50) NOT NULL,
    [descripcion] NVARCHAR(255),
    [activo] BIT DEFAULT 1,
    [created_at] DATETIME2 DEFAULT GETDATE(),
    [updated_at] DATETIME2 DEFAULT GETDATE()
);
CREATE UNIQUE INDEX [uk_rol_nombre] ON [roles] ([nombre]);
CREATE INDEX [idx_roles_activo] ON [roles] ([activo]);

-- --- tenants ---;
CREATE TABLE [tenants] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(20) NOT NULL UNIQUE,
    [nombre] NVARCHAR(100) NOT NULL,
    [razon_social] NVARCHAR(200),
    [cuit] NVARCHAR(50),
    [direccion] NVARCHAR(255),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [activo] BIT DEFAULT 1,
    [created_at] DATETIME2 DEFAULT GETDATE(),
    [updated_at] DATETIME2 DEFAULT GETDATE(),
    [nombredelalmacen] NVARCHAR(200),
    [metodosdepicking] NVARCHAR(MAX),
    [metodo_picking_default] NVARCHAR(20) NOT NULL DEFAULT 'libre',
    [bajostock] decimal(12,3) DEFAULT 0,
    [dias_filtro_fechas] INT DEFAULT 30,
    [contexto] NVARCHAR(MAX),
    [prompt] NVARCHAR(MAX),
    [proveedor_api_ia] NVARCHAR(MAX),
    [modelo_api_ia] NVARCHAR(MAX),
    [api_key] NVARCHAR(MAX),
    [api_token] NVARCHAR(255),
    [sesion_version] INT NOT NULL DEFAULT 0,
    [intercambio_frecuencia_min] INT,
    [intercambio_ultima_corrida] DATETIME2,
    [dias_aviso_vencimiento] INT NOT NULL DEFAULT 30,
    [bloquear_vencidos] BIT NOT NULL DEFAULT 1,
    [conteo_ciclico_dias] INT
);
CREATE INDEX [idx_codigo] ON [tenants] ([codigo]);
CREATE INDEX [idx_activo] ON [tenants] ([activo]);

-- --- usuarios ---;
CREATE TABLE [usuarios] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [username] NVARCHAR(50) NOT NULL UNIQUE,
    [password_hash] NVARCHAR(255) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [email] NVARCHAR(100),
    [rol] NVARCHAR(50) DEFAULT 'OPERADOR',
    [tenant_id] INT NOT NULL,
    [activo] BIT DEFAULT 1,
    [ultimo_acceso] DATETIME2,
    [created_at] DATETIME2 DEFAULT GETDATE(),
    [updated_at] DATETIME2 DEFAULT GETDATE(),
    [sidebar_preferences] NVARCHAR(MAX),
    [sesion_version] INT NOT NULL DEFAULT 0,
    CONSTRAINT [fk_usuarios_tenant_id] FOREIGN KEY ([tenant_id]) REFERENCES [tenants] ([id]) ON DELETE CASCADE
);
CREATE INDEX [idx_tenant] ON [usuarios] ([tenant_id]);
CREATE INDEX [idx_rol] ON [usuarios] ([rol]);

-- --- tenant_modulos ---;
CREATE TABLE [tenant_modulos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [tenant_id] INT NOT NULL,
    [modulo] NVARCHAR(30) NOT NULL,
    [habilitado] BIT NOT NULL DEFAULT 1,
    [updated_at] DATETIME2 DEFAULT GETDATE(),
    CONSTRAINT [fk_tenant_modulos_tenant_id] FOREIGN KEY ([tenant_id]) REFERENCES [tenants] ([id]) ON DELETE CASCADE
);
CREATE UNIQUE INDEX [uk_tenant_modulo] ON [tenant_modulos] ([tenant_id], [modulo]);

-- --- configuracion ---;
CREATE TABLE [configuracion] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [clave] NVARCHAR(100) NOT NULL UNIQUE,
    [valor] NVARCHAR(MAX),
    [descripcion] NVARCHAR(255),
    [updated_at] DATETIME2 DEFAULT GETDATE()
);
CREATE INDEX [idx_clave] ON [configuracion] ([clave]);

-- --- audit_logs ---;
CREATE TABLE [audit_logs] (
    [id] BIGINT IDENTITY(1,1) PRIMARY KEY,
    [usuario_id] INT,
    [usuario_nombre] NVARCHAR(100),
    [accion] NVARCHAR(50) NOT NULL,
    [modulo] NVARCHAR(100) NOT NULL,
    [detalle] NVARCHAR(MAX),
    [ip_address] NVARCHAR(45),
    [user_agent] NVARCHAR(255),
    [created_at] DATETIME2 DEFAULT GETDATE()
);
CREATE INDEX [idx_usuario] ON [audit_logs] ([usuario_id]);
CREATE INDEX [idx_accion] ON [audit_logs] ([accion]);
CREATE INDEX [idx_modulo] ON [audit_logs] ([modulo]);
CREATE INDEX [idx_fecha] ON [audit_logs] ([created_at]);

-- --- roles_rutas ---;
CREATE TABLE [roles_rutas] (
    [rol] NVARCHAR(50) NOT NULL,
    [ruta] NVARCHAR(255) NOT NULL,
    PRIMARY KEY ([rol], [ruta])
);

-- --- Datos iniciales ---;

-- Roles por defecto del sistema;
IF NOT EXISTS (SELECT 1 FROM [roles] WHERE [nombre] = 'ADMIN') INSERT INTO [roles] ([nombre], [descripcion], [activo]) VALUES ('ADMIN', 'Acceso total a todas las rutas', 1);
IF NOT EXISTS (SELECT 1 FROM [roles] WHERE [nombre] = 'OPERADOR') INSERT INTO [roles] ([nombre], [descripcion], [activo]) VALUES ('OPERADOR', 'Rutas operativas del WMS', 1);
IF NOT EXISTS (SELECT 1 FROM [roles] WHERE [nombre] = 'CONSULTA') INSERT INTO [roles] ([nombre], [descripcion], [activo]) VALUES ('CONSULTA', 'Acceso de solo lectura', 1);

IF NOT EXISTS (SELECT 1 FROM [configuracion] WHERE [clave] = 'app_version') INSERT INTO [configuracion] ([clave], [valor], [descripcion]) VALUES ('app_version', '1.0.0', 'Version actual de la aplicacion');
IF NOT EXISTS (SELECT 1 FROM [configuracion] WHERE [clave] = 'app_name') INSERT INTO [configuracion] ([clave], [valor], [descripcion]) VALUES ('app_name', 'Taurus WMS', 'Nombre de la aplicacion');
IF NOT EXISTS (SELECT 1 FROM [configuracion] WHERE [clave] = 'mantenimiento') INSERT INTO [configuracion] ([clave], [valor], [descripcion]) VALUES ('mantenimiento', 'false', 'Modo mantenimiento (true/false)');

-- Permisos de rutas por rol;
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'ADMIN') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('ADMIN', '*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/imagen/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/distribucion/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/materiales/fichas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/ubicaciones/generar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipoubicacion/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/zonas/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/sugeridos');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/tipos-almacenamiento/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/probar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/consola/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/comando/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/indicador/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/consultas/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/mover/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/inventario');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/inventario/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/inventario/crear');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/inventario/equipo/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking/crear');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking/tomar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking/equipo/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/vlm/picking/anular/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clases-pedido/plantilla-datos/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/proveedores/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/clientes/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/categorias/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/unidades/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/transportes/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/rutas/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/nuevo');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/editar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/eliminar_masivo');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/picking_json');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/preparacion/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/preparar_masivo');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/resumen_preparar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/cambiar_ruta_transporte');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/filtros/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/pedidos/contenedor_stock');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/nueva');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/buscar_*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/guardar_item');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/eliminar_item/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/cerrar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/eliminar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/confirmar_stock/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/anular/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/recepciones/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/nueva');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/guardar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/confirmar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/modificar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/anular/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/buscar_*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/omc/tipos_ubicacion');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/despacho');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/despacho/despachar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/despacho/despachar_masivo');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/stockcontable');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/stockcontable/editar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/stockcontable/importar');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/stockcontable/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/stockcontable/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/inventario');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/inventario/crear');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/inventario/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/parametros');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/actualizar_parametros');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/movil');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/movil/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'OPERADOR') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('OPERADOR', '/sidebar-preferences');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/materiales');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/materiales/imagen/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/materiales/distribucion/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/materiales/fichas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/ubicaciones');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/tipoubicacion');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/proveedores');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/clientes');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/categorias');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/unidades');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/transportes');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/rutas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/zonas');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/tipos-almacenamiento');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/consola/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/consultas/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/inventario');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/inventario/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/picking');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/vlm/picking/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/clases-pedido');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/pedidos');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/pedidos/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/pedidos/filtros/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/pedidos/buscar_contenedores');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/pedidos/contenedor_stock');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/recepciones');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/recepciones/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/recepciones/buscar_*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/omc');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/omc/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/omc/buscar_*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/despacho');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/stockcontable');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/stockcontable/exportar/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/stockcontable/plantilla/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/inventario');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/inventario/ver/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/parametros');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/reportes');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/reportes/*');
IF NOT EXISTS (SELECT 1 FROM [roles_rutas] WHERE [rol] = 'CONSULTA') INSERT INTO [roles_rutas] ([rol], [ruta]) VALUES ('CONSULTA', '/sidebar-preferences');


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlserver;

-- SQL Server schema for taurus_wms;

-- TAURUS WMS - Schema para taurus_wms (datos operativos);
-- Engine: sqlserver;
-- Generado por modules/schema_generator.py;

IF EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_wms');
DROP DATABASE [taurus_wms];
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = 'taurus_wms');
CREATE DATABASE [taurus_wms];
USE [taurus_wms];


-- --- zonas ---;
CREATE TABLE [zonas] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(20) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE UNIQUE INDEX [uk_zonas_codigo_tenant] ON [zonas] ([codigo], [tenant_id]);
CREATE INDEX [idx_zona_activo] ON [zonas] ([activo]);
CREATE INDEX [idx_zonas_tenant] ON [zonas] ([tenant_id]);

-- --- tipoubicacion ---;
CREATE TABLE [tipoubicacion] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [descripcion] NVARCHAR(100) NOT NULL,
    [operacion] char(1),
    [soporte_picking] BIT NOT NULL DEFAULT 0,
    [tenant_id] INT
);
CREATE INDEX [idx_tipoubicacion_tenant] ON [tipoubicacion] ([tenant_id]);

-- --- tipos_almacenamiento ---;
CREATE TABLE [tipos_almacenamiento] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(20) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [descripcion] NVARCHAR(200),
    [automatizado] BIT NOT NULL DEFAULT 0,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT
);
CREATE INDEX [idx_tipos_almac_tenant] ON [tipos_almacenamiento] ([tenant_id]);
CREATE UNIQUE INDEX [uk_tipos_almac_codigo_tenant] ON [tipos_almacenamiento] ([codigo], [tenant_id]);

-- --- categorias ---;
CREATE TABLE [categorias] (
    [id_categoria] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(50),
    [nombre] NVARCHAR(100) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_categorias_tenant] ON [categorias] ([tenant_id]);
CREATE UNIQUE INDEX [uk_categorias_codigo_tenant] ON [categorias] ([codigo], [tenant_id]);

-- --- proveedores ---;
CREATE TABLE [proveedores] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(50),
    [razonsocial] NVARCHAR(200) NOT NULL,
    [cuit] NVARCHAR(50),
    [direccion] NVARCHAR(500),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE()
);
CREATE INDEX [idx_proveedores_tenant] ON [proveedores] ([tenant_id]);
CREATE UNIQUE INDEX [uk_proveedores_codigo_tenant] ON [proveedores] ([codigo], [tenant_id]);

-- --- rutas ---;
CREATE TABLE [rutas] (
    [id_ruta] INT IDENTITY(1,1) PRIMARY KEY,
    [nombre_ruta] NVARCHAR(100) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [activo] BIT DEFAULT 1,
    [tenant_id] INT
);
CREATE INDEX [idx_rutas_tenant] ON [rutas] ([tenant_id]);
CREATE UNIQUE INDEX [uk_rutas_nombre_tenant] ON [rutas] ([nombre_ruta], [tenant_id]);

-- --- unidades_medida ---;
CREATE TABLE [unidades_medida] (
    [id_unidad] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(50) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [simbolo] NVARCHAR(20),
    [tipo_magnitud] NVARCHAR(50) DEFAULT 'CANTIDAD',
    [conversion_a_base] decimal(12,4) DEFAULT 1.0,
    [unidad_base_referencia] NVARCHAR(50),
    [decimales_permitidos] INT DEFAULT 0,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT
);
CREATE INDEX [idx_unidades_tenant] ON [unidades_medida] ([tenant_id]);
CREATE UNIQUE INDEX [uk_unidades_codigo_tenant] ON [unidades_medida] ([codigo], [tenant_id]);

-- --- ubicaciones ---;
CREATE TABLE [ubicaciones] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(50) NOT NULL,
    [nombre] NVARCHAR(100),
    [descipcion] NVARCHAR(200),
    [tipoubicacion] INT,
    [id_tipo_almacenamiento] INT,
    [zona] NVARCHAR(50),
    [id_zona] INT,
    [pasillo] NVARCHAR(20),
    [estante] NVARCHAR(20),
    [nivel] NVARCHAR(20),
    [posicion] NVARCHAR(20),
    [coordenadaA] NVARCHAR(20),
    [coordenadaB] NVARCHAR(20),
    [coordenadaC] NVARCHAR(20),
    [coordenadaD] NVARCHAR(20),
    [capacidad_maxima] INT NOT NULL DEFAULT 0,
    [peso_maximo] decimal(12,3) NOT NULL DEFAULT 0,
    [volumen_maximo] decimal(12,3) NOT NULL DEFAULT 0,
    [ocupado] INT NOT NULL DEFAULT 0,
    [disponible_entrada] BIT NOT NULL DEFAULT 1,
    [disponible_salida] BIT NOT NULL DEFAULT 1,
    [orden_picking] INT NOT NULL DEFAULT 0,
    [indicador] INT,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_ubicaciones_id_zona] FOREIGN KEY ([id_zona]) REFERENCES [zonas] ([id]) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT [fk_ubicaciones_id_tipo_almacenamiento] FOREIGN KEY ([id_tipo_almacenamiento]) REFERENCES [tipos_almacenamiento] ([id]) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX [idx_ubicaciones_tenant] ON [ubicaciones] ([tenant_id]);
CREATE UNIQUE INDEX [uk_ubicaciones_codigo_tenant] ON [ubicaciones] ([codigo], [tenant_id]);
CREATE INDEX [idx_ubi_zona] ON [ubicaciones] ([id_zona]);
CREATE INDEX [idx_ubi_tipo] ON [ubicaciones] ([tipoubicacion]);
CREATE INDEX [idx_ubi_tipo_almac] ON [ubicaciones] ([id_tipo_almacenamiento]);

-- --- transportes ---;
CREATE TABLE [transportes] (
    [id_transporte] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(100),
    [razonsocial] NVARCHAR(200) NOT NULL,
    [cuit] NVARCHAR(50),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [activo] BIT NOT NULL DEFAULT 1,
    [id_muelle_salida] INT,
    [tenant_id] INT,
    CONSTRAINT [fk_transportes_id_muelle_salida] FOREIGN KEY ([id_muelle_salida]) REFERENCES [ubicaciones] ([id])
);
CREATE INDEX [idx_transportes_tenant] ON [transportes] ([tenant_id]);
CREATE UNIQUE INDEX [uk_transportes_codigo_tenant] ON [transportes] ([codigo], [tenant_id]);

-- --- transporte_rutas ---;
CREATE TABLE [transporte_rutas] (
    [id_transporte] INT NOT NULL,
    [id_ruta] INT NOT NULL,
    [observaciones] NVARCHAR(MAX),
    [tenant_id] INT,
    PRIMARY KEY ([id_transporte], [id_ruta]),
    CONSTRAINT [fk_transporte_rutas_id_transporte] FOREIGN KEY ([id_transporte]) REFERENCES [transportes] ([id_transporte]) ON DELETE CASCADE,
    CONSTRAINT [fk_transporte_rutas_id_ruta] FOREIGN KEY ([id_ruta]) REFERENCES [rutas] ([id_ruta]) ON DELETE CASCADE
);
CREATE INDEX [idx_transporte_rutas_tenant] ON [transporte_rutas] ([tenant_id]);

-- --- clientes ---;
CREATE TABLE [clientes] (
    [id_cliente] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(100),
    [razonsocial] NVARCHAR(200) NOT NULL,
    [nombre_fantasia] NVARCHAR(200),
    [cuit] NVARCHAR(50),
    [direccion] NVARCHAR(255),
    [localidad] NVARCHAR(100),
    [provincia] NVARCHAR(100),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [contacto_nombre] NVARCHAR(100),
    [sitio_web] NVARCHAR(255),
    [id_ruta] INT,
    [id_transporte_predeterminado] INT,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    CONSTRAINT [fk_clientes_id_ruta] FOREIGN KEY ([id_ruta]) REFERENCES [rutas] ([id_ruta]) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT [fk_clientes_id_transporte_predeterminado] FOREIGN KEY ([id_transporte_predeterminado]) REFERENCES [transportes] ([id_transporte]) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX [idx_clientes_tenant] ON [clientes] ([tenant_id]);
CREATE UNIQUE INDEX [uk_clientes_codigo_tenant] ON [clientes] ([codigo], [tenant_id]);

-- --- cliente_contactos ---;
CREATE TABLE [cliente_contactos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_cliente] INT NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [apellido] NVARCHAR(100),
    [departamento] NVARCHAR(100),
    [rol] NVARCHAR(100),
    [telefono] NVARCHAR(50),
    [email] NVARCHAR(100),
    [tenant_id] INT,
    CONSTRAINT [fk_cliente_contactos_id_cliente] FOREIGN KEY ([id_cliente]) REFERENCES [clientes] ([id_cliente]) ON DELETE CASCADE
);
CREATE INDEX [idx_cliente_contactos_cliente] ON [cliente_contactos] ([id_cliente]);
CREATE INDEX [idx_cliente_contactos_tenant] ON [cliente_contactos] ([tenant_id]);

-- --- materiales ---;
CREATE TABLE [materiales] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(100) NOT NULL,
    [codigo_barras] NVARCHAR(100),
    [codigo_alternativo] NVARCHAR(100),
    [codigo_proveedor] NVARCHAR(100),
    [nombre] NVARCHAR(255) NOT NULL,
    [descripcion] NVARCHAR(MAX),
    [categoria_id] INT,
    [stock_minimo] decimal(12,3) DEFAULT 0,
    [stock_maximo] decimal(12,3) DEFAULT 0,
    [stock_reposicion] decimal(12,3) DEFAULT 0,
    [unidad_medida_id] INT,
    [trazabilidad] NVARCHAR(50) NOT NULL DEFAULT 'ninguna',
    [metodo_picking] NVARCHAR(20) NOT NULL DEFAULT 'libre',
    [peso_bruto] decimal(10,3),
    [peso_neto] decimal(10,3),
    [volumen] decimal(12,4),
    [volumen_unidad_id] INT,
    [imagen_ruta] NVARCHAR(500),
    [costo_promedio] decimal(12,4) DEFAULT 0,
    [ultimo_costo] decimal(12,4) DEFAULT 0,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_materiales_categoria_id] FOREIGN KEY ([categoria_id]) REFERENCES [categorias] ([id_categoria]) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX [idx_materiales_tenant] ON [materiales] ([tenant_id]);
CREATE INDEX [idx_mat_categoria] ON [materiales] ([categoria_id]);
CREATE INDEX [idx_mat_codigo_barras] ON [materiales] ([codigo_barras]);
CREATE UNIQUE INDEX [uk_materiales_codigo_tenant] ON [materiales] ([codigo], [tenant_id]);

-- --- material_proveedor ---;
CREATE TABLE [material_proveedor] (
    [id_material] INT NOT NULL,
    [id_proveedor] INT NOT NULL,
    [codigo_referencia_prov] NVARCHAR(100),
    [es_habitual] BIT NOT NULL DEFAULT 0,
    [tenant_id] INT,
    PRIMARY KEY ([id_material], [id_proveedor]),
    CONSTRAINT [fk_material_proveedor_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_material_proveedor_id_proveedor] FOREIGN KEY ([id_proveedor]) REFERENCES [proveedores] ([id]) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX [idx_matprov_tenant] ON [material_proveedor] ([tenant_id]);

-- --- material_presentaciones ---;
CREATE TABLE [material_presentaciones] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_material] INT NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [codigo_barras] NVARCHAR(20),
    [cantidad_unidades] decimal(10,3) NOT NULL DEFAULT 1.0,
    [peso_bruto] decimal(10,3),
    [peso_neto] decimal(10,3),
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT,
    CONSTRAINT [fk_material_presentaciones_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE CASCADE
);
CREATE UNIQUE INDEX [uk_pres_barcode_tenant] ON [material_presentaciones] ([codigo_barras], [tenant_id]);
CREATE INDEX [idx_matpres_tenant] ON [material_presentaciones] ([tenant_id]);

-- --- stockcontable ---;
CREATE TABLE [stockcontable] (
    [ID] INT IDENTITY(1,1) PRIMARY KEY,
    [Ubicacion] INT NOT NULL,
    [Material] INT NOT NULL,
    [Lote] NVARCHAR(100) NOT NULL DEFAULT 'UNICO',
    [TipoStock] NVARCHAR(50) NOT NULL DEFAULT 'Libre Venta',
    [UltimaEntrada] DATETIME2,
    [UltimaSalida] DATETIME2,
    [UltimoMovimiento] DATETIME2,
    [UsuarioUltimoMov] NVARCHAR(100),
    [FechaVencimiento] DATE,
    [StockTotal] decimal(15,4) NOT NULL DEFAULT 0,
    [StockDisponible] decimal(15,4) NOT NULL DEFAULT 0,
    [StockEntrando] decimal(15,4) NOT NULL DEFAULT 0,
    [StockSaliendo] decimal(15,4) NOT NULL DEFAULT 0,
    [IDContenedor] NVARCHAR(10) NOT NULL,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_stockcontable_Ubicacion] FOREIGN KEY ([Ubicacion]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_stockcontable_Material] FOREIGN KEY ([Material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uq_stock_pos] ON [stockcontable] ([Ubicacion], [Material], [IDContenedor]);
CREATE INDEX [idx_material] ON [stockcontable] ([Material]);
CREATE INDEX [idx_ubicacion] ON [stockcontable] ([Ubicacion]);
CREATE INDEX [idx_lote] ON [stockcontable] ([Lote]);
CREATE INDEX [idx_tipo_stock] ON [stockcontable] ([TipoStock]);
CREATE INDEX [idx_contenedor] ON [stockcontable] ([IDContenedor]);
CREATE INDEX [idx_stockcontable_tenant] ON [stockcontable] ([tenant_id]);

-- --- stock_movimientos ---;
CREATE TABLE [stock_movimientos] (
    [id] BIGINT IDENTITY(1,1) PRIMARY KEY,
    [tenant_id] INT,
    [fecha] DATETIME2 NOT NULL,
    [usuario] NVARCHAR(100),
    [accion] NVARCHAR(60) NOT NULL,
    [modulo] NVARCHAR(50),
    [id_ubicacion] INT,
    [id_material] INT,
    [id_contenedor] NVARCHAR(10),
    [lote] NVARCHAR(100),
    [tipo_stock] NVARCHAR(50),
    [cantidad] decimal(15,4),
    [detalle] NVARCHAR(500),
    [documento] NVARCHAR(30),
    [salida_publicada] BIT NOT NULL DEFAULT 0
);
CREATE INDEX [idx_stockmov_tenant] ON [stock_movimientos] ([tenant_id]);
CREATE INDEX [idx_stockmov_salida] ON [stock_movimientos] ([accion], [salida_publicada]);
CREATE INDEX [idx_stockmov_fecha] ON [stock_movimientos] ([fecha]);
CREATE INDEX [idx_stockmov_material] ON [stock_movimientos] ([id_material]);
CREATE INDEX [idx_stockmov_ubicacion] ON [stock_movimientos] ([id_ubicacion]);
CREATE INDEX [idx_stockmov_contenedor] ON [stock_movimientos] ([id_contenedor]);
CREATE INDEX [idx_stockmov_documento] ON [stock_movimientos] ([tenant_id], [documento]);

-- --- clases_pedido ---;
CREATE TABLE [clases_pedido] (
    [id_clase] INT IDENTITY(1,1) PRIMARY KEY,
    [nombre] NVARCHAR(100) NOT NULL,
    [activo] BIT NOT NULL DEFAULT 1,
    [tenant_id] INT
);
CREATE INDEX [idx_clases_pedido_tenant] ON [clases_pedido] ([tenant_id]);
CREATE UNIQUE INDEX [uk_clases_pedido_nombre_tenant] ON [clases_pedido] ([nombre], [tenant_id]);

-- --- recepciones_cabecera ---;
CREATE TABLE [recepciones_cabecera] (
    [id_recepcion] INT IDENTITY(1,1) PRIMARY KEY,
    [numero] NVARCHAR(20) NOT NULL,
    [id_proveedor] INT NOT NULL,
    [referencia_externa] NVARCHAR(50),
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Abierta',
    [id_contenedor] NVARCHAR(10) NOT NULL,
    [id_ubicacion_recep] INT NOT NULL,
    [id_ubicacion_destino] INT,
    [observaciones] NVARCHAR(MAX),
    [fecha_recepcion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_cierre] DATETIME2,
    [usuario_creacion] NVARCHAR(100) NOT NULL,
    [usuario_cierre] NVARCHAR(100),
    [tenant_id] INT,
    [salida_publicada] BIT NOT NULL DEFAULT 0,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_recepciones_cabecera_id_proveedor] FOREIGN KEY ([id_proveedor]) REFERENCES [proveedores] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_recepciones_cabecera_id_ubicacion_recep] FOREIGN KEY ([id_ubicacion_recep]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_recepciones_cabecera_id_ubicacion_destino] FOREIGN KEY ([id_ubicacion_destino]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_rec_salida] ON [recepciones_cabecera] ([estado], [salida_publicada]);
CREATE UNIQUE INDEX [uk_recepciones_numero_tenant] ON [recepciones_cabecera] ([numero], [tenant_id]);
CREATE INDEX [idx_rec_proveedor] ON [recepciones_cabecera] ([id_proveedor]);
CREATE INDEX [idx_rec_referencia] ON [recepciones_cabecera] ([id_proveedor], [referencia_externa]);
CREATE INDEX [idx_rec_estado] ON [recepciones_cabecera] ([estado]);
CREATE INDEX [idx_rec_contenedor] ON [recepciones_cabecera] ([id_contenedor]);
CREATE INDEX [idx_rec_ubicrec] ON [recepciones_cabecera] ([id_ubicacion_recep]);
CREATE INDEX [idx_rec_ubicdest] ON [recepciones_cabecera] ([id_ubicacion_destino]);
CREATE INDEX [idx_rec_fecha] ON [recepciones_cabecera] ([fecha_recepcion]);
CREATE INDEX [idx_recepciones_cab_tenant] ON [recepciones_cabecera] ([tenant_id]);

-- --- recepciones_detalle ---;
CREATE TABLE [recepciones_detalle] (
    [id_detalle] INT IDENTITY(1,1) PRIMARY KEY,
    [id_recepcion] INT NOT NULL,
    [id_material] INT NOT NULL,
    [id_contenedor] NVARCHAR(10) NOT NULL DEFAULT '',
    [lote] NVARCHAR(100) NOT NULL DEFAULT 'UNICO',
    [fecha_vencimiento] DATE,
    [cantidad_esperada] decimal(15,4) NOT NULL DEFAULT 0,
    [cantidad_recibida] decimal(15,4) NOT NULL DEFAULT 0,
    [tipo_stock] NVARCHAR(50) NOT NULL DEFAULT 'Libre Venta',
    [observaciones] NVARCHAR(MAX),
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_recepciones_detalle_id_recepcion] FOREIGN KEY ([id_recepcion]) REFERENCES [recepciones_cabecera] ([id_recepcion]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_recepciones_detalle_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uq_det_recep_mat_lote] ON [recepciones_detalle] ([id_recepcion], [id_contenedor], [id_material], [lote], [tipo_stock]);
CREATE INDEX [idx_det_recepcion] ON [recepciones_detalle] ([id_recepcion]);
CREATE INDEX [idx_det_contenedor] ON [recepciones_detalle] ([id_contenedor]);
CREATE INDEX [idx_det_material] ON [recepciones_detalle] ([id_material]);
CREATE INDEX [idx_det_lote] ON [recepciones_detalle] ([lote]);
CREATE INDEX [idx_recepciones_det_tenant] ON [recepciones_detalle] ([tenant_id]);

-- --- pedidos_cabecera ---;
CREATE TABLE [pedidos_cabecera] (
    [id_pedido] INT IDENTITY(1,1) PRIMARY KEY,
    [nro_pedido] NVARCHAR(20) NOT NULL,
    [id_cliente] INT NOT NULL,
    [id_clase] INT,
    [fecha_pedido] DATE NOT NULL,
    [id_ruta] INT,
    [id_transporte] INT,
    [direccion_entrega] NVARCHAR(255),
    [observaciones] NVARCHAR(MAX),
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [fecha_despacho] DATETIME2,
    [usuario_despacho] NVARCHAR(100),
    [tenant_id] INT,
    [salida_estado] NVARCHAR(20),
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_pedidos_cabecera_id_cliente] FOREIGN KEY ([id_cliente]) REFERENCES [clientes] ([id_cliente]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_pedidos_cabecera_id_clase] FOREIGN KEY ([id_clase]) REFERENCES [clases_pedido] ([id_clase]) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT [fk_pedidos_cabecera_id_ruta] FOREIGN KEY ([id_ruta]) REFERENCES [rutas] ([id_ruta]) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT [fk_pedidos_cabecera_id_transporte] FOREIGN KEY ([id_transporte]) REFERENCES [transportes] ([id_transporte]) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uk_pedidos_nro_tenant] ON [pedidos_cabecera] ([nro_pedido], [tenant_id]);
CREATE INDEX [idx_pedido_cliente] ON [pedidos_cabecera] ([id_cliente]);
CREATE INDEX [idx_pedido_estado] ON [pedidos_cabecera] ([estado]);
CREATE INDEX [idx_pedido_fecha] ON [pedidos_cabecera] ([fecha_pedido]);
CREATE INDEX [idx_pedidos_cab_tenant] ON [pedidos_cabecera] ([tenant_id]);

-- --- pedidos_detalle ---;
CREATE TABLE [pedidos_detalle] (
    [id_detalle] INT IDENTITY(1,1) PRIMARY KEY,
    [id_pedido] INT NOT NULL,
    [id_material] INT NOT NULL,
    [cantidad] decimal(15,4) NOT NULL DEFAULT 0,
    [Cantidad_preparada] decimal(10,2) NOT NULL DEFAULT 0,
    [tipo_stock] NVARCHAR(20) NOT NULL DEFAULT 'Libre Venta',
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_pedidos_detalle_id_pedido] FOREIGN KEY ([id_pedido]) REFERENCES [pedidos_cabecera] ([id_pedido]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_pedidos_detalle_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_pd_pedido] ON [pedidos_detalle] ([id_pedido]);
CREATE INDEX [idx_pd_material] ON [pedidos_detalle] ([id_material]);
CREATE INDEX [idx_pedidos_det_tenant] ON [pedidos_detalle] ([tenant_id]);

-- --- pedidos_picking ---;
CREATE TABLE [pedidos_picking] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_pedido] INT NOT NULL,
    [id_material] INT NOT NULL,
    [lote] NVARCHAR(100),
    [tipo_stock] NVARCHAR(20) NOT NULL DEFAULT 'Libre Venta',
    [cantidad] decimal(15,4) NOT NULL DEFAULT 0,
    [id_ubicacion_origen] INT NOT NULL,
    [contenedor_origen] NVARCHAR(10) NOT NULL,
    [id_ubicacion_destino] INT NOT NULL,
    [contenedor_destino] NVARCHAR(10) NOT NULL,
    [usuario] NVARCHAR(100),
    [fecha] DATETIME2 NOT NULL,
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_pedidos_picking_id_pedido] FOREIGN KEY ([id_pedido]) REFERENCES [pedidos_cabecera] ([id_pedido]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_pedidos_picking_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_ppk_pedido] ON [pedidos_picking] ([id_pedido]);
CREATE INDEX [idx_ppk_contenedor] ON [pedidos_picking] ([contenedor_destino]);
CREATE INDEX [idx_ppk_tenant] ON [pedidos_picking] ([tenant_id]);

-- --- omc ---;
CREATE TABLE [omc] (
    [id_omc] INT IDENTITY(1,1) PRIMARY KEY,
    [numero] NVARCHAR(20) NOT NULL,
    [id_contenedor] NVARCHAR(20),
    [id_contenedor_destino] NVARCHAR(20),
    [id_ubicacion_origen] INT,
    [id_ubicacion_destino] INT NOT NULL,
    [id_recepcion] INT,
    [id_pedido] INT,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [observaciones] NVARCHAR(MAX),
    [fecha_creacion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_confirmacion] DATETIME2,
    [fecha_anulacion] DATETIME2,
    [usuario_creacion] NVARCHAR(100) NOT NULL,
    [usuario_confirmacion] NVARCHAR(100),
    [usuario_anulacion] NVARCHAR(100),
    [tenant_id] INT,
    [created_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [updated_at] DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT [fk_omc_id_ubicacion_origen] FOREIGN KEY ([id_ubicacion_origen]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_omc_id_ubicacion_destino] FOREIGN KEY ([id_ubicacion_destino]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_omc_id_recepcion] FOREIGN KEY ([id_recepcion]) REFERENCES [recepciones_cabecera] ([id_recepcion]) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT [fk_omc_id_pedido] FOREIGN KEY ([id_pedido]) REFERENCES [pedidos_cabecera] ([id_pedido]) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uk_omc_numero_tenant] ON [omc] ([numero], [tenant_id]);
CREATE INDEX [idx_omc_contenedor] ON [omc] ([id_contenedor]);
CREATE INDEX [idx_omc_origen] ON [omc] ([id_ubicacion_origen]);
CREATE INDEX [idx_omc_destino] ON [omc] ([id_ubicacion_destino]);
CREATE INDEX [idx_omc_estado] ON [omc] ([estado]);
CREATE INDEX [idx_omc_recepcion] ON [omc] ([id_recepcion]);
CREATE INDEX [idx_omc_pedido] ON [omc] ([id_pedido]);
CREATE INDEX [idx_omc_tenant] ON [omc] ([tenant_id]);
CREATE INDEX [idx_omc_fecha] ON [omc] ([fecha_creacion]);

-- --- omc_contenedores ---;
CREATE TABLE [omc_contenedores] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_omc] INT NOT NULL,
    [id_contenedor] NVARCHAR(20) NOT NULL,
    [id_contenedor_destino] NVARCHAR(20),
    [id_ubicacion_origen] INT NOT NULL,
    [tenant_id] INT,
    CONSTRAINT [fk_omc_contenedores_id_omc] FOREIGN KEY ([id_omc]) REFERENCES [omc] ([id_omc]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_omc_contenedores_id_ubicacion_origen] FOREIGN KEY ([id_ubicacion_origen]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_omc_cont_tenant] ON [omc_contenedores] ([tenant_id]);

-- --- vlm_guardados ---;
CREATE TABLE [vlm_guardados] (
    [id_guardado] INT IDENTITY(1,1) PRIMARY KEY,
    [numero] NVARCHAR(20) NOT NULL,
    [equipo] NVARCHAR(20) NOT NULL,
    [id_recepcion] INT,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [usuario_creacion] NVARCHAR(100),
    [fecha_creacion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [usuario_confirmacion] NVARCHAR(100),
    [fecha_confirmacion] DATETIME2,
    [boca] INT,
    [modo_validar] NVARCHAR(10),
    [usuario_plc] NVARCHAR(100),
    [id_detalle_en_curso] INT,
    [estacion_en_curso] INT,
    [aviso] NVARCHAR(500),
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_guardados_id_recepcion] FOREIGN KEY ([id_recepcion]) REFERENCES [recepciones_cabecera] ([id_recepcion]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uk_vlm_guardados_numero_tenant] ON [vlm_guardados] ([numero], [tenant_id]);
CREATE INDEX [idx_vlm_guardados_recepcion] ON [vlm_guardados] ([id_recepcion]);
CREATE INDEX [idx_vlm_guardados_tenant] ON [vlm_guardados] ([tenant_id]);

-- --- vlm_guardados_detalle ---;
CREATE TABLE [vlm_guardados_detalle] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_guardado] INT NOT NULL,
    [bandeja] NVARCHAR(20),
    [id_ubicacion] INT NOT NULL,
    [id_material] INT NOT NULL,
    [lote] NVARCHAR(100) NOT NULL,
    [tipo_stock] NVARCHAR(20) NOT NULL,
    [fecha_vencimiento] DATE,
    [cantidad] decimal(15,4) NOT NULL,
    [id_contenedor_origen] NVARCHAR(10) NOT NULL,
    [id_contenedor_destino] NVARCHAR(10),
    [modo] NVARCHAR(10),
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [usuario_guardado] NVARCHAR(100),
    [fecha_guardado] DATETIME2,
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_guardados_detalle_id_guardado] FOREIGN KEY ([id_guardado]) REFERENCES [vlm_guardados] ([id_guardado]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_guardados_detalle_id_ubicacion] FOREIGN KEY ([id_ubicacion]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_guardados_detalle_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_vlm_det_guardado] ON [vlm_guardados_detalle] ([id_guardado]);
CREATE INDEX [idx_vlm_det_tenant] ON [vlm_guardados_detalle] ([tenant_id]);

-- --- vlm_pickings ---;
CREATE TABLE [vlm_pickings] (
    [id_picking] INT IDENTITY(1,1) PRIMARY KEY,
    [numero] NVARCHAR(20) NOT NULL,
    [equipo] NVARCHAR(20) NOT NULL,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [usuario_creacion] NVARCHAR(100),
    [fecha_creacion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [usuario_fin] NVARCHAR(100),
    [fecha_fin] DATETIME2,
    [boca] INT,
    [usuario_plc] NVARCHAR(100),
    [id_detalle_en_curso] INT,
    [estacion_en_curso] INT,
    [aviso] NVARCHAR(500),
    [tenant_id] INT
);
CREATE UNIQUE INDEX [uk_vlm_pickings_numero_tenant] ON [vlm_pickings] ([numero], [tenant_id]);
CREATE INDEX [idx_vlm_pickings_equipo_estado] ON [vlm_pickings] ([equipo], [estado]);
CREATE INDEX [idx_vlm_pickings_tenant] ON [vlm_pickings] ([tenant_id]);

-- --- vlm_pickings_pedidos ---;
CREATE TABLE [vlm_pickings_pedidos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_picking] INT NOT NULL,
    [id_pedido] INT NOT NULL,
    [cajon] INT NOT NULL,
    [contenedor] NVARCHAR(10) NOT NULL,
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_pickings_pedidos_id_picking] FOREIGN KEY ([id_picking]) REFERENCES [vlm_pickings] ([id_picking]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_pickings_pedidos_id_pedido] FOREIGN KEY ([id_pedido]) REFERENCES [pedidos_cabecera] ([id_pedido]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uk_vlm_pkp_cajon] ON [vlm_pickings_pedidos] ([id_picking], [cajon]);
CREATE UNIQUE INDEX [uk_vlm_pkp_pedido] ON [vlm_pickings_pedidos] ([id_picking], [id_pedido]);
CREATE INDEX [idx_vlm_pkp_pedido] ON [vlm_pickings_pedidos] ([id_pedido]);

-- --- vlm_pickings_detalle ---;
CREATE TABLE [vlm_pickings_detalle] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_picking] INT NOT NULL,
    [id_pedido] INT NOT NULL,
    [id_detalle_pedido] INT NOT NULL,
    [cajon] INT NOT NULL,
    [bandeja] NVARCHAR(20),
    [id_ubicacion] INT NOT NULL,
    [id_material] INT NOT NULL,
    [lote] NVARCHAR(100) NOT NULL,
    [tipo_stock] NVARCHAR(20) NOT NULL,
    [id_contenedor] NVARCHAR(10) NOT NULL,
    [contenedor_destino] NVARCHAR(10) NOT NULL,
    [cantidad] decimal(15,4) NOT NULL,
    [cantidad_tomada] decimal(15,4),
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [usuario] NVARCHAR(100),
    [fecha] DATETIME2,
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_pickings_detalle_id_picking] FOREIGN KEY ([id_picking]) REFERENCES [vlm_pickings] ([id_picking]) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_pickings_detalle_id_pedido] FOREIGN KEY ([id_pedido]) REFERENCES [pedidos_cabecera] ([id_pedido]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_pickings_detalle_id_ubicacion] FOREIGN KEY ([id_ubicacion]) REFERENCES [ubicaciones] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT [fk_vlm_pickings_detalle_id_material] FOREIGN KEY ([id_material]) REFERENCES [materiales] ([id]) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX [idx_vlm_pkd_picking] ON [vlm_pickings_detalle] ([id_picking]);
CREATE INDEX [idx_vlm_pkd_pedido] ON [vlm_pickings_detalle] ([id_pedido]);
CREATE INDEX [idx_vlm_pkd_tenant] ON [vlm_pickings_detalle] ([tenant_id]);

-- --- vlm_equipos ---;
CREATE TABLE [vlm_equipos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [codigo] NVARCHAR(12) NOT NULL,
    [nombre] NVARCHAR(100) NOT NULL,
    [tipo] NVARCHAR(20) NOT NULL DEFAULT 'VLM',
    [marca] NVARCHAR(60),
    [modelo] NVARCHAR(60),
    [bocas] INT NOT NULL DEFAULT 1,
    [estaciones_boca1] NVARCHAR(7),
    [estaciones_boca2] NVARCHAR(7),
    [indicador] NVARCHAR(10) NOT NULL DEFAULT 'led',
    [indicador_max] INT NOT NULL DEFAULT 32,
    [protocolo] NVARCHAR(20) NOT NULL DEFAULT 'manual',
    [host] NVARCHAR(100),
    [puerto] INT,
    [unit_id] INT,
    [timeout_ms] INT,
    [intervalo_ms] INT,
    [observaciones] NVARCHAR(500),
    [activo] BIT NOT NULL DEFAULT 1,
    [fecha_alta] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [tenant_id] INT
);
CREATE UNIQUE INDEX [uk_vlm_equipos_codigo_tenant] ON [vlm_equipos] ([codigo], [tenant_id]);
CREATE INDEX [idx_vlm_equipos_tenant] ON [vlm_equipos] ([tenant_id]);

-- --- vlm_estado ---;
CREATE TABLE [vlm_estado] (
    [id_equipo] INT PRIMARY KEY,
    [conectado] BIT NOT NULL DEFAULT 0,
    [registros] NVARCHAR(255),
    [bandejas] NVARCHAR(255),
    [error] NVARCHAR(500),
    [validacion_b1] DATETIME2,
    [validacion_b2] DATETIME2,
    [controlador] NVARCHAR(100),
    [fecha_lectura] DATETIME2,
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_estado_id_equipo] FOREIGN KEY ([id_equipo]) REFERENCES [vlm_equipos] ([id]) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX [idx_vlm_estado_tenant] ON [vlm_estado] ([tenant_id]);

-- --- vlm_comandos ---;
CREATE TABLE [vlm_comandos] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_equipo] INT NOT NULL,
    [tipo] NVARCHAR(20) NOT NULL,
    [boca] INT NOT NULL DEFAULT 1,
    [valor] INT,
    [estado] NVARCHAR(12) NOT NULL DEFAULT 'pendiente',
    [error] NVARCHAR(500),
    [usuario] NVARCHAR(100),
    [fecha_creacion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [fecha_envio] DATETIME2,
    [fecha_fin] DATETIME2,
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_comandos_id_equipo] FOREIGN KEY ([id_equipo]) REFERENCES [vlm_equipos] ([id]) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX [idx_vlm_comandos_equipo_estado] ON [vlm_comandos] ([id_equipo], [estado]);
CREATE INDEX [idx_vlm_comandos_tenant] ON [vlm_comandos] ([tenant_id]);

-- --- inventarios_cabecera ---;
CREATE TABLE [inventarios_cabecera] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [numero] NVARCHAR(20) NOT NULL,
    [descripcion] NVARCHAR(200),
    [estado] NVARCHAR(50) DEFAULT 'Abierto',
    [fecha_creacion] DATETIME2 DEFAULT GETDATE(),
    [usuario_creacion] NVARCHAR(100),
    [fecha_cierre] DATETIME2,
    [usuario_cierre] NVARCHAR(100),
    [fecha_anulacion] DATETIME2,
    [usuario_anulacion] NVARCHAR(100),
    [fecha_ajuste] DATETIME2,
    [usuario_ajuste] NVARCHAR(100),
    [origen] NVARCHAR(20) NOT NULL DEFAULT 'manual',
    [tenant_id] INT
);
CREATE INDEX [idx_inventarios_cab_tenant] ON [inventarios_cabecera] ([tenant_id]);
CREATE INDEX [idx_inventarios_cab_fecha] ON [inventarios_cabecera] ([fecha_creacion]);
CREATE UNIQUE INDEX [uk_inventarios_numero_tenant] ON [inventarios_cabecera] ([numero], [tenant_id]);

-- --- inventarios_detalle ---;
CREATE TABLE [inventarios_detalle] (
    [id] INT IDENTITY(1,1) PRIMARY KEY,
    [id_inventario] INT NOT NULL,
    [id_ubicacion] INT NOT NULL,
    [id_material] INT NOT NULL,
    [id_contenedor] NVARCHAR(20) DEFAULT '',
    [lote] NVARCHAR(100) DEFAULT 'UNICO',
    [tipo_stock] NVARCHAR(50) DEFAULT 'Libre Venta',
    [stock_sistema] decimal(15,3) DEFAULT 0,
    [stock_contado] decimal(15,3),
    [fecha_conteo] DATETIME2,
    [usuario_conteo] NVARCHAR(100),
    [ajuste] decimal(15,3),
    [resultado_ajuste] NVARCHAR(200),
    [tenant_id] INT,
    CONSTRAINT [fk_inventarios_detalle_id_inventario] FOREIGN KEY ([id_inventario]) REFERENCES [inventarios_cabecera] ([id]) ON DELETE CASCADE
);
CREATE INDEX [idx_inventarios_det_tenant] ON [inventarios_detalle] ([tenant_id]);

-- --- vlm_inventarios ---;
CREATE TABLE [vlm_inventarios] (
    [id_vlm_inventario] INT IDENTITY(1,1) PRIMARY KEY,
    [id_inventario] INT NOT NULL,
    [numero] NVARCHAR(20) NOT NULL,
    [equipo] NVARCHAR(20) NOT NULL,
    [estado] NVARCHAR(50) NOT NULL DEFAULT 'Pendiente',
    [usuario_creacion] NVARCHAR(100),
    [fecha_creacion] DATETIME2 NOT NULL DEFAULT GETDATE(),
    [boca] INT,
    [usuario_plc] NVARCHAR(100),
    [id_detalle_en_curso] INT,
    [estacion_en_curso] INT,
    [aviso] NVARCHAR(500),
    [tenant_id] INT,
    CONSTRAINT [fk_vlm_inventarios_id_inventario] FOREIGN KEY ([id_inventario]) REFERENCES [inventarios_cabecera] ([id]) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE UNIQUE INDEX [uk_vlm_inventarios_inventario] ON [vlm_inventarios] ([id_inventario]);
CREATE INDEX [idx_vlm_inventarios_equipo_estado] ON [vlm_inventarios] ([equipo], [estado]);
CREATE INDEX [idx_vlm_inventarios_tenant] ON [vlm_inventarios] ([tenant_id]);

-- --- Datos iniciales ---;

IF NOT EXISTS (SELECT 1 FROM [clases_pedido] WHERE [nombre] = 'Venta') INSERT INTO [clases_pedido] ([nombre], [activo]) VALUES ('Venta', 1);
IF NOT EXISTS (SELECT 1 FROM [clases_pedido] WHERE [nombre] = 'Reposicion') INSERT INTO [clases_pedido] ([nombre], [activo]) VALUES ('Reposicion', 1);
IF NOT EXISTS (SELECT 1 FROM [clases_pedido] WHERE [nombre] = 'Muestra') INSERT INTO [clases_pedido] ([nombre], [activo]) VALUES ('Muestra', 1);
IF NOT EXISTS (SELECT 1 FROM [clases_pedido] WHERE [nombre] = 'Devolucion') INSERT INTO [clases_pedido] ([nombre], [activo]) VALUES ('Devolucion', 1);


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlserver;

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
