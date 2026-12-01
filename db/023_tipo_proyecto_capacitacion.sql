-- Agrega capacitación como categoría de trabajo para proyectos tecnológicos.
BEGIN;

ALTER TABLE public.proyecto
    DROP CONSTRAINT IF EXISTS proyecto_tipo_check;

ALTER TABLE public.proyecto
    ADD CONSTRAINT proyecto_tipo_check
    CHECK (tipo IN (
        'CCTV', 'DESARROLLO', 'CAPACITACION', 'HOSTING',
        'SOPORTE', 'LICENCIAS', 'EQUIPO', 'OTRO'
    ));

COMMIT;
