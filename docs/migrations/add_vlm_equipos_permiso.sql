-- engine: mysql
-- db: admin
-- VLM / Carruseles (/vlm): la consulta, a los roles que ven Tipos de almacenamiento; guardar, eliminar
-- y probar la conexión, a los que pueden modificarlos. Idempotente.
INSERT INTO roles_rutas (rol, ruta)
SELECT r.rol, n.ruta
FROM roles_rutas r
JOIN (SELECT '/vlm' AS ruta, '/tipos-almacenamiento' AS requiere
      UNION ALL SELECT '/vlm/guardar', '/tipos-almacenamiento/guardar'
      UNION ALL SELECT '/vlm/eliminar/*', '/tipos-almacenamiento/guardar'
      UNION ALL SELECT '/vlm/probar/*', '/tipos-almacenamiento/guardar') n ON n.requiere = r.ruta
WHERE NOT EXISTS (SELECT 1 FROM roles_rutas rr2 WHERE rr2.rol = r.rol AND rr2.ruta = n.ruta);
