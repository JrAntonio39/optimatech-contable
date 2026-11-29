-- Descripciones contables detalladas para las cuentas de nivel 1 y 2.
-- Ejecutar despues de 018_manual_catalogo_cuentas.sql.
BEGIN;
UPDATE public.catalogo_cuenta SET descripcion='Representa todos los bienes o recursos propios, controlados por la sociedad como resultado de sucesos pasados y de los que la compania espera obtener en el futuro, beneficios economicos. Los activos se clasifican en dos grupos: activo corriente y activo no corriente.' WHERE codigo='1.0';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa los valores que pertenecen a la empresa, disponibles o realizables en un periodo no mayor de doce meses, contados a partir de la fecha de cierre del Balance, producto de operaciones del giro normal de la empresa. Comprende: efectivo y equivalentes de efectivo, inversiones temporales, cuentas y documentos por cobrar, estimacion para cuentas incobrables, inventarios, reserva para obsolescencia de inventarios, pagos anticipados, credito fiscal IVA y pago a cuenta de impuestos.' WHERE codigo='1.1';
UPDATE public.catalogo_cuenta SET descripcion='Concentra las cuentas que tienen alguna restriccion para su realizacion o cuyo periodo de realizacion es mayor a un ano. Incluye ademas los activos que en forma directa generan produccion a la compania o son utilizados en la operacion, y no tienen las caracteristicas para clasificarlos como Activo Corriente. Comprende: cuentas por cobrar a largo plazo, inversiones permanentes, propiedad, planta y equipo, depreciaciones acumuladas, activos por derecho de uso, activos intangibles, amortizaciones acumuladas, depositos en garantia y activo por impuestos diferidos.' WHERE codigo='1.2';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa todas las obligaciones presentes de la entidad, surgidas a raíz de sucesos pasados, al vencimiento del cual espera desprenderse de recursos que incorporan beneficios económicos.' WHERE codigo='2.0';
UPDATE public.catalogo_cuenta SET descripcion='Representan a las obligaciones presentes de la empresa que tienen una vigencia que no sobrepasa los doce meses.' WHERE codigo='2.1';
UPDATE public.catalogo_cuenta SET descripcion='Representa aquellas obligaciones adquiridas por la empresa cuya vigencia sobrepasa los doce meses.' WHERE codigo='2.2';
UPDATE public.catalogo_cuenta SET descripcion='Comprende todas aquellas obligaciones producto de haber recibido un beneficio económico antes de ser reconocido como ingreso, que deberá ser reconocido como tal en períodos futuros, hasta que se brinde completamente el servicio o la venta, según sea el caso.' WHERE codigo='2.3';
UPDATE public.catalogo_cuenta SET descripcion='El patrimonio es el residuo de los activos reconocidos menos los pasivos reconocidos. Es la parte residual de los activos de la entidad, una vez deducidos todos los pasivos; representa la inversion de los accionistas de la sociedad, las reservas, los resultados acumulados de ejercicios anteriores y los resultados del presente ejercicio.' WHERE codigo='3.0';
UPDATE public.catalogo_cuenta SET descripcion='Abarca las cuentas que forman parte del patrimonio de la empresa y que, deducidas todas aquellas partidas pertenecientes a otros propietarios o accionistas, determinan la inversion exacta de los socios.' WHERE codigo='3.1';
UPDATE public.catalogo_cuenta SET descripcion='Representan los decrementos en los beneficios económicos, producidos a lo largo del período sobre el que se informa, en forma de salidas o disminuciones del valor de los activos, o bien por la generación o aumento de los pasivos, que dan como resultado decrementos en el patrimonio, distintos de los relacionados con las distribuciones realizadas a los inversores de patrimonio.' WHERE codigo='4.0';
UPDATE public.catalogo_cuenta SET descripcion='Los Gastos son el valor de los recursos económicos consumidos por la empresa durante un período, utilizados para realizar las actividades que contribuyen a la generación de ingresos durante este período. Los Costos son el valor económico obtenido de esos recursos al venderse o cuando se desembolsan durante su elaboración.' WHERE codigo='4.1';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa las cuentas que registran los ingresos obtenidos por la empresa durante el período, derivados de sus actividades ordinarias y de otras operaciones que incrementan el resultado.' WHERE codigo='5.0';
UPDATE public.catalogo_cuenta SET descripcion='Comprende los ingresos generados directamente por el giro principal de la empresa, principalmente servicios tecnológicos, licencias, suscripciones y venta de equipo.' WHERE codigo='5.1';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa ingresos que no provienen directamente de la actividad principal de la empresa.' WHERE codigo='5.2';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa las cuentas utilizadas al cierre del período contable para trasladar y liquidar los saldos de las cuentas de ingresos, costos y gastos y determinar el resultado del ejercicio.' WHERE codigo='6.0';
UPDATE public.catalogo_cuenta SET descripcion='Comprende las cuentas transitorias utilizadas en el proceso de cierre para determinar la utilidad o pérdida del período.' WHERE codigo='6.1';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa cuentas utilizadas para controlar hechos, bienes, documentos o responsabilidades que no modifican directamente los activos, pasivos, patrimonio o resultados de la empresa.' WHERE codigo='7.0';
UPDATE public.catalogo_cuenta SET descripcion='Registra valores y bienes sujetos a control administrativo mediante cuentas de orden de naturaleza deudora.' WHERE codigo='7.1';
UPDATE public.catalogo_cuenta SET descripcion='Agrupa las contracuentas que permiten mantener la partida doble de las cuentas de orden deudoras.' WHERE codigo='7.2';
-- Mantiene la explicación de cada cuenta y agrega al final sus cuentas hijas directas.
UPDATE public.catalogo_cuenta c
SET descripcion = btrim(regexp_replace(COALESCE(c.descripcion, ''), '\s*Comprende estas cuentas:.*$', '', 'i'))
    || CASE WHEN hijos.lista IS NOT NULL THEN ' Comprende estas cuentas: ' || hijos.lista || '.' ELSE '' END
FROM (
    SELECT p.codigo, string_agg(h.codigo || ' · ' || h.nombre, '; ' ORDER BY h.codigo) AS lista
    FROM public.catalogo_cuenta p
    JOIN public.catalogo_cuenta h ON h.codigo_padre = p.codigo
    WHERE p.nivel IN (1, 2, 3)
    GROUP BY p.codigo
) hijos
WHERE c.codigo = hijos.codigo;
COMMIT;
