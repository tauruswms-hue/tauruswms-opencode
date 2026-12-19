-- engine: mysql
-- db: admin
-- Generar las ubicaciones de un VLM o carrusel (/ubicaciones/generar): se otorga a los roles que ya
-- podían dar de alta ubicaciones. Idempotente.
INSERT INTO roles_rutas (rol, ruta)
SELECT rol, '/ubicaciones/generar'
FROM roles_rutas
WHERE ruta = '/ubicaciones/guardar'
  AND NOT EXISTS (
      SELECT 1 FROM roles_rutas rr2
      WHERE rr2.rol = roles_rutas.rol AND rr2.ruta = '/ubicaciones/generar'
  );
