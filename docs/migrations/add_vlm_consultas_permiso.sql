-- engine: mysql
-- db: admin
-- VLM fases 4 y 5: consultas del equipo (/vlm/consultas/*) a quien ve VLM / Carruseles; mover entre
-- compartimentos (/vlm/mover/*) a quien confirma OMC; inventario del VLM (/vlm/inventario*) a quien ve
-- o crea inventarios; migracion desde VICS y puesta en marcha (/vlm/migracion/*) a quien configura los
-- equipos (/vlm/guardar). Idempotente.
INSERT INTO roles_rutas (rol, ruta)
SELECT DISTINCT r.rol, n.ruta
FROM roles_rutas r
JOIN (SELECT '/vlm/consultas/*' AS ruta, '/vlm' AS requiere
      UNION ALL SELECT '/vlm/mover/*', '/omc/confirmar/*'
      UNION ALL SELECT '/vlm/inventario', '/inventario'
      UNION ALL SELECT '/vlm/inventario/ver/*', '/inventario'
      UNION ALL SELECT '/vlm/inventario/crear', '/inventario/crear'
      UNION ALL SELECT '/vlm/inventario/equipo/*', '/inventario/crear'
      UNION ALL SELECT '/vlm/migracion/*', '/vlm/guardar') n ON n.requiere = r.ruta
WHERE NOT EXISTS (SELECT 1 FROM roles_rutas rr2 WHERE rr2.rol = r.rol AND rr2.ruta = n.ruta);
