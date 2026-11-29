-- Permiso específico para consultar la balanza ajustada.
-- Administrador, Contador y Auditor la pueden ver; Auditor no recibe permisos de edición.
BEGIN;

INSERT INTO public.permiso (codigo, nombre, modulo, accion, descripcion)
VALUES (
    'reportes.balanza_ajustada',
    'Reportes · Balanza ajustada',
    'reportes',
    'balanza_ajustada',
    'Consultar los saldos luego de asientos de ajuste vigentes'
)
ON CONFLICT (codigo) DO UPDATE
   SET descripcion = EXCLUDED.descripcion;

DELETE FROM public.rol_permiso rp
USING public.rol r, public.permiso p
WHERE rp.rol_id = r.id
  AND rp.permiso_id = p.id
  AND p.codigo = 'reportes.balanza_ajustada'
  AND r.codigo NOT IN ('admin', 'contador', 'auditor');

INSERT INTO public.rol_permiso (rol_id, permiso_id)
SELECT r.id, p.id
  FROM public.rol r
  JOIN public.permiso p ON p.codigo = 'reportes.balanza_ajustada'
 WHERE r.codigo IN ('admin', 'contador', 'auditor')
ON CONFLICT DO NOTHING;

COMMIT;
