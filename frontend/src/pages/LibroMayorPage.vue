<template>
  <q-page padding>
    <div class="row items-center q-mb-md">
      <q-btn v-if="filtroPeriodo" flat icon="arrow_back" label="Períodos" @click="volverPeriodos" class="q-mr-sm" />
      <div class="text-h5">Libro Mayor</div>
      <q-badge color="primary" class="q-ml-sm">{{ total }} cuenta(s)</q-badge>
      <q-space />
      <q-btn v-if="filtroPeriodo && auth.tienePermiso('reportes.crear')" flat icon="table_view" label="Excel" @click="exportar" />
      <q-btn v-if="filtroPeriodo && auth.tienePermiso('reportes.crear')" flat icon="picture_as_pdf" label="PDF" @click="exportarPdf" />
    </div>

    <q-banner v-if="error" class="bg-red-1 text-red q-mb-md" rounded>
      {{ error }}
    </q-banner>

    <PeriodoSelector v-if="!filtroPeriodo" :periodos="periodos" @select="seleccionarPeriodo" />
    <template v-else>
    <div class="row q-col-gutter-md q-mb-md">
      <div class="col-12 col-md-4">
        <MesReporteSelector v-model="filtroMes" :meses="periodoSeleccionado?.meses || []" @update:model-value="recargarTodo" />
      </div>
      <div class="col-12 col-md-8">
        <q-input
          v-model="busqueda"
          label="Buscar cuenta"
          outlined
          dense
          clearable
          debounce="400"
          @update:model-value="cargarResumen"
        >
          <template #append>
            <q-icon name="search" />
          </template>
        </q-input>
      </div>
    </div>

    <div class="text-subtitle1 q-mb-sm">Saldos por cuenta</div>
    <q-table
      :rows="cuentas"
      :columns="columnas"
      row-key="codigo"
      :loading="cargando"
      :pagination="{ rowsPerPage: 15 }"
      :rows-per-page-options="[10, 15, 30, 0]"
      no-data-label="Sin movimientos en el periodo"
    >
      <template #body="props">
        <q-tr :props="props">
          <q-td auto-width>
            <q-btn
              dense
              flat
              round
              :icon="cuentasAbiertas[props.row.codigo] ? 'expand_less' : 'expand_more'"
              :aria-label="cuentasAbiertas[props.row.codigo] ? 'Ocultar movimientos' : 'Ver movimientos'"
              @click="alternarCuenta(props.row.codigo)"
            />
          </q-td>
          <q-td
            v-for="col in props.cols.filter(c => c.name !== 'expand')"
            :key="col.name"
            :props="props"
          >
            {{ col.value }}
          </q-td>
        </q-tr>
        <q-tr v-if="cuentasAbiertas[props.row.codigo]" :props="props">
          <q-td colspan="100%">
            <div class="text-subtitle2 q-mb-sm">
              Movimientos de {{ props.row.codigo }} — {{ props.row.nombre }}
            </div>
            <div v-if="cargandoDetalles[props.row.codigo]" class="row items-center q-pa-md">
              <q-spinner color="primary" size="22px" />
              <span class="q-ml-sm">Cargando movimientos…</span>
            </div>
            <template v-else-if="detalles[props.row.codigo]">
              <div class="text-caption text-grey-7 q-mb-xs">
                Mostrando {{ detalles[props.row.codigo].movimientos.length }} de
                {{ detalles[props.row.codigo].total_movimientos }} movimientos
              </div>
              <q-markup-table flat bordered dense separator="horizontal" class="movimientos-cuenta">
                <thead>
                  <tr>
                    <th class="text-left">Fecha</th>
                    <th class="text-left">N.º de asiento</th>
                    <th class="text-left">Concepto</th>
                    <th class="text-center">Tipo</th>
                    <th class="text-right">Debe</th>
                    <th class="text-right">Haber</th>
                    <th class="text-right">Saldo</th>
                  </tr>
                </thead>
                <tbody>
                  <template v-for="mov in detalles[props.row.codigo].movimientos" :key="mov.movimiento_id">
                    <tr>
                      <td>{{ mov.fecha }}</td>
                      <td>
                        <q-btn
                          flat
                          dense
                          no-caps
                          color="primary"
                          :label="mov.folio"
                          :icon-right="asientosAbiertos[claveAsiento(props.row.codigo, mov.asiento_id)] ? 'expand_less' : 'open_in_new'"
                          @click.stop="alternarAsiento(props.row.codigo, mov.asiento_id)"
                        >
                          <q-tooltip>Abrir detalle del asiento</q-tooltip>
                        </q-btn>
                      </td>
                      <td>{{ mov.concepto }}</td>
                      <td class="text-center">{{ mov.tipo }}</td>
                      <td class="text-right">{{ fmt(mov.debe) }}</td>
                      <td class="text-right">{{ fmt(mov.haber) }}</td>
                      <td class="text-right">{{ fmt(mov.saldo_acumulado) }}</td>
                    </tr>
                    <tr v-if="asientosAbiertos[claveAsiento(props.row.codigo, mov.asiento_id)]">
                      <td colspan="7">
                        <div class="mayor-asiento-detalle q-pa-sm" :class="$q.dark.isActive ? 'mayor-asiento-detalle--dark' : 'mayor-asiento-detalle--light'">
                        <div v-if="cargandoAsientos[mov.asiento_id]" class="row items-center q-pa-sm">
                          <q-spinner size="20px" color="primary" />
                          <span class="q-ml-sm">Cargando asiento…</span>
                        </div>
                        <div v-else-if="detallesAsientos[mov.asiento_id]">
                          <div class="text-subtitle2 q-mb-xs">
                            {{ detallesAsientos[mov.asiento_id].asiento.codigo }} ·
                            {{ detallesAsientos[mov.asiento_id].asiento.concepto }}
                          </div>
                          <q-list dense bordered separator class="mayor-asiento-list" :class="$q.dark.isActive ? 'mayor-asiento-list--dark' : ''">
                            <q-item v-for="linea in detallesAsientos[mov.asiento_id].detalles" :key="linea.id">
                              <q-item-section>
                                <q-item-label>{{ linea.cuenta_codigo }} · {{ linea.cuenta_nombre }}</q-item-label>
                                <q-item-label v-if="linea.descripcion" caption>{{ linea.descripcion }}</q-item-label>
                              </q-item-section>
                              <q-item-section side>
                                <span v-if="Number(linea.debe) > 0">Debe {{ fmt(linea.debe) }}</span>
                                <span v-else>Haber {{ fmt(linea.haber) }}</span>
                              </q-item-section>
                            </q-item>
                          </q-list>
                          <div class="row q-gutter-sm q-mt-xs">
                            <q-chip color="blue-1">Debe: {{ fmt(detallesAsientos[mov.asiento_id].total_debe) }}</q-chip>
                            <q-chip color="orange-1">Haber: {{ fmt(detallesAsientos[mov.asiento_id].total_haber) }}</q-chip>
                          </div>
                        </div>
                        </div>
                      </td>
                    </tr>
                  </template>
                  <tr v-if="!detalles[props.row.codigo].movimientos.length">
                    <td colspan="7" class="text-center text-grey">Sin movimientos para esta cuenta en el período</td>
                  </tr>
                </tbody>
              </q-markup-table>
              <div class="row items-center q-gutter-sm q-mt-sm">
                <q-chip color="blue-1">Debe: {{ fmt(detalles[props.row.codigo].total_debe) }}</q-chip>
                <q-chip color="orange-1">Haber: {{ fmt(detalles[props.row.codigo].total_haber) }}</q-chip>
                <q-chip color="green-3">Saldo: {{ fmt(detalles[props.row.codigo].saldo_final) }}</q-chip>
                <q-space />
                <q-btn
                  v-if="detalles[props.row.codigo].movimientos.length < detalles[props.row.codigo].total_movimientos"
                  outline
                  dense
                  color="primary"
                  label="Cargar 50 más"
                  :loading="cargandoMas[props.row.codigo]"
                  @click="cargarMas(props.row.codigo)"
                />
              </div>
            </template>
          </q-td>
        </q-tr>
      </template>
    </q-table>
    </template>
  </q-page>
</template>

<script setup>
import { useAuthStore } from '@/stores/auth.js'
import { ref, computed, onMounted } from 'vue'
import { reportesService } from '@/services/reportesService.js'
import { asientosService } from '@/services/asientosService.js'
import { descargarExcel, imprimirReporte } from '@/utils/exportacion.js'
import PeriodoSelector from '@/components/PeriodoSelector.vue'
import MesReporteSelector from '@/components/MesReporteSelector.vue'

const auth = useAuthStore()
const cuentas = ref([])
const detalles = ref({})
const cuentasAbiertas = ref({})
const cargandoDetalles = ref({})
const cargandoMas = ref({})
const asientosAbiertos = ref({})
const detallesAsientos = ref({})
const cargandoAsientos = ref({})
const periodos = ref([])
const filtroPeriodo = ref(null)
const filtroMes = ref(null)
const periodoSeleccionado = computed(() => periodos.value.find(p => p.id === filtroPeriodo.value) || null)
const nombresMeses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
const busqueda = ref('')
const total = ref(0)
const cargando = ref(false)
const error = ref('')

const columnas = [
  { name: 'expand', label: '', field: 'expand', align: 'center' },
  {
    name: 'codigo',
    label: 'Código',
    field: 'codigo',
    align: 'left',
    sortable: true
  },
  { name: 'nombre', label: 'Nombre', field: 'nombre', align: 'left' },
  {
    name: 'naturaleza',
    label: 'Naturaleza',
    field: 'naturaleza',
    align: 'left'
  },
  {
    name: 'total_debe',
    label: 'Debe',
    field: 'total_debe',
    align: 'right',
    format: v => Number(v).toFixed(2)
  },
  {
    name: 'total_haber',
    label: 'Haber',
    field: 'total_haber',
    align: 'right',
    format: v => Number(v).toFixed(2)
  },
  {
    name: 'saldo',
    label: 'Saldo',
    field: 'saldo',
    align: 'right',
    format: v => Number(v).toFixed(2)
  }
]

const fmt = value => Number(value || 0).toFixed(2)

const claveAsiento = (cuenta, id) => `${cuenta}:${id}`

async function alternarAsiento(cuenta, id) {
  const clave = claveAsiento(cuenta, id)
  if (asientosAbiertos.value[clave]) {
    asientosAbiertos.value = { ...asientosAbiertos.value, [clave]: false }
    return
  }
  asientosAbiertos.value = { ...asientosAbiertos.value, [clave]: true }
  if (detallesAsientos.value[id]) return
  cargandoAsientos.value = { ...cargandoAsientos.value, [id]: true }
  try {
    const detalle = await reportesService.detalleAsiento(id)
    detallesAsientos.value = { ...detallesAsientos.value, [id]: detalle }
  } catch (e) {
    asientosAbiertos.value = { ...asientosAbiertos.value, [clave]: false }
    error.value = `No se pudo abrir el asiento. (${e.message})`
  } finally {
    cargandoAsientos.value = { ...cargandoAsientos.value, [id]: false }
  }
}

const columnasDetalleExportacion = [
  { label: 'Código', field: 'codigo' }, { label: 'Cuenta', field: 'cuenta' },
  { label: 'Fecha', field: 'fecha' }, { label: 'N.º de asiento', field: 'folio' },
  { label: 'Concepto', field: 'concepto' }, { label: 'Tipo', field: 'tipo' },
  { label: 'Debe', field: 'debe' }, { label: 'Haber', field: 'haber' },
  { label: 'Saldo acumulado', field: 'saldo_acumulado' }, { label: 'Detalle', field: 'descripcion' }
]
function filtrosMayor() {
  const mes = filtroMes.value ? nombresMeses[Number(filtroMes.value) - 1] : 'Ejercicio completo'
  return [`Ejercicio: ${periodoSeleccionado.value?.anio || ''}`, `Corte: ${mes}`, `Cuenta: ${busqueda.value || 'Todas'}`]
}
async function movimientosCompletos() {
  const all = []
  for (const cuenta of cuentas.value) {
    let offset = 0
    let totalMovimientos = 0
    do {
      const pagina = await reportesService.mayorCuenta(cuenta.codigo, filtroPeriodo.value, 100, offset, filtroMes.value)
      totalMovimientos = Number(pagina.total_movimientos || 0)
      for (const mov of pagina.movimientos || []) all.push({
        codigo: cuenta.codigo, cuenta: cuenta.nombre, fecha: String(mov.fecha || '').slice(0, 10), folio: mov.folio,
        concepto: mov.concepto, tipo: mov.tipo, debe: Number(mov.debe || 0), haber: Number(mov.haber || 0),
        saldo_acumulado: Number(mov.saldo_acumulado || 0), descripcion: mov.descripcion || ''
      })
      if (!pagina.movimientos?.length) break
      offset += (pagina.movimientos || []).length
    } while (offset < totalMovimientos)
  }
  return all
}
async function exportar() {
  try { await cargarResumen(); descargarExcel(`libro-mayor-${periodoSeleccionado.value?.anio || ''}`, columnasDetalleExportacion, await movimientosCompletos(), filtrosMayor()) }
  catch (e) { error.value = `No se pudo preparar el Excel del mayor. (${e.message})` }
}
async function exportarPdf() {
  try { await cargarResumen(); imprimirReporte({ titulo: 'Libro Mayor', subtitulo: 'Movimientos completos por cuenta, con saldo acumulado', filtros: filtrosMayor(), columnas: columnasDetalleExportacion, filas: await movimientosCompletos() }) }
  catch (e) { error.value = `No se pudo preparar el PDF del mayor. (${e.message})` }
}

async function alternarCuenta(codigo) {
  if (cuentasAbiertas.value[codigo]) {
    cuentasAbiertas.value = { ...cuentasAbiertas.value, [codigo]: false }
    return
  }
  cuentasAbiertas.value = { ...cuentasAbiertas.value, [codigo]: true }
  if (detalles.value[codigo]) return
  cargandoDetalles.value = { ...cargandoDetalles.value, [codigo]: true }
  try {
    const detalle = await reportesService.mayorCuenta(
      codigo,
      filtroPeriodo.value || undefined,
      50,
      0,
      filtroMes.value
    )
    detalles.value = { ...detalles.value, [codigo]: detalle }
  } catch (e) {
    error.value = `No se pudieron cargar los movimientos de ${codigo}. (${e.message})`
  } finally {
    cargandoDetalles.value = { ...cargandoDetalles.value, [codigo]: false }
  }
}

async function cargarMas(codigo) {
  const detalleActual = detalles.value[codigo]
  if (!detalleActual || cargandoMas.value[codigo]) return
  cargandoMas.value = { ...cargandoMas.value, [codigo]: true }
  try {
    const pagina = await reportesService.mayorCuenta(
      codigo,
      filtroPeriodo.value || undefined,
      50,
      detalleActual.movimientos.length,
      filtroMes.value
    )
    detalles.value = {
      ...detalles.value,
      [codigo]: {
        ...pagina,
        movimientos: [...detalleActual.movimientos, ...pagina.movimientos]
      }
    }
  } catch (e) {
    error.value = `No se pudieron cargar más movimientos de ${codigo}. (${e.message})`
  } finally {
    cargandoMas.value = { ...cargandoMas.value, [codigo]: false }
  }
}

async function cargarResumen() {
  if (!filtroPeriodo.value) return
  cargando.value = true
  error.value = ''
  try {
    const params = {}
    if (filtroPeriodo.value) params.periodo_id = filtroPeriodo.value
    if (filtroMes.value) params.mes = filtroMes.value
    if (busqueda.value) params.q = busqueda.value
    const res = await reportesService.libroMayor(params)
    cuentas.value = res.cuentas
    total.value = res.total
  } catch (e) {
    error.value = `No se pudo cargar el mayor. (${e.message})`
  } finally {
    cargando.value = false
  }
}

async function recargarTodo() {
  detalles.value = {}
  cuentasAbiertas.value = {}
  cargandoDetalles.value = {}
  cargandoMas.value = {}
  await cargarResumen()
}

onMounted(async () => {
  try {
    const perRes = await asientosService.periodos()
    periodos.value = perRes.periodos.map(p => ({ ...p, anio: String(p.anio) }))
  } catch (e) {
    error.value = e.message
  }
})

function seleccionarPeriodo(periodo) {
  filtroPeriodo.value = periodo.id
  filtroMes.value = null
  recargarTodo()
}

function volverPeriodos() {
  filtroPeriodo.value = null
  filtroMes.value = null
  cuentas.value = []
  total.value = 0
}
</script>

<style scoped>
.mayor-asiento-detalle {
  border-radius: 6px;
}

.mayor-asiento-detalle--light {
  background: #f1f5f4;
  color: #172b24;
}

.mayor-asiento-detalle--dark {
  background: #10251b;
  color: #e1eee5;
  border: 1px solid #315440;
}

.mayor-asiento-list--dark,
.mayor-asiento-detalle--dark :deep(.q-item) {
  background: #10251b;
  color: #e1eee5;
}

.mayor-asiento-detalle--dark :deep(.q-item__label) {
  color: #e1eee5;
}

.mayor-asiento-detalle--dark :deep(.q-item__label--caption) {
  color: #b4c9ba !important;
}
</style>
