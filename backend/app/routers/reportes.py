from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Optional
from datetime import date
from app.database import get_db
from app.models.auth import Usuario
from app.routers.auth import require_permission

router = APIRouter(prefix="/api/reportes", tags=["Reportes"])


def _periodo_filtro(periodo_id: Optional[int], db: Session, mes: Optional[int] = None):
    """Valida el ejercicio/mes y devuelve condición SQL y parámetros."""
    if periodo_id is None:
        if mes is not None:
            raise HTTPException(400, "Selecciona un ejercicio para filtrar por mes")
        return "", {}
    per = db.execute(
        text("SELECT id, anio FROM periodo_contable WHERE id=:i"),
        {"i": periodo_id},
    ).mappings().first()
    if not per:
        raise HTTPException(400, f"Periodo {periodo_id} no existe")
    cond = "AND a.periodo_id = :p"
    params = {"p": periodo_id}
    if mes is not None:
        if mes < 1 or mes > 12:
            raise HTTPException(400, "El mes debe estar entre 1 y 12")
        subperiodo = db.execute(
            text("SELECT fecha_inicio, fecha_fin FROM periodo_contable_mes WHERE periodo_id=:p AND mes=:m"),
            {"p": periodo_id, "m": mes},
        ).mappings().first()
        if not subperiodo:
            raise HTTPException(404, "El mes seleccionado no existe en el ejercicio")
        cond += " AND a.fecha BETWEEN :mes_inicio AND :mes_fin"
        params.update({"mes_inicio": subperiodo["fecha_inicio"], "mes_fin": subperiodo["fecha_fin"]})
    return cond, params


@router.get("/mayor", summary="Libro Mayor: totales por cuenta hoja con movimiento")
def libro_mayor(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
    periodo_id: Optional[int] = Query(None, description="Filtrar por periodo"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Filtrar por mes del ejercicio"),
    q: Optional[str] = Query(None, description="Buscar por código o nombre"),
):
    cond_p, par = _periodo_filtro(periodo_id, db, mes)
    cond_q = ""
    if q:
        cond_q = "AND (c.codigo ILIKE :q OR c.nombre ILIKE :q)"
        par["q"] = f"%{q}%"
    rows = db.execute(
        text(f"""
        SELECT c.codigo, c.nombre, c.naturaleza,
               COALESCE(SUM(d.debe),0) AS total_debe,
               COALESCE(SUM(d.haber),0) AS total_haber,
               COALESCE(SUM(d.debe - d.haber),0) AS saldo
          FROM catalogo_cuenta c
          JOIN detalle_asiento d ON d.cuenta_codigo = c.codigo
          JOIN asiento a ON a.id = d.asiento_id AND a.estado = 'VIGENTE'
         WHERE NOT EXISTS (SELECT 1 FROM catalogo_cuenta h WHERE h.codigo_padre = c.codigo)
           {cond_p} {cond_q}
         GROUP BY c.codigo, c.nombre, c.naturaleza
         ORDER BY c.codigo
        """),
        par,
    ).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        r["total_debe"] = float(r["total_debe"])
        r["total_haber"] = float(r["total_haber"])
        r["saldo"] = float(r["saldo"])
        out.append(r)
    return {"total": len(out), "periodo_id": periodo_id, "mes": mes, "cuentas": out}


@router.get("/mayor/{codigo}", summary="Movimientos de una cuenta (mayorización)")
def mayor_cuenta(
    codigo: str,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
    periodo_id: Optional[int] = Query(None, description="Filtrar por periodo"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Filtrar por mes del ejercicio"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    cta = db.execute(
        text("SELECT codigo, nombre, naturaleza FROM catalogo_cuenta WHERE codigo=:c"),
        {"c": codigo},
    ).mappings().first()
    if not cta:
        raise HTTPException(404, f"Cuenta {codigo} no encontrada")
    cond_p, par = _periodo_filtro(periodo_id, db, mes)
    par["c"] = codigo
    base_from = """
          FROM detalle_asiento d
          JOIN asiento a ON a.id = d.asiento_id AND a.estado = 'VIGENTE'
         WHERE d.cuenta_codigo = :c
    """
    params = dict(par)
    params["c"] = codigo
    cond_saldo_anterior = cond_p
    if mes is not None:
        # Incluye meses anteriores y movimientos previos de la página actual.
        # El comparador de tupla posterior limita el saldo a lo anterior al folio.
        cond_saldo_anterior = "AND a.periodo_id = :p"
    agregados = db.execute(
        text(f"""
        SELECT COUNT(*) AS total,
               COALESCE(SUM(d.debe),0) AS total_debe,
               COALESCE(SUM(d.haber),0) AS total_haber
        {base_from} {cond_p}
        """),
        params,
    ).mappings().first()
    movs = db.execute(
        text(f"""
        WITH pagina AS (
            SELECT d.id AS movimiento_id, a.id AS asiento_id, a.fecha,
                   a.codigo AS folio, a.concepto, a.tipo,
                   d.debe, d.haber, d.descripcion
            {base_from} {cond_p}
             ORDER BY a.fecha, a.id, d.id
             LIMIT :lim OFFSET :off
        ), saldo_anterior AS (
            SELECT COALESCE(SUM(d.debe - d.haber), 0) AS saldo
            {base_from} {cond_saldo_anterior}
             AND (a.fecha, a.id, d.id) < (
                 SELECT p.fecha, p.asiento_id, p.movimiento_id
                   FROM pagina p
                  ORDER BY p.fecha, p.asiento_id, p.movimiento_id
                  LIMIT 1
             )
        )
        SELECT p.movimiento_id, p.asiento_id, p.fecha, p.folio, p.concepto, p.tipo,
               p.debe, p.haber, p.descripcion,
               s.saldo + SUM(p.debe - p.haber) OVER (
                   ORDER BY p.fecha, p.asiento_id, p.movimiento_id
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ) AS saldo_acumulado
          FROM pagina p
          CROSS JOIN saldo_anterior s
         ORDER BY p.fecha, p.asiento_id, p.movimiento_id
        """),
        {**params, "lim": limit, "off": offset},
    ).mappings().all()
    lineas = []
    for m in movs:
        m = dict(m)
        m["debe"] = float(m["debe"])
        m["haber"] = float(m["haber"])
        m["saldo_acumulado"] = round(float(m["saldo_acumulado"]), 2)
        lineas.append(m)
    debe = round(float(agregados["total_debe"]), 2)
    haber = round(float(agregados["total_haber"]), 2)
    saldo_final = round(debe - haber, 2)
    if mes is not None:
        saldo_final = round(float(db.execute(
            text("""SELECT COALESCE(SUM(d.debe - d.haber), 0)
                     FROM detalle_asiento d
                     JOIN asiento a ON a.id=d.asiento_id AND a.estado='VIGENTE'
                    WHERE d.cuenta_codigo=:c AND a.periodo_id=:p AND a.fecha<=:mes_fin"""),
            params,
        ).scalar_one()), 2)
    return {
        "cuenta": dict(cta),
        "periodo_id": periodo_id,
        "mes": mes,
        "movimientos": lineas,
        "total_debe": debe,
        "total_haber": haber,
        "saldo_final": saldo_final,
        "total_movimientos": int(agregados["total"]),
        "limit": limit,
        "offset": offset,
    }


@router.get("/asiento/{asiento_id}", summary="Detalle de asiento desde reportes")
def detalle_asiento_reporte(
    asiento_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
):
    cab = db.execute(
        text("SELECT * FROM asiento WHERE id=:i"), {"i": asiento_id}
    ).mappings().first()
    if not cab:
        raise HTTPException(404, f"Asiento {asiento_id} no encontrado")
    lineas = db.execute(
        text("""
            SELECT d.id, d.cuenta_codigo, c.nombre AS cuenta_nombre,
                   d.debe, d.haber, d.descripcion
              FROM detalle_asiento d
              JOIN catalogo_cuenta c ON c.codigo=d.cuenta_codigo
             WHERE d.asiento_id=:i
             ORDER BY d.id
        """),
        {"i": asiento_id},
    ).mappings().all()
    debe = round(sum(float(l["debe"]) for l in lineas), 2)
    haber = round(sum(float(l["haber"]) for l in lineas), 2)
    return {
        "asiento": dict(cab),
        "detalles": [dict(l) for l in lineas],
        "total_debe": debe,
        "total_haber": haber,
        "estado_partida": "CUADRADO" if debe == haber else "DESCUADRADO",
    }


@router.get("/balanza", summary="Balanza de comprobación antes de ajustes y cierres")
def balanza(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
    periodo_id: Optional[int] = Query(None, description="Filtrar por periodo"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Filtrar por mes del ejercicio"),
):
    cond_p, par = _periodo_filtro(periodo_id, db, mes)
    if mes is not None:
        # La balanza seleccionada por mes es acumulada desde el inicio del
        # ejercicio hasta ese corte; así conserva los saldos de meses previos.
        cond_p = "AND a.periodo_id = :p AND a.fecha <= :fecha_corte"
        par["fecha_corte"] = par["mes_fin"]
        par.pop("mes_inicio", None)
        par.pop("mes_fin", None)
    rows = db.execute(
        text(f"""
        SELECT c.codigo, c.nombre,
               COALESCE(SUM(d.debe),0) AS sumas_debe,
               COALESCE(SUM(d.haber),0) AS sumas_haber,
               CASE WHEN COALESCE(SUM(d.debe - d.haber),0) > 0
                    THEN COALESCE(SUM(d.debe - d.haber),0) ELSE 0 END AS saldo_deudor,
               CASE WHEN COALESCE(SUM(d.debe - d.haber),0) < 0
                    THEN ABS(COALESCE(SUM(d.debe - d.haber),0)) ELSE 0 END AS saldo_acreedor
          FROM catalogo_cuenta c
          JOIN detalle_asiento d ON d.cuenta_codigo = c.codigo
          JOIN asiento a ON a.id = d.asiento_id AND a.estado = 'VIGENTE'
         WHERE a.tipo NOT IN ('AJUSTE', 'CIERRE')
           AND NOT EXISTS (
                   SELECT 1 FROM catalogo_cuenta hija WHERE hija.codigo_padre = c.codigo
               ) {cond_p}
         GROUP BY c.codigo, c.nombre
        HAVING COALESCE(SUM(d.debe),0) + COALESCE(SUM(d.haber),0) > 0
         ORDER BY c.codigo
        """),
        par,
    ).mappings().all()
    lineas = []
    for r in rows:
        r = dict(r)
        for k in ("sumas_debe", "sumas_haber", "saldo_deudor", "saldo_acreedor"):
            r[k] = float(r[k])
        lineas.append(r)
    totales = {
        k: round(sum(l[k] for l in lineas), 2)
        for k in ("sumas_debe", "sumas_haber", "saldo_deudor", "saldo_acreedor")
    }
    lineas_jerarquicas = _agregar_subtotales_catalogo(db, lineas)
    return {
        "total": len(lineas_jerarquicas),
        "total_detalle": len(lineas),
        "periodo_id": periodo_id,
        "mes": mes,
        "lineas": lineas_jerarquicas,
        "totales": totales,
        "cuadrada": round(totales["sumas_debe"] - totales["sumas_haber"], 2) == 0
        and round(totales["saldo_deudor"] - totales["saldo_acreedor"], 2) == 0,
    }


@router.get("/balanza-ajustada", summary="Balanza de comprobación ajustada")
def balanza_ajustada(
    periodo_id: int = Query(..., description="Ejercicio contable"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Corte mensual acumulado"),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "balanza_ajustada")),
):
    """Compara saldos previos a ajustes con los saldos luego de ajustes vigentes.

    Los asientos de cierre se excluyen: la balanza ajustada corresponde a la
    etapa previa al cierre contable.
    """
    cond_p, params = _periodo_filtro(periodo_id, db, mes)
    if mes is not None:
        # El corte mensual mantiene acumulados los saldos del ejercicio.
        cond_p = "AND a.periodo_id = :p AND a.fecha <= :fecha_corte"
        params["fecha_corte"] = params.pop("mes_fin")
        params.pop("mes_inicio", None)

    hay_ajustes = db.execute(
        text(f"""SELECT EXISTS (
                    SELECT 1 FROM asiento a
                     WHERE a.estado = 'VIGENTE' AND a.tipo = 'AJUSTE' {cond_p}
                )"""),
        params,
    ).scalar_one()
    if not hay_ajustes:
        return {
            "periodo_id": periodo_id,
            "mes": mes,
            "hay_ajustes": False,
            "total": 0,
            "lineas": [],
            "totales": {"sumas_debe": 0, "sumas_haber": 0, "saldo_deudor": 0, "saldo_acreedor": 0},
            "cuadrada": True,
        }

    rows = db.execute(
        text(f"""
        WITH saldos AS (
          SELECT c.codigo, c.nombre,
                 COALESCE(SUM(d.debe) FILTER (WHERE a.tipo NOT IN ('AJUSTE', 'CIERRE')), 0) AS debe_antes,
                 COALESCE(SUM(d.haber) FILTER (WHERE a.tipo NOT IN ('AJUSTE', 'CIERRE')), 0) AS haber_antes,
                 COALESCE(SUM(d.debe) FILTER (WHERE a.tipo <> 'CIERRE'), 0) AS sumas_debe,
                 COALESCE(SUM(d.haber) FILTER (WHERE a.tipo <> 'CIERRE'), 0) AS sumas_haber
            FROM catalogo_cuenta c
            JOIN detalle_asiento d ON d.cuenta_codigo = c.codigo
            JOIN asiento a ON a.id = d.asiento_id AND a.estado = 'VIGENTE'
           WHERE NOT EXISTS (
                     SELECT 1 FROM catalogo_cuenta hija WHERE hija.codigo_padre = c.codigo
                 ) {cond_p}
           GROUP BY c.codigo, c.nombre
        ),
        variaciones AS (
          SELECT codigo, nombre, sumas_debe, sumas_haber,
                 (debe_antes - haber_antes) AS saldo_antes,
                 (sumas_debe - sumas_haber) AS saldo_ajustado
            FROM saldos
        )
        SELECT codigo, nombre, sumas_debe, sumas_haber,
               CASE WHEN saldo_ajustado > 0 THEN saldo_ajustado ELSE 0 END AS saldo_deudor,
               CASE WHEN saldo_ajustado < 0 THEN ABS(saldo_ajustado) ELSE 0 END AS saldo_acreedor,
               saldo_antes, saldo_ajustado,
               CASE WHEN ROUND(saldo_ajustado - saldo_antes, 2) > 0 THEN 'M+'
                    WHEN ROUND(saldo_ajustado - saldo_antes, 2) < 0 THEN 'M-'
                    ELSE NULL END AS movimiento_ajuste,
               ROUND(saldo_ajustado - saldo_antes, 2) AS variacion_saldo
          FROM variaciones
         WHERE ROUND(saldo_ajustado, 2) <> 0
         ORDER BY codigo
        """),
        params,
    ).mappings().all()

    lineas = []
    for row in rows:
        linea = dict(row)
        for key in ("sumas_debe", "sumas_haber", "saldo_deudor", "saldo_acreedor", "saldo_antes", "saldo_ajustado", "variacion_saldo"):
            linea[key] = round(float(linea[key] or 0), 2)
        lineas.append(linea)
    totales = {
        key: round(sum(line[key] for line in lineas), 2)
        for key in ("sumas_debe", "sumas_haber", "saldo_deudor", "saldo_acreedor")
    }
    lineas_jerarquicas = _agregar_subtotales_catalogo(db, lineas, ajustada=True)
    return {
        "periodo_id": periodo_id,
        "mes": mes,
        "hay_ajustes": True,
        "total": len(lineas_jerarquicas),
        "total_detalle": len(lineas),
        "lineas": lineas_jerarquicas,
        "totales": totales,
        "cuadrada": round(totales["sumas_debe"] - totales["sumas_haber"], 2) == 0
        and round(totales["saldo_deudor"] - totales["saldo_acreedor"], 2) == 0,
    }


def _agregar_subtotales_catalogo(db: Session, detalle: list[dict], ajustada: bool = False):
    """Incluye agrupadoras con subtotales; los totales generales siguen siendo de hojas."""
    cuentas = db.execute(
        text("SELECT codigo, nombre, nivel, codigo_padre FROM catalogo_cuenta ORDER BY codigo")
    ).mappings().all()
    por_codigo = {cuenta["codigo"]: dict(cuenta) for cuenta in cuentas}
    hijos = {cuenta["codigo"] for cuenta in cuentas if cuenta["codigo_padre"]}
    acumulados = {}
    metricas = ["sumas_debe", "sumas_haber"]
    if ajustada:
        metricas += ["saldo_antes", "saldo_ajustado", "variacion_saldo"]

    for linea in detalle:
        codigo = linea["codigo"]
        cuenta = por_codigo.get(codigo)
        while cuenta:
            if int(cuenta["nivel"]) < 3:
                break
            acumulado = acumulados.setdefault(cuenta["codigo"], {
                "codigo": cuenta["codigo"],
                "nombre": cuenta["nombre"],
                "codigo_padre": cuenta["codigo_padre"],
                "nivel": cuenta["nivel"],
                "tipo_linea": "RESUMEN" if cuenta["codigo"] in hijos else "DETALLE",
                **{metrica: 0.0 for metrica in metricas},
            })
            for metrica in metricas:
                acumulado[metrica] += float(linea.get(metrica, 0) or 0)
            cuenta = por_codigo.get(cuenta["codigo_padre"])

    resultado = []
    for codigo in sorted(acumulados):
        linea = acumulados[codigo]
        for metrica in metricas:
            linea[metrica] = round(linea[metrica], 2)
        saldo = linea["saldo_ajustado"] if ajustada else linea["sumas_debe"] - linea["sumas_haber"]
        linea["saldo_deudor"] = round(max(saldo, 0), 2)
        linea["saldo_acreedor"] = round(max(-saldo, 0), 2)
        if ajustada:
            variacion = linea["variacion_saldo"]
            linea["movimiento_ajuste"] = "M+" if variacion > 0 else "M-" if variacion < 0 else None
        resultado.append(linea)
    return resultado


def _saldos_nivel3(clase: str, db: Session, cond_p: str, par: dict):
    """Saldos de cuentas de mayor (nivel 3) de una clase, agregando sus hojas.

    clase: '1'..'7'. Devuelve lista {codigo, nombre, rubro, debe, haber}.
    """
    params = dict(par)
    params["pat"] = f"{clase}.%"
    rows = db.execute(
        text(f"""
        SELECT c.codigo, c.nombre, c.codigo_padre AS rubro,
               COALESCE(SUM(d.debe),0) AS debe,
               COALESCE(SUM(d.haber),0) AS haber
          FROM catalogo_cuenta c
          JOIN detalle_asiento d
            ON d.cuenta_codigo = c.codigo OR d.cuenta_codigo LIKE c.codigo || '.%'
          JOIN asiento a ON a.id = d.asiento_id AND a.estado = 'VIGENTE'
         WHERE c.nivel = 3 AND c.codigo LIKE :pat {cond_p}
         GROUP BY c.codigo, c.nombre, c.codigo_padre
        HAVING COALESCE(SUM(d.debe),0) + COALESCE(SUM(d.haber),0) > 0
         ORDER BY c.codigo
        """),
        params,
    ).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        r["debe"] = float(r["debe"])
        r["haber"] = float(r["haber"])
        out.append(r)
    return out


@router.get("/resultados", summary="Estado de resultados de varios pasos")
def resultados(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
    periodo_id: Optional[int] = Query(None, description="Filtrar por periodo"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Filtrar por mes del ejercicio"),
    hasta: Optional[date] = Query(None, description="Fecha de corte acumulada dentro del ejercicio"),
):
    if mes is not None and hasta is not None:
        raise HTTPException(400, "Usa mes o fecha de corte, no ambos")
    cond_p, par = _periodo_filtro(periodo_id, db, mes)
    if hasta is not None:
        if periodo_id is None:
            raise HTTPException(400, "Selecciona un ejercicio para indicar fecha de corte")
        cond_p += " AND a.fecha <= :fecha_corte"
        par["fecha_corte"] = hasta

    ing = _saldos_nivel3("5", db, cond_p, par)
    lineas_ing = [
        {"codigo": l["codigo"], "nombre": l["nombre"],
         "total": round(l["haber"] - l["debe"], 2)}
        for l in ing
    ]
    total_ing = round(sum(l["total"] for l in lineas_ing), 2)

    gas = _saldos_nivel3("4", db, cond_p, par)
    lineas_gas = [
        {"codigo": l["codigo"], "nombre": l["nombre"],
         "total": round(l["debe"] - l["haber"], 2)}
        for l in gas
    ]
    total_gas = round(sum(l["total"] for l in lineas_gas), 2)

    # En el catálogo OptimaTech, las cuentas de nivel 3 bajo 4.1.1 y 4.1.2
    # representan costos directos; 4.1.3 y 4.1.4 gastos de operación; 4.1.5
    # y 4.1.6 gastos financieros y otros. La clase 5.1 agrupa ingresos
    # operacionales y 5.2 otros ingresos.
    def seccion(lineas, prefijos):
        incluidas = [l for l in lineas if l["codigo"].startswith(prefijos)]
        return {
            "total": round(sum(l["total"] for l in incluidas), 2),
            "lineas": incluidas,
        }

    ingresos_operacionales = seccion(lineas_ing, ("5.1",))
    otros_ingresos = {
        "total": round(total_ing - ingresos_operacionales["total"], 2),
        "lineas": [l for l in lineas_ing if not l["codigo"].startswith("5.1")],
    }
    costos_ventas = seccion(lineas_gas, ("4.1.1", "4.1.2"))
    gastos_operacionales = seccion(lineas_gas, ("4.1.3", "4.1.4"))
    gastos_financieros = seccion(lineas_gas, ("4.1.5",))
    otros_gastos = {
        "total": round(
            total_gas - costos_ventas["total"] - gastos_operacionales["total"] - gastos_financieros["total"],
            2,
        ),
        "lineas": [
            l for l in lineas_gas
            if not l["codigo"].startswith(("4.1.1", "4.1.2", "4.1.3", "4.1.4", "4.1.5"))
        ],
    }

    utilidad_bruta = round(ingresos_operacionales["total"] - costos_ventas["total"], 2)
    utilidad_operativa = round(utilidad_bruta - gastos_operacionales["total"], 2)
    utilidad = round(
        utilidad_operativa + otros_ingresos["total"] - gastos_financieros["total"] - otros_gastos["total"],
        2,
    )
    resultado = "UTILIDAD" if utilidad > 0 else ("PERDIDA" if utilidad < 0 else "EQUILIBRIO")
    return {
        "periodo_id": periodo_id,
        "mes": mes,
        # Se conservan estos campos para los consumidores existentes del reporte.
        "ingresos": {"total": total_ing, "lineas": lineas_ing},
        "gastos": {"total": total_gas, "lineas": lineas_gas},
        "ingresos_operacionales": ingresos_operacionales,
        "costos_ventas": costos_ventas,
        "utilidad_bruta": utilidad_bruta,
        "gastos_operacionales": gastos_operacionales,
        "utilidad_operativa": utilidad_operativa,
        "otros_ingresos": otros_ingresos,
        "gastos_financieros": gastos_financieros,
        "otros_gastos": otros_gastos,
        "utilidad_neta": utilidad,
        "resultado": resultado,
    }


@router.get("/balance-general", summary="Balance General (1 = 2 + 3 + resultado)")
def balance_general(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("reportes", "ver")),
    periodo_id: Optional[int] = Query(None, description="Filtrar por periodo"),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Ver saldos al cierre del mes"),
):
    # El Balance General es una fotografía a la fecha de cierre: debe conservar
    # los saldos anteriores. Si hay una apertura vigente, esta reemplaza los
    # períodos anteriores como saldo inicial; desde ella se suman los demás
    # movimientos hasta el cierre seleccionado. Sin apertura, se acumula el
    # historial completo hasta esa fecha.
    if periodo_id is None:
        periodo = db.execute(
            text("""
                SELECT id, anio, fecha_fin
                  FROM periodo_contable
                 ORDER BY fecha_fin DESC, id DESC
                 LIMIT 1
            """)
        ).mappings().first()
    else:
        periodo = db.execute(
            text("""
                SELECT id, anio, fecha_fin
                  FROM periodo_contable
                 WHERE id = :id
            """),
            {"id": periodo_id},
        ).mappings().first()
        if not periodo:
            raise HTTPException(400, f"Periodo {periodo_id} no existe")

    if periodo and mes is not None:
        subperiodo = db.execute(
            text("SELECT fecha_fin FROM periodo_contable_mes WHERE periodo_id=:p AND mes=:m"),
            {"p": periodo["id"], "m": mes},
        ).mappings().first()
        if not subperiodo:
            raise HTTPException(404, "El mes seleccionado no existe en el ejercicio")
        periodo = {**dict(periodo), "fecha_fin": subperiodo["fecha_fin"]}

    apertura = None
    if periodo:
        apertura = db.execute(
            text("""
                SELECT a.id, a.fecha
                  FROM asiento a
                 WHERE a.tipo = 'APERTURA'
                   AND a.estado = 'VIGENTE'
                   AND a.fecha <= :fecha_fin
                 ORDER BY a.fecha DESC, a.id DESC
                 LIMIT 1
            """),
            {"fecha_fin": periodo["fecha_fin"]},
        ).mappings().first()

    if periodo and apertura:
        cond_p = """AND a.fecha <= :fecha_fin
                      AND (a.id = :apertura_id OR
                           (a.tipo <> 'APERTURA' AND a.fecha >= :fecha_apertura))"""
        par = {
            "fecha_fin": periodo["fecha_fin"],
            "apertura_id": apertura["id"],
            "fecha_apertura": apertura["fecha"],
        }
    elif periodo:
        cond_p = "AND a.fecha <= :fecha_fin"
        par = {"fecha_fin": periodo["fecha_fin"]}
    else:
        # Instalación sin períodos contables todavía.
        cond_p, par = "AND 1 = 0", {}

    def seccion(clase: str, signo: int):
        """signo +1: saldo = debe-haber (Activo). -1: saldo = haber-debe."""
        saldos = _saldos_nivel3(clase, db, cond_p, par)
        por_rubro: dict = {}
        for l in saldos:
            s = round(signo * (l["debe"] - l["haber"]), 2)
            rub = por_rubro.setdefault(
                l["rubro"],
                {"codigo": l["rubro"], "nombre": "", "saldo": 0.0, "lineas": []},
            )
            rub["lineas"].append({"codigo": l["codigo"], "nombre": l["nombre"], "saldo": s})
            rub["saldo"] = round(rub["saldo"] + s, 2)
        nombres = {
            r["codigo"]: r["nombre"]
            for r in db.execute(
                text("SELECT codigo, nombre FROM catalogo_cuenta WHERE nivel = 2")
            ).mappings().all()
        }
        rubros = []
        for cod in sorted(por_rubro):
            por_rubro[cod]["nombre"] = nombres.get(cod, "")
            rubros.append(por_rubro[cod])
        return rubros, round(sum(r["saldo"] for r in rubros), 2)

    rub_act, tot_act = seccion("1", +1)
    rub_pas, tot_pas = seccion("2", -1)
    rub_pat, tot_pat_rub = seccion("3", -1)

    # Se invoca el manejador directamente, sin pasar por FastAPI. Por eso hay
    # que anular explícitamente `mes`: su valor por defecto sería Query(None),
    # que no es None y activaría la validación de mes + fecha de corte.
    res = resultados(
        db=db,
        user=user,
        periodo_id=periodo["id"],
        mes=None,
        hasta=periodo["fecha_fin"],
    ) if periodo else {"utilidad_neta": 0.0}
    utilidad = res["utilidad_neta"]
    tot_pat = round(tot_pat_rub + utilidad, 2)
    tot_pas_pat = round(tot_pas + tot_pat, 2)
    diferencia = round(tot_act - tot_pas_pat, 2)
    return {
        "periodo_id": periodo["id"] if periodo else None,
        "mes": mes,
        "fecha_corte": str(periodo["fecha_fin"]) if periodo else None,
        "fecha_apertura": str(apertura["fecha"]) if apertura else None,
        "activo": {"total": tot_act, "rubros": rub_act},
        "pasivo": {"total": tot_pas, "rubros": rub_pas},
        "patrimonio": {
            "total": tot_pat,
            "rubros": rub_pat,
            "resultado_ejercicio": utilidad,
        },
        "total_pasivo_patrimonio": tot_pas_pat,
        "cuadrado": diferencia == 0,
        "diferencia": diferencia,
    }
