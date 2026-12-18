-- db: admin
-- Registrar el picking de un pedido en Trabajo (/pedidos/preparacion/*, punto G2): se otorga
-- a los roles que ya podían preparar pedidos desde la consola. Idempotente.
-- SQL estándar, válido en los 4 engines.
INSERT INTO roles_rutas (rol, ruta)
SELECT rol, '/pedidos/preparacion/*'
FROM roles_rutas
WHERE ruta = '/pedidos/preparar_masivo'
  AND NOT EXISTS (
      SELECT 1 FROM roles_rutas rr2
      WHERE rr2.rol = roles_rutas.rol AND rr2.ruta = '/pedidos/preparacion/*'
  );
