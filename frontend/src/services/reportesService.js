/**
 * Servicio de reportes contables (solo lectura).
 * Backend: app/routers/reportes.py
 */
import { api } from './api.js'

export const reportesService = {
  /** Libro Mayor: totales por cuenta hoja con movimiento. Acepta { periodo_id, q } */
  libroMayor: (params = {}) => {
    const qs = new URLSearchParams()
    if (params.periodo_id) qs.set('periodo_id', params.periodo_id)
    if (params.mes) qs.set('mes', params.mes)
    if (params.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return api.get(`/api/reportes/mayor${suffix}`)
  },

  /** Movimientos paginados de una cuenta (mayorización con saldo acumulado). */
  mayorCuenta: (codigo, periodoId, limit = 50, offset = 0, mes = null) => {
    const qs = new URLSearchParams({ limit, offset })
    if (periodoId) qs.set('periodo_id', periodoId)
    if (mes) qs.set('mes', mes)
    return api.get(`/api/reportes/mayor/${encodeURIComponent(codigo)}?${qs.toString()}`)
  },

  /** Detalle completo del asiento enlazado desde el Libro Mayor. */
  detalleAsiento: id => api.get(`/api/reportes/asiento/${id}`),

  /** Balanza de Comprobación (cuentas de mayor, nivel 3). Acepta periodo_id. */
  balanza: (periodoId, mes = null) => {
    const qs = new URLSearchParams()
    if (periodoId) qs.set('periodo_id', periodoId)
    if (mes) qs.set('mes', mes)
    return api.get(`/api/reportes/balanza${qs.toString() ? `?${qs}` : ''}`)
  },

  /** Saldos luego de ajustes vigentes; requiere reportes.balanza_ajustada. */
  balanzaAjustada: (periodoId, mes = null) => {
    const qs = new URLSearchParams({ periodo_id: periodoId })
    if (mes) qs.set('mes', mes)
    return api.get(`/api/reportes/balanza-ajustada?${qs.toString()}`)
  },

  /** Balance General (Activo = Pasivo + Patrimonio + resultado). */
  balanceGeneral: (periodoId, mes = null) => {
    const qs = new URLSearchParams()
    if (periodoId) qs.set('periodo_id', periodoId)
    if (mes) qs.set('mes', mes)
    return api.get(`/api/reportes/balance-general${qs.toString() ? `?${qs}` : ''}`)
  },

  /** Estado de resultados de varios pasos. */
  resultados: (periodoId, mes = null) => {
    const qs = new URLSearchParams()
    if (periodoId) qs.set('periodo_id', periodoId)
    if (mes) qs.set('mes', mes)
    return api.get(`/api/reportes/resultados${qs.toString() ? `?${qs}` : ''}`)
  }
}
