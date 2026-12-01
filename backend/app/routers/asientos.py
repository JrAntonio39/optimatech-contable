from fastapi import APIRouter, Depends, Query, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import date, datetime
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models.auth import Usuario
from app.routers.auth import require_permission
from app.services.auditoria import registrar
from app.services.periodos import resolver_periodo_fecha, validar_periodo_fecha

router = APIRouter(prefix="/api/asientos", tags=["Asientos"])

TIPOS = ("APERTURA", "DIARIO", "AJUSTE", "CIERRE")


class LineaIn(BaseModel):
    cuenta_codigo: str = Field(..., max_length=20)
    debe: float = Field(0, ge=0)
    haber: float = Field(0, ge=0)
    descripcion: Optional[str] = None


class AsientoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha: date
    concepto: str = Field(..., min_length=3)
    tipo: str = Field("DIARIO")
    periodo_id: Optional[int] = None
    sucursal_id: Optional[int] = None
    detalles: list[LineaIn]


class AnulacionIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=500)
    fecha_reversion: date
    periodo_id: Optional[int] = None


def _totales(detalles):
    debe = round(sum(float(d.debe or 0) for d in detalles), 2)
    haber = round(sum(float(d.haber or 0) for d in detalles), 2)
    return debe, haber


@router.get("", summary="Lista asientos con sus totales")
def listar_asientos(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "ver")),
    tipo: str = Query(None, description="APERTURA | DIARIO | AJUSTE | CIERRE"),
    periodo_id: int = Query(None),
    sucursal_id: int = Query(None),
    estado: str = Query(None, description="PENDIENTE | VIGENTE | ANULADO | RECHAZADO"),
    asiento_id: int = Query(None),
    desde: date = Query(None),
    hasta: date = Query(None),
):
    query = """
        SELECT a.id, a.codigo, a.fecha, a.concepto, a.tipo, a.periodo_id, a.reverso_de_id,
               p.anio AS periodo_anio, p.estado AS periodo_estado, a.sucursal_id, a.estado,
               COALESCE(SUM(d.debe),0) AS total_debe, COALESCE(SUM(d.haber),0) AS total_haber
        FROM asiento a
        JOIN periodo_contable p ON p.id = a.periodo_id
        LEFT JOIN detalle_asiento d ON d.asiento_id = a.id
    """
    conds, params = [], {}
    if estado:
        if estado not in ("PENDIENTE", "VIGENTE", "ANULADO", "RECHAZADO"):
            raise HTTPException(400, "Estado inválido")
        conds.append("a.estado = :estado")
        params["estado"] = estado
    if asiento_id:
        conds.append("a.id = :asiento_id")
        params["asiento_id"] = asiento_id
    if tipo:
        if tipo not in TIPOS:
            raise HTTPException(400, f"Tipo inválido. Use: {', '.join(TIPOS)}")
        conds.append("a.tipo = :tipo")
        params["tipo"] = tipo
    if periodo_id:
        conds.append("a.periodo_id = :p")
        params["p"] = periodo_id
    if sucursal_id:
        conds.append("a.sucursal_id = :s")
        params["s"] = sucursal_id
    if desde and hasta and desde > hasta:
        raise HTTPException(400, "La fecha inicial no puede ser posterior a la fecha final")
    if desde:
        conds.append("a.fecha >= :desde")
        params["desde"] = desde
    if hasta:
        conds.append("a.fecha <= :hasta")
        params["hasta"] = hasta
    if conds:
        query += " WHERE " + " AND ".join(conds)
    query += " GROUP BY a.id, p.anio, p.estado ORDER BY a.fecha, a.id"
    rows = db.execute(text(query), params).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        r["total_debe"] = float(r["total_debe"])
        r["total_haber"] = float(r["total_haber"])
        r["estado_partida"] = "CUADRADO" if r["total_debe"] == r["total_haber"] else "DESCUADRADO"
        out.append(r)
    return {"total": len(out), "asientos": out}


@router.get("/totales", summary="Totales calculados (vista v_asiento_totales)")
def totales_asientos(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "ver")),
):
    rows = db.execute(text("SELECT * FROM v_asiento_totales ORDER BY codigo")).mappings().all()
    return {"total": len(rows), "totales": [dict(r) for r in rows]}


@router.get("/pendientes", summary="Asientos en estado PENDIENTE (por aprobar)")
def listar_pendientes(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "ver")),
    periodo_id: Optional[int] = Query(None),
):
    cond = ""
    params = {}
    if periodo_id:
        cond = "AND a.periodo_id = :p"
        params["p"] = periodo_id
    rows = db.execute(
        text(f"""
        SELECT a.id, a.codigo, a.fecha, a.concepto, a.tipo, a.estado,
               a.periodo_id, a.sucursal_id, a.creado_en,
               COALESCE(SUM(d.debe),0) AS total_debe,
               COALESCE(SUM(d.haber),0) AS total_haber
          FROM asiento a
          LEFT JOIN detalle_asiento d ON d.asiento_id = a.id
         WHERE a.estado = 'PENDIENTE' {cond}
         GROUP BY a.id
         ORDER BY a.fecha, a.id
        """),
        params,
    ).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        r["total_debe"] = float(r["total_debe"])
        r["total_haber"] = float(r["total_haber"])
        r["estado_partida"] = "CUADRADO" if r["total_debe"] == r["total_haber"] else "DESCUADRADO"
        out.append(r)
    return {"total": len(out), "asientos": out}


@router.get("/{asiento_id}", summary="Detalle de un asiento con sus líneas")
def detalle_asiento(
    asiento_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "ver")),
):
    cab = db.execute(text("SELECT * FROM asiento WHERE id=:i"), {"i": asiento_id}).mappings().first()
    if not cab:
        raise HTTPException(404, f"Asiento {asiento_id} no encontrado")
    lineas = db.execute(
        text("SELECT d.id, d.cuenta_codigo, c.nombre AS cuenta_nombre, d.debe, d.haber, d.descripcion FROM detalle_asiento d JOIN catalogo_cuenta c ON c.codigo=d.cuenta_codigo WHERE d.asiento_id=:i ORDER BY d.id"),
        {"i": asiento_id},
    ).mappings().all()
    debe = round(sum(float(l["debe"]) for l in lineas), 2)
    haber = round(sum(float(l["haber"]) for l in lineas), 2)
    return {"asiento": dict(cab), "detalles": [dict(l) for l in lineas], "total_debe": debe, "total_haber": haber,
            "estado_partida": "CUADRADO" if debe == haber else "DESCUADRADO"}


@router.delete("/{asiento_id}", status_code=204, summary="Eliminar un asiento pendiente")
def eliminar_asiento(
    asiento_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "eliminar")),
):
    asiento = db.execute(
        text("SELECT * FROM asiento WHERE id=:id FOR UPDATE"), {"id": asiento_id}
    ).mappings().first()
    if not asiento:
        raise HTTPException(404, "Asiento no encontrado")
    if asiento["estado"] != "PENDIENTE":
        raise HTTPException(409, "Solo se pueden eliminar asientos pendientes; los contabilizados se corrigen mediante anulación.")

    validar_periodo_fecha(db, asiento["periodo_id"], asiento["fecha"])
    # Asientos creados desde facturas, compras o planillas se gestionan desde su módulo.
    for tabla, etiqueta in (("factura", "factura"), ("compra", "compra"), ("planilla", "planilla")):
        if db.execute(text(f"SELECT 1 FROM {tabla} WHERE asiento_id=:id LIMIT 1"), {"id": asiento_id}).first():
            raise HTTPException(409, f"Este asiento pertenece a una {etiqueta}; elimínala o corrígela desde su módulo.")
    if db.execute(text("SELECT to_regclass('public.planilla_pago')")).scalar() and db.execute(
        text("SELECT 1 FROM planilla_pago WHERE asiento_id=:id LIMIT 1"), {"id": asiento_id}
    ).first():
        raise HTTPException(409, "Este asiento pertenece a un pago de planilla y no se puede eliminar desde el libro diario.")

    lineas = db.execute(
        text("SELECT cuenta_codigo, debe, haber, descripcion FROM detalle_asiento WHERE asiento_id=:id ORDER BY id"),
        {"id": asiento_id},
    ).mappings().all()
    try:
        registrar(
            db, user, "asientos", "asiento", "eliminar",
            registro_id=asiento_id, registro_codigo=asiento["codigo"],
            datos_antes={"asiento": dict(asiento), "detalles": [dict(linea) for linea in lineas]},
        )
        db.execute(text("DELETE FROM asiento WHERE id=:id"), {"id": asiento_id})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "No se puede eliminar el asiento porque otra operación lo está utilizando.")
    except Exception:
        db.rollback()
        raise
    return Response(status_code=204)


@router.post("", status_code=201, summary="Registrar asiento: DIARIO se contabiliza al guardar; apertura, ajuste y cierre requieren aprobación")
def crear_asiento(
    data: AsientoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "crear")),
):
    if data.tipo not in TIPOS:
        raise HTTPException(400, f"Tipo inválido. Use: {', '.join(TIPOS)}")
    if len(data.detalles) < 2:
        raise HTTPException(400, "El asiento necesita al menos 2 líneas")

    per = resolver_periodo_fecha(db, data.fecha, data.periodo_id)
    periodo_id = per["id"]

    if data.sucursal_id:
        suc = db.execute(text("SELECT id FROM sucursal WHERE id=:i"), {"i": data.sucursal_id}).first()
        if not suc:
            raise HTTPException(400, f"Sucursal {data.sucursal_id} no existe")

    if data.tipo == "APERTURA":
        ya = db.execute(text("SELECT 1 FROM asiento WHERE tipo='APERTURA' AND periodo_id=:p AND estado IN ('PENDIENTE','VIGENTE')"), {"p": periodo_id}).first()
        if ya:
            raise HTTPException(409, "Ya existe un asiento de APERTURA vigente en este periodo")

    for idx, lin in enumerate(data.detalles, start=1):
        debe, haber = float(lin.debe or 0), float(lin.haber or 0)
        if debe < 0 or haber < 0:
            raise HTTPException(400, f"Línea {idx}: debe y haber no pueden ser negativos")
        if not ((debe > 0 and haber == 0) or (haber > 0 and debe == 0)):
            raise HTTPException(400, f"Línea {idx} ({lin.cuenta_codigo}): cargue solo debe o solo haber, no ambos ni cero")
        cta = db.execute(text("SELECT codigo FROM catalogo_cuenta WHERE codigo=:c"), {"c": lin.cuenta_codigo}).first()
        if not cta:
            raise HTTPException(400, f"Línea {idx}: la cuenta {lin.cuenta_codigo} no existe en el catálogo")
        hijo = db.execute(text("SELECT 1 FROM catalogo_cuenta WHERE codigo_padre=:c LIMIT 1"), {"c": lin.cuenta_codigo}).first()
        if hijo:
            raise HTTPException(400, f"Línea {idx}: la cuenta {lin.cuenta_codigo} es de agrupación, use una subcuenta hoja")

    debe, haber = _totales(data.detalles)
    if debe != haber:
        raise HTTPException(400, f"Partida descuadrada: debe {debe} != haber {haber}")
    if debe == 0:
        raise HTTPException(400, "El asiento no puede ser de valor cero")

    nxt = db.execute(text("SELECT COALESCE(MAX(id),0)+1 AS n FROM asiento")).mappings().first()["n"]
    codigo = f"AST-{per['anio']}-{int(nxt):04d}"
    requiere_aprobacion = data.tipo != "DIARIO"
    estado_inicial = "PENDIENTE" if requiere_aprobacion else "VIGENTE"

    try:
        res = db.execute(
            text("""INSERT INTO asiento
                (codigo, fecha, concepto, tipo, periodo_id, sucursal_id, estado, creado_por, aprobado_por, aprobado_en)
                VALUES (:c,:f,:co,:t,:p,:s,:estado,:u,NULL,NULL) RETURNING id"""),
            {"c": codigo, "f": data.fecha, "co": data.concepto.strip(), "t": data.tipo,
             "p": periodo_id, "s": data.sucursal_id, "u": user.id, "estado": estado_inicial},
        )
        nuevo_id = res.mappings().first()["id"]
        for lin in data.detalles:
            db.execute(
                text("INSERT INTO detalle_asiento (asiento_id, cuenta_codigo, debe, haber, descripcion) VALUES (:a,:c,:d,:h,:desc)"),
                {"a": nuevo_id, "c": lin.cuenta_codigo, "d": float(lin.debe or 0), "h": float(lin.haber or 0), "desc": lin.descripcion},
            )
        registrar(
            db, user, "asientos", "asiento", "crear", registro_id=nuevo_id,
            registro_codigo=codigo,
            descripcion=(f"Registró el asiento {codigo}; se contabilizó automáticamente"
                         if not requiere_aprobacion else f"Registró el asiento {codigo} para aprobación"),
            datos_despues={"codigo": codigo, "estado": estado_inicial, "debe": debe, "haber": haber},
        )
        db.commit()
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"No se pudo guardar el asiento: {e}")

    respuesta = detalle_asiento(nuevo_id, db)
    respuesta["estado"] = estado_inicial
    respuesta["msg"] = (
        f"Asiento {codigo} contabilizado. No requiere aprobación adicional."
        if not requiere_aprobacion else
        f"Asiento {codigo} registrado como PENDIENTE. Requiere aprobación para contabilizarse."
    )
    return respuesta


@router.post("/{asiento_id}/aprobar", summary="Aprobar un asiento pendiente")
def aprobar_asiento(
    asiento_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "aprobar")),
):
    row = db.execute(text("SELECT id, codigo, estado, periodo_id, fecha FROM asiento WHERE id=:id FOR UPDATE"), {"id": asiento_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Asiento no encontrado")
    if row["estado"] != "PENDIENTE":
        raise HTTPException(409, "Solo se pueden aprobar asientos pendientes")
    validar_periodo_fecha(db, row["periodo_id"], row["fecha"])
    tot = db.execute(
        text("SELECT COALESCE(SUM(debe),0) debe, COALESCE(SUM(haber),0) haber FROM detalle_asiento WHERE asiento_id=:id"),
        {"id": asiento_id},
    ).mappings().first()
    if round(float(tot["debe"]), 2) != round(float(tot["haber"]), 2) or float(tot["debe"]) <= 0:
        raise HTTPException(409, "El asiento no cuadra y no se puede aprobar")
    db.execute(
        text("UPDATE asiento SET estado='VIGENTE', aprobado_por=:u, aprobado_en=:now WHERE id=:id"),
        {"u": user.id, "now": datetime.utcnow(), "id": asiento_id},
    )
    # Sincroniza el documento auxiliar que originó el asiento.
    for table, state, module, code_column in (
        ("factura", "VIGENTE", "facturas", "numero"),
        ("compra", "VIGENTE", "compras", "numero"),
        ("planilla", "CONTABILIZADA", "planilla", "codigo"),
    ):
        source = db.execute(
            # El asiento es la fuente de verdad al aprobar: si el documento
            # quedó con un estado auxiliar desactualizado, sincronízalo igual.
            text(f"SELECT id,{code_column} AS codigo,estado FROM {table} WHERE asiento_id=:id AND estado IN ('BORRADOR','PENDIENTE','APROBADA') FOR UPDATE"),
            {"id": asiento_id},
        ).mappings().first()
        if source:
            db.execute(text(f"UPDATE {table} SET estado=:estado WHERE id=:id"), {"estado": state, "id": source["id"]})
            registrar(db, user, module, table, "contabilizar", registro_id=source["id"],
                      registro_codigo=source["codigo"], datos_antes={"estado": source["estado"]},
                      datos_despues={"estado": state, "asiento_id": asiento_id})
    # La tabla de pagos se agrega con la migración opcional 003; la aprobación
    # de asientos manuales debe seguir funcionando si esa migración no existe.
    payment = None
    if db.execute(text("SELECT to_regclass('public.planilla_pago')")).scalar():
        payment = db.execute(
            text("SELECT id,planilla_id,monto,estado FROM planilla_pago WHERE asiento_id=:id FOR UPDATE"),
            {"id": asiento_id},
        ).mappings().first()
    if payment:
        db.execute(text("UPDATE planilla_pago SET estado='PAGADA' WHERE id=:id"), {"id": payment["id"]})
        db.execute(text("UPDATE planilla SET estado='PAGADA' WHERE id=:id AND estado='CONTABILIZADA'"), {"id": payment["planilla_id"]})
        registrar(db, user, "planilla", "planilla_pago", "pagar", registro_id=payment["planilla_id"],
                  datos_antes={"estado": payment["estado"]},
                  datos_despues={"estado": "PAGADA", "monto": str(payment["monto"]), "asiento_id": asiento_id})
    registrar(db, user, "asientos", "asiento", "aprobar", registro_id=asiento_id,
              registro_codigo=row["codigo"], descripcion=f"Aprobó el asiento {row['codigo']}",
              datos_antes={"estado": "PENDIENTE"}, datos_despues={"estado": "VIGENTE", "codigo": row["codigo"]})
    db.commit()
    return detalle_asiento(asiento_id, db)


class RechazoIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=500)


@router.post("/{asiento_id}/rechazar", summary="Rechazar un asiento pendiente")
def rechazar_asiento(
    asiento_id: int,
    data: RechazoIn,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "aprobar")),
):
    original = db.execute(
        text("SELECT id,codigo,concepto,estado,periodo_id,fecha FROM asiento WHERE id=:id FOR UPDATE"),
        {"id": asiento_id},
    ).mappings().first()
    if not original:
        raise HTTPException(404, "Asiento no encontrado")
    if original["estado"] != "PENDIENTE":
        raise HTTPException(409, "Solo se pueden rechazar asientos pendientes; los vigentes se anulan con una reversión")

    validar_periodo_fecha(db, original["periodo_id"], original["fecha"])
    motivo = data.motivo.strip()
    if len(motivo) < 5:
        raise HTTPException(400, "Escriba un motivo de rechazo de al menos 5 caracteres")
    try:
        payment = None
        if db.execute(text("SELECT to_regclass('public.planilla_pago')")).scalar():
            payment = db.execute(
                text("SELECT id,planilla_id,monto,estado FROM planilla_pago WHERE asiento_id=:id FOR UPDATE"),
                {"id": asiento_id},
            ).mappings().first()

        if payment:
            db.execute(text("UPDATE planilla_pago SET estado='CANCELADA' WHERE id=:id"), {"id": payment["id"]})
            registrar(db, user, "planilla", "planilla_pago", "rechazar", registro_id=payment["planilla_id"],
                      datos_antes={"estado": payment["estado"]},
                      datos_despues={"estado": "CANCELADA", "asiento_id": asiento_id, "motivo": motivo})
        else:
            source = db.execute(
                text("SELECT id,codigo,estado FROM planilla WHERE asiento_id=:id AND estado='APROBADA' FOR UPDATE"),
                {"id": asiento_id},
            ).mappings().first()
            if source:
                db.execute(text("UPDATE planilla SET estado='BORRADOR',asiento_id=NULL,aprobado_por=NULL,aprobado_en=NULL WHERE id=:id"),
                           {"id": source["id"]})
                registrar(db, user, "planilla", "planilla", "rechazar_asiento", registro_id=source["id"],
                          registro_codigo=source["codigo"], datos_antes={"estado": "APROBADA"},
                          datos_despues={"estado": "BORRADOR", "motivo": motivo})
            else:
                for table, code_column, module in (("factura", "numero", "facturas"), ("compra", "numero", "compras")):
                    document = db.execute(
                        text(f"SELECT id,{code_column} AS codigo,estado FROM {table} WHERE asiento_id=:id AND estado='PENDIENTE' FOR UPDATE"),
                        {"id": asiento_id},
                    ).mappings().first()
                    if document:
                        db.execute(text(f"UPDATE {table} SET estado='ANULADA',motivo_anulacion=:motivo WHERE id=:id"),
                                   {"id": document["id"], "motivo": motivo})
                        registrar(db, user, module, table, "rechazar_asiento", registro_id=document["id"],
                                  registro_codigo=document["codigo"], datos_antes={"estado": "PENDIENTE"},
                                  datos_despues={"estado": "ANULADA", "motivo": motivo})
                        break

        db.execute(
            text("UPDATE asiento SET estado='RECHAZADO',motivo_rechazo=:motivo,rechazado_por=:user,rechazado_en=:now WHERE id=:id"),
            {"motivo": motivo, "user": user.id, "now": datetime.utcnow(), "id": asiento_id},
        )
        registrar(db, user, "asientos", "asiento", "rechazar", registro_id=asiento_id,
                  registro_codigo=original["codigo"], descripcion=motivo,
                  datos_antes={"estado": "PENDIENTE"}, datos_despues={"estado": "RECHAZADO", "motivo": motivo})
        db.commit()
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(500, f"No se pudo rechazar el asiento: {exc}")
    return {"id": asiento_id, "codigo": original["codigo"], "estado": "RECHAZADO", "motivo": motivo}


@router.post("/{asiento_id}/anular", summary="Anular asiento con contrapartida y motivo")
def anular_asiento(
    asiento_id: int,
    data: AnulacionIn,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_permission("asientos", "anular")),
):
    original = db.execute(
        text("SELECT * FROM asiento WHERE id=:id FOR UPDATE"), {"id": asiento_id}
    ).mappings().first()
    if not original:
        raise HTTPException(404, "Asiento no encontrado")
    if original["estado"] != "VIGENTE":
        raise HTTPException(409, "Solo se pueden anular asientos vigentes")
    if original["reverso_de_id"] is not None:
        raise HTTPException(
            409,
            "No se puede anular una reversión. Si necesitas corregirla, registra un asiento de ajuste.",
        )
    periodo = resolver_periodo_fecha(db, data.fecha_reversion, data.periodo_id)
    periodo_id = periodo["id"]

    lineas = db.execute(
        text("SELECT cuenta_codigo, debe, haber, descripcion FROM detalle_asiento WHERE asiento_id=:id ORDER BY id"),
        {"id": asiento_id},
    ).mappings().all()
    next_id = db.execute(text("SELECT nextval(pg_get_serial_sequence('asiento','id')) AS id")).mappings().first()["id"]
    codigo = f"REV-{periodo['anio']}-{int(next_id):04d}"
    try:
        nuevo = db.execute(
            text("""
                INSERT INTO asiento
                    (codigo, fecha, concepto, tipo, periodo_id, sucursal_id, estado,
                     creado_por, aprobado_por, aprobado_en, reverso_de_id)
                VALUES (:codigo, :fecha, :concepto, 'AJUSTE', :periodo, :sucursal, 'VIGENTE',
                        :usuario, :usuario, :ahora, :original)
                RETURNING id
            """),
            {"codigo": codigo, "fecha": data.fecha_reversion,
             "concepto": f"Reversión de {original['codigo']}: {data.motivo.strip()}",
             "periodo": periodo_id, "sucursal": original["sucursal_id"],
             "usuario": user.id, "ahora": datetime.utcnow(), "original": asiento_id},
        ).mappings().first()
        reversal_id = nuevo["id"]
        for lin in lineas:
            db.execute(
                text("INSERT INTO detalle_asiento (asiento_id, cuenta_codigo, debe, haber, descripcion) VALUES (:a,:c,:d,:h,:desc)"),
                {"a": reversal_id, "c": lin["cuenta_codigo"], "d": lin["haber"], "h": lin["debe"], "desc": f"Reversión: {lin['descripcion'] or original['concepto']}"},
            )
        db.execute(
            text("UPDATE asiento SET estado='ANULADO', anulado_por=:u, anulado_en=:now, motivo_anulacion=:motivo WHERE id=:id"),
            {"u": user.id, "now": datetime.utcnow(), "motivo": data.motivo.strip(), "id": asiento_id},
        )
        registrar(db, user, "asientos", "asiento", "anular", registro_id=asiento_id,
                  registro_codigo=original["codigo"], descripcion=data.motivo.strip(),
                  datos_antes={"estado": "VIGENTE", "codigo": original["codigo"]},
                  datos_despues={"estado": "ANULADO", "reverso_id": reversal_id, "reverso_codigo": codigo})
        registrar(db, user, "asientos", "asiento", "reversar", registro_id=reversal_id,
                  registro_codigo=codigo, descripcion=data.motivo.strip(),
                  datos_despues={"estado": "VIGENTE", "reverso_de_id": asiento_id, "codigo": codigo})
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, f"No se pudo anular el asiento: {exc}")
    return {"anulado": detalle_asiento(asiento_id, db), "reversion": detalle_asiento(reversal_id, db)}
