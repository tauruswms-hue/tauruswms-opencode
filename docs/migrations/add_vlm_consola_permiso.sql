-- engine: mysql
-- db: admin
-- Consola del VLM (/vlm/consola/*): a los roles que ven VLM / Carruseles; mandar ordenes al equipo
-- (/vlm/comando/*) y asignar el LED de los compartimentos (/vlm/indicador/*), a los que pueden
-- modificar los equipos. Idempotente.
INSERT INTO roles_rutas (rol, ruta)
SELECT r.rol, n.ruta
FROM roles_rutas r
JOIN (SELECT '/vlm/consola/*' AS ruta, '/vlm' AS requiere
      UNION ALL SELECT '/vlm/comando/*', '/vlm/guardar'
      UNION ALL SELECT '/vlm/indicador/*', '/vlm/guardar') n ON n.requiere = r.ruta
WHERE NOT EXISTS (SELECT 1 FROM roles_rutas rr2 WHERE rr2.rol = r.rol AND rr2.ruta = n.ruta);
