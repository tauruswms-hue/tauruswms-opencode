-- SQLite schema for taurus_wms;
PRAGMA foreign_keys = ON;

-- TAURUS WMS - Schema para taurus_wms (datos operativos);
-- Engine: sqlite;
-- Generado por modules/schema_generator.py;

-- SQLite: database is a file, drop by deleting the file: taurus_wms.db;


-- --- zonas ---;
CREATE TABLE IF NOT EXISTS "zonas" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_zona_activo" ON "zonas" ("activo");
CREATE INDEX IF NOT EXISTS "idx_zonas_tenant" ON "zonas" ("tenant_id");

-- --- tipoubicacion ---;
CREATE TABLE IF NOT EXISTS "tipoubicacion" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "descripcion" TEXT NOT NULL,
    "operacion" char(1),
    "soporte_picking" INTEGER NOT NULL DEFAULT 0,
    "tenant_id" INTEGER
);
CREATE INDEX IF NOT EXISTS "idx_tipoubicacion_tenant" ON "tipoubicacion" ("tenant_id");

-- --- tipos_almacenamiento ---;
CREATE TABLE IF NOT EXISTS "tipos_almacenamiento" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "descripcion" TEXT,
    "automatizado" INTEGER NOT NULL DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_tipos_almac_tenant" ON "tipos_almacenamiento" ("tenant_id");

-- --- categorias ---;
CREATE TABLE IF NOT EXISTS "categorias" (
    "id_categoria" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_categorias_tenant" ON "categorias" ("tenant_id");

-- --- proveedores ---;
CREATE TABLE IF NOT EXISTS "proveedores" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "direccion" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_proveedores_tenant" ON "proveedores" ("tenant_id");

-- --- rutas ---;
CREATE TABLE IF NOT EXISTS "rutas" (
    "id_ruta" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nombre_ruta" TEXT NOT NULL,
    "descripcion" text,
    "activo" INTEGER DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("nombre_ruta", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_rutas_tenant" ON "rutas" ("tenant_id");

-- --- unidades_medida ---;
CREATE TABLE IF NOT EXISTS "unidades_medida" (
    "id_unidad" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "simbolo" TEXT,
    "tipo_magnitud" TEXT DEFAULT 'CANTIDAD',
    "conversion_a_base" REAL DEFAULT 1.0,
    "unidad_base_referencia" TEXT,
    "decimales_permitidos" INTEGER DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_unidades_tenant" ON "unidades_medida" ("tenant_id");

-- --- ubicaciones ---;
CREATE TABLE IF NOT EXISTS "ubicaciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT,
    "descipcion" TEXT,
    "tipoubicacion" INTEGER,
    "id_tipo_almacenamiento" INTEGER,
    "zona" TEXT,
    "id_zona" INTEGER,
    "pasillo" TEXT,
    "estante" TEXT,
    "nivel" TEXT,
    "posicion" TEXT,
    "coordenadaA" TEXT,
    "coordenadaB" TEXT,
    "coordenadaC" TEXT,
    "coordenadaD" TEXT,
    "capacidad_maxima" INTEGER NOT NULL DEFAULT 0,
    "peso_maximo" REAL NOT NULL DEFAULT 0,
    "volumen_maximo" REAL NOT NULL DEFAULT 0,
    "ocupado" INTEGER NOT NULL DEFAULT 0,
    "disponible_entrada" INTEGER NOT NULL DEFAULT 1,
    "disponible_salida" INTEGER NOT NULL DEFAULT 1,
    "orden_picking" INTEGER NOT NULL DEFAULT 0,
    "indicador" INTEGER,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_zona") REFERENCES "zonas" ("id") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_tipo_almacenamiento") REFERENCES "tipos_almacenamiento" ("id") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_ubicaciones_tenant" ON "ubicaciones" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_ubi_zona" ON "ubicaciones" ("id_zona");
CREATE INDEX IF NOT EXISTS "idx_ubi_tipo" ON "ubicaciones" ("tipoubicacion");
CREATE INDEX IF NOT EXISTS "idx_ubi_tipo_almac" ON "ubicaciones" ("id_tipo_almacenamiento");

-- --- transportes ---;
CREATE TABLE IF NOT EXISTS "transportes" (
    "id_transporte" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "cuit" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "id_muelle_salida" INTEGER,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_muelle_salida") REFERENCES "ubicaciones" ("id")
);
CREATE INDEX IF NOT EXISTS "idx_transportes_tenant" ON "transportes" ("tenant_id");

-- --- transporte_rutas ---;
CREATE TABLE IF NOT EXISTS "transporte_rutas" (
    "id_transporte" INTEGER NOT NULL,
    "id_ruta" INTEGER NOT NULL,
    "observaciones" text,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_transporte", "id_ruta"),
    FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE CASCADE,
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_transporte_rutas_tenant" ON "transporte_rutas" ("tenant_id");

-- --- clientes ---;
CREATE TABLE IF NOT EXISTS "clientes" (
    "id_cliente" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT,
    "razonsocial" TEXT NOT NULL,
    "nombre_fantasia" TEXT,
    "cuit" TEXT,
    "direccion" TEXT,
    "localidad" TEXT,
    "provincia" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "contacto_nombre" TEXT,
    "sitio_web" TEXT,
    "id_ruta" INTEGER,
    "id_transporte_predeterminado" INTEGER,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_transporte_predeterminado") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_clientes_tenant" ON "clientes" ("tenant_id");

-- --- cliente_contactos ---;
CREATE TABLE IF NOT EXISTS "cliente_contactos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_cliente" INTEGER NOT NULL,
    "nombre" TEXT NOT NULL,
    "apellido" TEXT,
    "departamento" TEXT,
    "rol" TEXT,
    "telefono" TEXT,
    "email" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_cliente_contactos_cliente" ON "cliente_contactos" ("id_cliente");
CREATE INDEX IF NOT EXISTS "idx_cliente_contactos_tenant" ON "cliente_contactos" ("tenant_id");

-- --- materiales ---;
CREATE TABLE IF NOT EXISTS "materiales" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "codigo_barras" TEXT,
    "codigo_alternativo" TEXT,
    "codigo_proveedor" TEXT,
    "nombre" TEXT NOT NULL,
    "descripcion" text,
    "categoria_id" INTEGER,
    "stock_minimo" REAL DEFAULT 0,
    "stock_maximo" REAL DEFAULT 0,
    "stock_reposicion" REAL DEFAULT 0,
    "unidad_medida_id" INTEGER,
    "trazabilidad" TEXT NOT NULL DEFAULT 'ninguna',
    "metodo_picking" TEXT NOT NULL DEFAULT 'libre',
    "peso_bruto" REAL,
    "peso_neto" REAL,
    "volumen" REAL,
    "volumen_unidad_id" INTEGER,
    "imagen_ruta" TEXT,
    "costo_promedio" REAL DEFAULT 0,
    "ultimo_costo" REAL DEFAULT 0,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("codigo", "tenant_id"),
    FOREIGN KEY ("categoria_id") REFERENCES "categorias" ("id_categoria") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_materiales_tenant" ON "materiales" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_mat_categoria" ON "materiales" ("categoria_id");
CREATE INDEX IF NOT EXISTS "idx_mat_codigo_barras" ON "materiales" ("codigo_barras");

-- --- material_proveedor ---;
CREATE TABLE IF NOT EXISTS "material_proveedor" (
    "id_material" INTEGER NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "codigo_referencia_prov" TEXT,
    "es_habitual" INTEGER NOT NULL DEFAULT 0,
    "tenant_id" INTEGER,
    PRIMARY KEY ("id_material", "id_proveedor"),
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_matprov_tenant" ON "material_proveedor" ("tenant_id");

-- --- material_presentaciones ---;
CREATE TABLE IF NOT EXISTS "material_presentaciones" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_material" INTEGER NOT NULL,
    "nombre" TEXT NOT NULL,
    "codigo_barras" TEXT,
    "cantidad_unidades" REAL NOT NULL DEFAULT 1.0,
    "peso_bruto" REAL,
    "peso_neto" REAL,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("codigo_barras", "tenant_id"),
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_matpres_tenant" ON "material_presentaciones" ("tenant_id");

-- --- stockcontable ---;
CREATE TABLE IF NOT EXISTS "stockcontable" (
    "ID" INTEGER PRIMARY KEY AUTOINCREMENT,
    "Ubicacion" INTEGER NOT NULL,
    "Material" INTEGER NOT NULL,
    "Lote" TEXT NOT NULL DEFAULT 'UNICO',
    "TipoStock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "UltimaEntrada" TEXT,
    "UltimaSalida" TEXT,
    "UltimoMovimiento" TEXT,
    "UsuarioUltimoMov" TEXT,
    "FechaVencimiento" TEXT,
    "StockTotal" REAL NOT NULL DEFAULT 0,
    "StockDisponible" REAL NOT NULL DEFAULT 0,
    "StockEntrando" REAL NOT NULL DEFAULT 0,
    "StockSaliendo" REAL NOT NULL DEFAULT 0,
    "IDContenedor" TEXT NOT NULL,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("Ubicacion", "Material", "IDContenedor"),
    FOREIGN KEY ("Ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("Material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_material" ON "stockcontable" ("Material");
CREATE INDEX IF NOT EXISTS "idx_ubicacion" ON "stockcontable" ("Ubicacion");
CREATE INDEX IF NOT EXISTS "idx_lote" ON "stockcontable" ("Lote");
CREATE INDEX IF NOT EXISTS "idx_tipo_stock" ON "stockcontable" ("TipoStock");
CREATE INDEX IF NOT EXISTS "idx_contenedor" ON "stockcontable" ("IDContenedor");
CREATE INDEX IF NOT EXISTS "idx_stockcontable_tenant" ON "stockcontable" ("tenant_id");

-- --- stock_movimientos ---;
CREATE TABLE IF NOT EXISTS "stock_movimientos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "tenant_id" INTEGER,
    "fecha" TEXT NOT NULL,
    "usuario" TEXT,
    "accion" TEXT NOT NULL,
    "modulo" TEXT,
    "id_ubicacion" INTEGER,
    "id_material" INTEGER,
    "id_contenedor" TEXT,
    "lote" TEXT,
    "tipo_stock" TEXT,
    "cantidad" REAL,
    "detalle" TEXT,
    "documento" TEXT,
    "salida_publicada" INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS "idx_stockmov_tenant" ON "stock_movimientos" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_stockmov_salida" ON "stock_movimientos" ("accion", "salida_publicada");
CREATE INDEX IF NOT EXISTS "idx_stockmov_fecha" ON "stock_movimientos" ("fecha");
CREATE INDEX IF NOT EXISTS "idx_stockmov_material" ON "stock_movimientos" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_stockmov_ubicacion" ON "stock_movimientos" ("id_ubicacion");
CREATE INDEX IF NOT EXISTS "idx_stockmov_contenedor" ON "stock_movimientos" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_stockmov_documento" ON "stock_movimientos" ("tenant_id", "documento");

-- --- clases_pedido ---;
CREATE TABLE IF NOT EXISTS "clases_pedido" (
    "id_clase" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nombre" TEXT NOT NULL,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "tenant_id" INTEGER,
    UNIQUE ("nombre", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_clases_pedido_tenant" ON "clases_pedido" ("tenant_id");

-- --- recepciones_cabecera ---;
CREATE TABLE IF NOT EXISTS "recepciones_cabecera" (
    "id_recepcion" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "id_proveedor" INTEGER NOT NULL,
    "referencia_externa" TEXT,
    "estado" TEXT NOT NULL DEFAULT 'Abierta',
    "id_contenedor" TEXT NOT NULL,
    "id_ubicacion_recep" INTEGER NOT NULL,
    "id_ubicacion_destino" INTEGER,
    "observaciones" text,
    "fecha_recepcion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_cierre" TEXT,
    "usuario_creacion" TEXT NOT NULL,
    "usuario_cierre" TEXT,
    "tenant_id" INTEGER,
    "salida_publicada" INTEGER NOT NULL DEFAULT 0,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_proveedor") REFERENCES "proveedores" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_recep") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_rec_salida" ON "recepciones_cabecera" ("estado", "salida_publicada");
CREATE INDEX IF NOT EXISTS "idx_rec_proveedor" ON "recepciones_cabecera" ("id_proveedor");
CREATE INDEX IF NOT EXISTS "idx_rec_referencia" ON "recepciones_cabecera" ("id_proveedor", "referencia_externa");
CREATE INDEX IF NOT EXISTS "idx_rec_estado" ON "recepciones_cabecera" ("estado");
CREATE INDEX IF NOT EXISTS "idx_rec_contenedor" ON "recepciones_cabecera" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_rec_ubicrec" ON "recepciones_cabecera" ("id_ubicacion_recep");
CREATE INDEX IF NOT EXISTS "idx_rec_ubicdest" ON "recepciones_cabecera" ("id_ubicacion_destino");
CREATE INDEX IF NOT EXISTS "idx_rec_fecha" ON "recepciones_cabecera" ("fecha_recepcion");
CREATE INDEX IF NOT EXISTS "idx_recepciones_cab_tenant" ON "recepciones_cabecera" ("tenant_id");

-- --- recepciones_detalle ---;
CREATE TABLE IF NOT EXISTS "recepciones_detalle" (
    "id_detalle" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_recepcion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" TEXT NOT NULL DEFAULT '',
    "lote" TEXT NOT NULL DEFAULT 'UNICO',
    "fecha_vencimiento" TEXT,
    "cantidad_esperada" REAL NOT NULL DEFAULT 0,
    "cantidad_recibida" REAL NOT NULL DEFAULT 0,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "observaciones" text,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("id_recepcion", "id_contenedor", "id_material", "lote", "tipo_stock"),
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_det_recepcion" ON "recepciones_detalle" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_det_contenedor" ON "recepciones_detalle" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_det_material" ON "recepciones_detalle" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_det_lote" ON "recepciones_detalle" ("lote");
CREATE INDEX IF NOT EXISTS "idx_recepciones_det_tenant" ON "recepciones_detalle" ("tenant_id");

-- --- pedidos_cabecera ---;
CREATE TABLE IF NOT EXISTS "pedidos_cabecera" (
    "id_pedido" INTEGER PRIMARY KEY AUTOINCREMENT,
    "nro_pedido" TEXT NOT NULL,
    "id_cliente" INTEGER NOT NULL,
    "id_clase" INTEGER,
    "fecha_pedido" TEXT NOT NULL,
    "id_ruta" INTEGER,
    "id_transporte" INTEGER,
    "direccion_entrega" TEXT,
    "observaciones" text,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "fecha_despacho" TEXT,
    "usuario_despacho" TEXT,
    "tenant_id" INTEGER,
    "salida_estado" TEXT,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("nro_pedido", "tenant_id"),
    FOREIGN KEY ("id_cliente") REFERENCES "clientes" ("id_cliente") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_clase") REFERENCES "clases_pedido" ("id_clase") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_ruta") REFERENCES "rutas" ("id_ruta") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_transporte") REFERENCES "transportes" ("id_transporte") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_pedido_cliente" ON "pedidos_cabecera" ("id_cliente");
CREATE INDEX IF NOT EXISTS "idx_pedido_estado" ON "pedidos_cabecera" ("estado");
CREATE INDEX IF NOT EXISTS "idx_pedido_fecha" ON "pedidos_cabecera" ("fecha_pedido");
CREATE INDEX IF NOT EXISTS "idx_pedidos_cab_tenant" ON "pedidos_cabecera" ("tenant_id");

-- --- pedidos_detalle ---;
CREATE TABLE IF NOT EXISTS "pedidos_detalle" (
    "id_detalle" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "cantidad" REAL NOT NULL DEFAULT 0,
    "Cantidad_preparada" REAL NOT NULL DEFAULT 0,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_pd_pedido" ON "pedidos_detalle" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_pd_material" ON "pedidos_detalle" ("id_material");
CREATE INDEX IF NOT EXISTS "idx_pedidos_det_tenant" ON "pedidos_detalle" ("tenant_id");

-- --- pedidos_picking ---;
CREATE TABLE IF NOT EXISTS "pedidos_picking" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_pedido" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT,
    "tipo_stock" TEXT NOT NULL DEFAULT 'Libre Venta',
    "cantidad" REAL NOT NULL DEFAULT 0,
    "id_ubicacion_origen" INTEGER NOT NULL,
    "contenedor_origen" TEXT NOT NULL,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "contenedor_destino" TEXT NOT NULL,
    "usuario" TEXT,
    "fecha" TEXT NOT NULL,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_ppk_pedido" ON "pedidos_picking" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_ppk_contenedor" ON "pedidos_picking" ("contenedor_destino");
CREATE INDEX IF NOT EXISTS "idx_ppk_tenant" ON "pedidos_picking" ("tenant_id");

-- --- omc ---;
CREATE TABLE IF NOT EXISTS "omc" (
    "id_omc" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "id_contenedor" TEXT,
    "id_contenedor_destino" TEXT,
    "id_ubicacion_origen" INTEGER,
    "id_ubicacion_destino" INTEGER NOT NULL,
    "id_recepcion" INTEGER,
    "id_pedido" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "observaciones" text,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_confirmacion" TEXT,
    "fecha_anulacion" TEXT,
    "usuario_creacion" TEXT NOT NULL,
    "usuario_confirmacion" TEXT,
    "usuario_anulacion" TEXT,
    "tenant_id" INTEGER,
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    "updated_at" TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_destino") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_omc_contenedor" ON "omc" ("id_contenedor");
CREATE INDEX IF NOT EXISTS "idx_omc_origen" ON "omc" ("id_ubicacion_origen");
CREATE INDEX IF NOT EXISTS "idx_omc_destino" ON "omc" ("id_ubicacion_destino");
CREATE INDEX IF NOT EXISTS "idx_omc_estado" ON "omc" ("estado");
CREATE INDEX IF NOT EXISTS "idx_omc_recepcion" ON "omc" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_omc_pedido" ON "omc" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_omc_tenant" ON "omc" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_omc_fecha" ON "omc" ("fecha_creacion");

-- --- omc_contenedores ---;
CREATE TABLE IF NOT EXISTS "omc_contenedores" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_omc" INTEGER NOT NULL,
    "id_contenedor" TEXT NOT NULL,
    "id_contenedor_destino" TEXT,
    "id_ubicacion_origen" INTEGER NOT NULL,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_omc") REFERENCES "omc" ("id_omc") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion_origen") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_omc_cont_tenant" ON "omc_contenedores" ("tenant_id");

-- --- vlm_guardados ---;
CREATE TABLE IF NOT EXISTS "vlm_guardados" (
    "id_guardado" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "id_recepcion" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "usuario_confirmacion" TEXT,
    "fecha_confirmacion" TEXT,
    "boca" INTEGER,
    "modo_validar" TEXT,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id"),
    FOREIGN KEY ("id_recepcion") REFERENCES "recepciones_cabecera" ("id_recepcion") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_guardados_recepcion" ON "vlm_guardados" ("id_recepcion");
CREATE INDEX IF NOT EXISTS "idx_vlm_guardados_tenant" ON "vlm_guardados" ("tenant_id");

-- --- vlm_guardados_detalle ---;
CREATE TABLE IF NOT EXISTS "vlm_guardados_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_guardado" INTEGER NOT NULL,
    "bandeja" TEXT,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT NOT NULL,
    "tipo_stock" TEXT NOT NULL,
    "fecha_vencimiento" TEXT,
    "cantidad" REAL NOT NULL,
    "id_contenedor_origen" TEXT NOT NULL,
    "id_contenedor_destino" TEXT,
    "modo" TEXT,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_guardado" TEXT,
    "fecha_guardado" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_guardado") REFERENCES "vlm_guardados" ("id_guardado") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_det_guardado" ON "vlm_guardados_detalle" ("id_guardado");
CREATE INDEX IF NOT EXISTS "idx_vlm_det_tenant" ON "vlm_guardados_detalle" ("tenant_id");

-- --- vlm_pickings ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings" (
    "id_picking" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "usuario_fin" TEXT,
    "fecha_fin" TEXT,
    "boca" INTEGER,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pickings_equipo_estado" ON "vlm_pickings" ("equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_pickings_tenant" ON "vlm_pickings" ("tenant_id");

-- --- vlm_pickings_pedidos ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings_pedidos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "contenedor" TEXT NOT NULL,
    "tenant_id" INTEGER,
    UNIQUE ("id_picking", "cajon"),
    UNIQUE ("id_picking", "id_pedido"),
    FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pkp_pedido" ON "vlm_pickings_pedidos" ("id_pedido");

-- --- vlm_pickings_detalle ---;
CREATE TABLE IF NOT EXISTS "vlm_pickings_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_picking" INTEGER NOT NULL,
    "id_pedido" INTEGER NOT NULL,
    "id_detalle_pedido" INTEGER NOT NULL,
    "cajon" INTEGER NOT NULL,
    "bandeja" TEXT,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "lote" TEXT NOT NULL,
    "tipo_stock" TEXT NOT NULL,
    "id_contenedor" TEXT NOT NULL,
    "contenedor_destino" TEXT NOT NULL,
    "cantidad" REAL NOT NULL,
    "cantidad_tomada" REAL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario" TEXT,
    "fecha" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_picking") REFERENCES "vlm_pickings" ("id_picking") ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY ("id_pedido") REFERENCES "pedidos_cabecera" ("id_pedido") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_ubicacion") REFERENCES "ubicaciones" ("id") ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY ("id_material") REFERENCES "materiales" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_picking" ON "vlm_pickings_detalle" ("id_picking");
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_pedido" ON "vlm_pickings_detalle" ("id_pedido");
CREATE INDEX IF NOT EXISTS "idx_vlm_pkd_tenant" ON "vlm_pickings_detalle" ("tenant_id");

-- --- vlm_equipos ---;
CREATE TABLE IF NOT EXISTS "vlm_equipos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "codigo" TEXT NOT NULL,
    "nombre" TEXT NOT NULL,
    "tipo" TEXT NOT NULL DEFAULT 'VLM',
    "marca" TEXT,
    "modelo" TEXT,
    "bocas" INTEGER NOT NULL DEFAULT 1,
    "estaciones_boca1" TEXT,
    "estaciones_boca2" TEXT,
    "indicador" TEXT NOT NULL DEFAULT 'led',
    "indicador_max" INTEGER NOT NULL DEFAULT 32,
    "protocolo" TEXT NOT NULL DEFAULT 'manual',
    "host" TEXT,
    "puerto" INTEGER,
    "unit_id" INTEGER,
    "timeout_ms" INTEGER,
    "intervalo_ms" INTEGER,
    "observaciones" TEXT,
    "activo" INTEGER NOT NULL DEFAULT 1,
    "fecha_alta" TEXT NOT NULL DEFAULT (datetime('now')),
    "tenant_id" INTEGER,
    UNIQUE ("codigo", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_vlm_equipos_tenant" ON "vlm_equipos" ("tenant_id");

-- --- vlm_estado ---;
CREATE TABLE IF NOT EXISTS "vlm_estado" (
    "id_equipo" INTEGER PRIMARY KEY,
    "conectado" INTEGER NOT NULL DEFAULT 0,
    "registros" TEXT,
    "bandejas" TEXT,
    "error" TEXT,
    "validacion_b1" TEXT,
    "validacion_b2" TEXT,
    "controlador" TEXT,
    "fecha_lectura" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_estado_tenant" ON "vlm_estado" ("tenant_id");

-- --- vlm_comandos ---;
CREATE TABLE IF NOT EXISTS "vlm_comandos" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_equipo" INTEGER NOT NULL,
    "tipo" TEXT NOT NULL,
    "boca" INTEGER NOT NULL DEFAULT 1,
    "valor" INTEGER,
    "estado" TEXT NOT NULL DEFAULT 'pendiente',
    "error" TEXT,
    "usuario" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "fecha_envio" TEXT,
    "fecha_fin" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_equipo") REFERENCES "vlm_equipos" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_comandos_equipo_estado" ON "vlm_comandos" ("id_equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_comandos_tenant" ON "vlm_comandos" ("tenant_id");

-- --- inventarios_cabecera ---;
CREATE TABLE IF NOT EXISTS "inventarios_cabecera" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL,
    "descripcion" TEXT,
    "estado" TEXT DEFAULT 'Abierto',
    "fecha_creacion" TEXT DEFAULT (datetime('now')),
    "usuario_creacion" TEXT,
    "fecha_cierre" TEXT,
    "usuario_cierre" TEXT,
    "fecha_anulacion" TEXT,
    "usuario_anulacion" TEXT,
    "fecha_ajuste" TEXT,
    "usuario_ajuste" TEXT,
    "origen" TEXT NOT NULL DEFAULT 'manual',
    "tenant_id" INTEGER,
    UNIQUE ("numero", "tenant_id")
);
CREATE INDEX IF NOT EXISTS "idx_inventarios_cab_tenant" ON "inventarios_cabecera" ("tenant_id");
CREATE INDEX IF NOT EXISTS "idx_inventarios_cab_fecha" ON "inventarios_cabecera" ("fecha_creacion");

-- --- inventarios_detalle ---;
CREATE TABLE IF NOT EXISTS "inventarios_detalle" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_inventario" INTEGER NOT NULL,
    "id_ubicacion" INTEGER NOT NULL,
    "id_material" INTEGER NOT NULL,
    "id_contenedor" TEXT DEFAULT '',
    "lote" TEXT DEFAULT 'UNICO',
    "tipo_stock" TEXT DEFAULT 'Libre Venta',
    "stock_sistema" REAL DEFAULT 0,
    "stock_contado" REAL,
    "fecha_conteo" TEXT,
    "usuario_conteo" TEXT,
    "ajuste" REAL,
    "resultado_ajuste" TEXT,
    "tenant_id" INTEGER,
    FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_inventarios_det_tenant" ON "inventarios_detalle" ("tenant_id");

-- --- vlm_inventarios ---;
CREATE TABLE IF NOT EXISTS "vlm_inventarios" (
    "id_vlm_inventario" INTEGER PRIMARY KEY AUTOINCREMENT,
    "id_inventario" INTEGER NOT NULL,
    "numero" TEXT NOT NULL,
    "equipo" TEXT NOT NULL,
    "estado" TEXT NOT NULL DEFAULT 'Pendiente',
    "usuario_creacion" TEXT,
    "fecha_creacion" TEXT NOT NULL DEFAULT (datetime('now')),
    "boca" INTEGER,
    "usuario_plc" TEXT,
    "id_detalle_en_curso" INTEGER,
    "estacion_en_curso" INTEGER,
    "aviso" TEXT,
    "tenant_id" INTEGER,
    UNIQUE ("id_inventario"),
    FOREIGN KEY ("id_inventario") REFERENCES "inventarios_cabecera" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS "idx_vlm_inventarios_equipo_estado" ON "vlm_inventarios" ("equipo", "estado");
CREATE INDEX IF NOT EXISTS "idx_vlm_inventarios_tenant" ON "vlm_inventarios" ("tenant_id");

-- --- Datos iniciales ---;

INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Venta', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Reposicion', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Muestra', 1);
INSERT OR IGNORE INTO "clases_pedido" ("nombre", "activo") VALUES ('Devolucion', 1);


-- === FIN DEL SCRIPT ===;
-- Schema generado para engine: sqlite;
