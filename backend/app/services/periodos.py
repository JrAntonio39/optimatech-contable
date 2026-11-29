from datetime import date

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


def validar_periodo_fecha(db: Session, periodo_id: int, fecha: date):
    """Valida que el ejercicio y el subperíodo mensual acepten movimientos."""
    periodo = db.execute(
        text("SELECT * FROM periodo_contable WHERE id=:id FOR SHARE"), {"id": periodo_id}
    ).mappings().first()
    if not periodo:
        raise HTTPException(400, "El período contable no existe")
    if periodo["estado"] != "ABIERTO":
        raise HTTPException(400, f"El ejercicio {periodo['anio']} está cerrado")
    if not periodo["fecha_inicio"] <= fecha <= periodo["fecha_fin"]:
        raise HTTPException(400, "La fecha está fuera del período contable seleccionado")

    mes = db.execute(
        text("""SELECT fecha_inicio, fecha_fin, estado FROM periodo_contable_mes
                WHERE periodo_id=:periodo AND mes=:mes FOR SHARE"""),
        {"periodo": periodo_id, "mes": fecha.month},
    ).mappings().first()
    if not mes:
        raise HTTPException(409, "Faltan los subperíodos mensuales. Ejecute la migración de períodos mensuales.")
    if not mes["fecha_inicio"] <= fecha <= mes["fecha_fin"]:
        raise HTTPException(400, "La fecha está fuera del rango habilitado para ese mes")
    if mes["estado"] != "ABIERTO":
        raise HTTPException(400, f"El mes {fecha.month:02d}/{periodo['anio']} está cerrado")
    return periodo


def resolver_periodo_fecha(db: Session, fecha: date, periodo_id: int | None = None):
    """Asigna la fecha a su ejercicio y valida que ejercicio y mes estén abiertos.

    `periodo_id` se acepta para clientes antiguos; si llega, debe corresponder
    a la fecha. Los formularios nuevos pueden enviar solo la fecha.
    """
    if periodo_id is None:
        periodos = db.execute(
            text("""SELECT id FROM periodo_contable
                     WHERE fecha_inicio <= :fecha AND fecha_fin >= :fecha
                     ORDER BY id"""),
            {"fecha": fecha},
        ).mappings().all()
        if not periodos:
            raise HTTPException(400, f"No existe un ejercicio contable que incluya la fecha {fecha}")
        if len(periodos) > 1:
            raise HTTPException(409, f"La fecha {fecha} coincide con más de un ejercicio contable")
        periodo_id = periodos[0]["id"]
    return validar_periodo_fecha(db, periodo_id, fecha)
