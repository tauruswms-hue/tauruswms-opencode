-- engine: mysql
-- db: wms
-- VLM fase 2 (modules/vlm_guardado_plc.py): el guardado de una recepcion lo puede manejar el PLC.
-- boca que usa (NULL = manual), que hace el boton Validar (caja | vaciar), quien lo inicio,
-- renglon en curso con la estacion donde esta su bandeja (LED encendido) y el ultimo aviso.
ALTER TABLE vlm_guardados
    ADD COLUMN boca INT NULL AFTER fecha_confirmacion,
    ADD COLUMN modo_validar VARCHAR(10) NULL AFTER boca,
    ADD COLUMN usuario_plc VARCHAR(100) NULL AFTER modo_validar,
    ADD COLUMN id_detalle_en_curso INT NULL AFTER usuario_plc,
    ADD COLUMN estacion_en_curso INT NULL AFTER id_detalle_en_curso,
    ADD COLUMN aviso VARCHAR(500) NULL AFTER estacion_en_curso;
