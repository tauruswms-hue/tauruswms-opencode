-- engine: mysql
-- db: admin
-- Picking en VLM (/vlm/picking*): verlo, a los roles que ven VLM / Carruseles o preparan pedidos;
-- crearlo, tomar, usar el equipo y anularlo, a los que preparan pedidos (/pedidos/preparacion/*).
-- Idempotente.
INSERT INTO roles_rutas (rol, ruta)
SELECT DISTINCT r.rol, n.ruta
FROM roles_rutas r
JOIN (SELECT '/vlm/picking' AS ruta, '/vlm' AS requiere
      UNION ALL SELECT '/vlm/picking/ver/*', '/vlm'
      UNION ALL SELECT '/vlm/picking', '/pedidos/preparacion/*'
      UNION ALL SELECT '/vlm/picking/ver/*', '/pedidos/preparacion/*'
      UNION ALL SELECT '/vlm/picking/crear', '/pedidos/preparacion/*'
      UNION ALL SELECT '/vlm/picking/tomar/*', '/pedidos/preparacion/*'
      UNION ALL SELECT '/vlm/picking/equipo/*', '/pedidos/preparacion/*'
      UNION ALL SELECT '/vlm/picking/anular/*', '/pedidos/preparacion/*') n ON n.requiere = r.ruta
WHERE NOT EXISTS (SELECT 1 FROM roles_rutas rr2 WHERE rr2.rol = r.rol AND rr2.ruta = n.ruta);
