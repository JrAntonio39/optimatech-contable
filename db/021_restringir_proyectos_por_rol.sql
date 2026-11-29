-- Solo Administración y Contabilidad gestionan proyectos.
-- Auditoría conserva consulta de proyectos y rentabilidad, sin permisos de cambio.
BEGIN;

DELETE FROM public.rol_permiso rp
USING public.rol r, public.permiso p
WHERE rp.rol_id = r.id
  AND rp.permiso_id = p.id
  AND r.codigo IN ('ventas', 'compras', 'planilla')
  AND p.modulo = 'proyectos';

-- Contador conserva todos los permisos de proyectos.
INSERT INTO public.rol_permiso (rol_id, permiso_id)
SELECT r.id, p.id
  FROM public.rol r
  JOIN public.permiso p ON p.modulo = 'proyectos'
 WHERE r.codigo = 'contador'
ON CONFLICT DO NOTHING;

-- Auditor solo puede consultar proyectos y su rentabilidad.
DELETE FROM public.rol_permiso rp
USING public.rol r, public.permiso p
WHERE rp.rol_id = r.id
  AND rp.permiso_id = p.id
  AND r.codigo = 'auditor'
  AND p.modulo = 'proyectos'
  AND p.accion NOT IN ('ver', 'rentabilidad');

INSERT INTO public.rol_permiso (rol_id, permiso_id)
SELECT r.id, p.id
  FROM public.rol r
  JOIN public.permiso p ON p.codigo IN ('proyectos.ver', 'proyectos.rentabilidad')
 WHERE r.codigo = 'auditor'
ON CONFLICT DO NOTHING;

UPDATE public.rol
   SET descripcion = 'Gestión contable completa, incluidos proyectos y análisis de rentabilidad'
 WHERE codigo = 'contador';

UPDATE public.rol
   SET descripcion = 'Gestiona clientes y facturas; no consulta reportes contables ni administra proyectos'
 WHERE codigo = 'ventas';

UPDATE public.rol
   SET descripcion = 'Gestiona proveedores y compras; no consulta reportes contables ni administra proyectos'
 WHERE codigo = 'compras';

UPDATE public.rol
   SET descripcion = 'Gestiona empleados y planillas; no consulta reportes contables ni administra proyectos'
 WHERE codigo = 'planilla';

UPDATE public.rol
   SET descripcion = 'Solo lectura sobre el sistema, incluidos proyectos y rentabilidad'
 WHERE codigo = 'auditor';

COMMIT;
