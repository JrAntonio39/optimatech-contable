/**
 * Servicio de Catálogo de Cuentas.
 * Endpoints reales del backend FastAPI (app/routers/cuentas.py).
 */
import { api } from './api.js'

export const cuentasService = {
  /** Todas las cuentas (217). Acepta { nivel: 1-5, q: 'texto' } */
  listar: (params = {}) => {
    const qs = new URLSearchParams()
    if (params.nivel) qs.set('nivel', params.nivel)
    if (params.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return api.get(`/api/cuentas${suffix}`)
  },

  /** Solo cuentas de mayor (nivel 3, las del Manual). */
  mayor: () => api.get('/api/cuentas/mayor'),

  /** Detalle de una cuenta + sus hijas. Ej: '1.1.1' */
  detalle: codigo => api.get(`/api/cuentas/${encodeURIComponent(codigo)}`),

  /** Crea una cuenta raíz estándar o una subcuenta con código generado por el backend. */
  crear: data => api.post('/api/cuentas', data),

  /** Actualiza nombre, naturaleza y manual descriptivo sin alterar el código o jerarquía. */
  actualizar: (codigo, data) => api.put(`/api/cuentas/${encodeURIComponent(codigo)}`, data),

  /** Elimina una cuenta solo si no tiene subcuentas ni referencias. */
  eliminar: codigo => api.del(`/api/cuentas/${encodeURIComponent(codigo)}`)
}
