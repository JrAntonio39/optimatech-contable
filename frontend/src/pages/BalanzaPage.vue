<template>
  <q-page padding>
    <div class="row items-center q-mb-md">
      <q-btn
        v-if="tipoBalanza"
        flat
        icon="arrow_back"
        label="Balanzas"
        class="q-mr-sm"
        @click="volverTipos"
      />
      <q-btn
        v-else-if="periodoSeleccionado"
        flat
        icon="arrow_back"
        label="Períodos"
        class="q-mr-sm"
        @click="volverPeriodos"
      />
      <div class="text-h5">Balanzas de comprobación</div>
      <template v-if="tipoBalanza">
        <q-badge color="primary" class="q-ml-sm">{{ totalDetalle }} cuentas · {{ Math.max(0, total - totalDetalle) }} subtotales</q-badge>
        <q-badge :color="cuadrada ? 'positive' : 'negative'" class="q-ml-sm">
          {{ cuadrada ? 'CUADRADA' : 'DESCUADRADA' }}
        </q-badge>
      </template>
      <q-space />
      <q-btn
        v-if="tipoBalanza && lineas.length && auth.tienePermiso('reportes.crear')"
        flat
        icon="table_view"
        label="Excel"
        @click="exportar"
      />
      <q-btn
        v-if="tipoBalanza && lineas.length && auth.tienePermiso('reportes.crear')"
        flat
        icon="picture_as_pdf"
        label="PDF"
        @click="exportarPdf"
      />
    </div>

    <q-banner v-if="error" class="bg-red-1 text-red q-mb-md" rounded>
      {{ error }}
    </q-banner>

    <PeriodoSelector
      v-if="!periodoSeleccionado"
      :periodos="periodos"
      @select="seleccionarPeriodo"
    />

    <template v-else-if="!tipoBalanza">
      <div class="text-subtitle1 q-mb-md">Elige una balanza · Período {{ periodoSeleccionado.anio }}</div>
      <div class="row q-col-gutter-md">
        <div class="col-12 col-md-6">
          <q-card bordered class="cursor-pointer full-height" @click="seleccionarTipo('COMPROBACION')">
            <q-card-section>
              <div class="text-h6">Balanza de comprobación</div>
              <div class="text-body2 text-grey-7 q-mt-sm">
                Muestra los movimientos vigentes antes de los asientos de ajuste y cierre.
              </div>
            </q-card-section>
          </q-card>
        </div>
        <div v-if="auth.tienePermiso('reportes.balanza_ajustada')" class="col-12 col-md-6">
          <q-card bordered class="cursor-pointer full-height" @click="seleccionarTipo('AJUSTADA')">
            <q-card-section>
              <div class="text-h6">Balanza de comprobación ajustada</div>
              <div class="text-body2 text-grey-7 q-mt-sm">
                Incorpora los asientos de ajuste vigentes y marca el cambio del saldo de cada cuenta.
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="text-caption text-grey-7 q-mb-md">
        {{ tipoBalanza === 'AJUSTADA'
          ? 'Saldos acumulados hasta el corte. M+ indica aumento del saldo neto y M- indica disminución. Las cuentas con saldo ajustado cero no se muestran.'
          : 'Saldos acumulados hasta el mes seleccionado, antes de los asientos de ajuste y cierre.' }}
      </div>

      <div class="row q-mb-md">
        <div class="col-12 col-md-4">
          <MesReporteSelector
            v-model="filtroMes"
            :meses="periodoSeleccionado.meses || []"
            @update:model-value="cargar"
          />
        </div>
      </div>

      <q-card v-if="cargando" flat bordered class="text-center q-pa-md">
        <q-spinner color="primary" size="24px" />
        <span class="q-ml-sm">Cargando balanza…</span>
      </q-card>

      <q-banner
        v-else-if="tipoBalanza === 'AJUSTADA' && !hayAjustes"
        class="bg-blue-1 text-blue-10 q-mb-md"
        rounded
      >
        No hay balanza ajustada para este período y corte porque todavía no existen asientos de ajuste vigentes que modifiquen cuentas.
      </q-banner>

      <q-banner
        v-else-if="tipoBalanza === 'AJUSTADA' && hayAjustes && !lineas.length"
        class="bg-blue-1 text-blue-10 q-mb-md"
        rounded
      >
        Hay asientos de ajuste, pero las cuentas quedaron con saldo cero después de aplicarlos.
      </q-banner>

      <q-card v-else-if="lineas.length" flat bordered>
        <q-card-section class="row items-center q-gutter-sm q-pb-none">
          <span class="text-caption text-grey-7">Puedes desplegar u ocultar las cuentas hijas desde cada subtotal.</span>
          <q-space />
          <q-btn flat dense icon="unfold_more" label="Expandir todo" @click="expandirTodo" />
          <q-btn flat dense icon="unfold_less" label="Contraer todo" @click="contraerTodo" />
        </q-card-section>
        <q-markup-table flat bordered separator="cell" dense>
          <thead>
            <tr class="bg-primary text-white">
              <th rowspan="2" class="text-right">N°</th>
              <th rowspan="2" class="text-left">Cuentas</th>
              <th colspan="2" class="text-center">Sumas</th>
              <th colspan="2" class="text-center">{{ tipoBalanza === 'AJUSTADA' ? 'Saldos ajustados' : 'Saldos' }}</th>
              <th v-if="tipoBalanza === 'AJUSTADA'" rowspan="2" class="text-center">Movimiento</th>
            </tr>
            <tr class="bg-primary text-white">
              <th class="text-right">Debe</th>
              <th class="text-right">Haber</th>
              <th class="text-right">Deudor</th>
              <th class="text-right">Acreedor</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(linea, indice) in lineasVisibles" :key="linea.codigo" :class="linea.tipo_linea === 'RESUMEN' ? 'balanza-resumen' : ''">
              <td class="text-right">{{ indice + 1 }}</td>
              <td :style="{ paddingLeft: `${Math.max(0, Number(linea.nivel || 3) - 3) * 18 + 12}px` }">
                <q-btn
                  v-if="linea.tipo_linea === 'RESUMEN'"
                  flat dense round size="xs"
                  :icon="gruposColapsados.has(linea.codigo) ? 'chevron_right' : 'expand_more'"
                  :aria-label="gruposColapsados.has(linea.codigo) ? 'Desplegar cuentas hijas' : 'Ocultar cuentas hijas'"
                  @click="alternarGrupo(linea.codigo)"
                />
                <span v-else class="tree-toggle-placeholder"></span>
                <span>{{ linea.codigo }} · {{ linea.nombre }}</span>
                <q-badge v-if="linea.tipo_linea === 'RESUMEN'" outline color="primary" class="q-ml-sm">Subtotal</q-badge>
              </td>
              <td class="text-right">$ {{ fmt(linea.sumas_debe) }}</td>
              <td class="text-right">$ {{ fmt(linea.sumas_haber) }}</td>
              <td class="text-right">{{ linea.saldo_deudor > 0 ? `$ ${fmt(linea.saldo_deudor)}` : '' }}</td>
              <td class="text-right">{{ linea.saldo_acreedor > 0 ? `$ ${fmt(linea.saldo_acreedor)}` : '' }}</td>
              <td v-if="tipoBalanza === 'AJUSTADA'" class="text-center">
                <q-badge v-if="linea.movimiento_ajuste" :color="linea.movimiento_ajuste === 'M+' ? 'positive' : 'negative'">
                  {{ linea.movimiento_ajuste }} · $ {{ fmt(Math.abs(linea.variacion_saldo)) }}
                </q-badge>
                <span v-else class="text-grey-7">Sin cambio</span>
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="text-weight-bold">
              <td colspan="2">Total</td>
              <td class="text-right">$ {{ fmt(totales.sumas_debe) }}</td>
              <td class="text-right">$ {{ fmt(totales.sumas_haber) }}</td>
              <td class="text-right">$ {{ fmt(totales.saldo_deudor) }}</td>
              <td class="text-right">$ {{ fmt(totales.saldo_acreedor) }}</td>
              <td v-if="tipoBalanza === 'AJUSTADA'"></td>
            </tr>
          </tfoot>
        </q-markup-table>
        <q-card-section class="text-caption text-grey-7">
          La balanza se muestra desde el nivel 3. Las filas «Subtotal» agrupan sus cuentas hijas; el total general se calcula solo con las cuentas de último nivel.
        </q-card-section>
      </q-card>

      <q-card v-else flat bordered class="text-center q-pa-lg text-grey-7">
        Sin movimientos vigentes en el período seleccionado.
      </q-card>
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
const lineas = ref([])
const gruposColapsados = ref(new Set())
const lineasVisibles = computed(() => {
  const porCodigo = new Map(lineas.value.map(linea => [linea.codigo, linea]))
  return lineas.value.filter(linea => {
    let padre = linea.codigo_padre
    while (padre) {
      if (gruposColapsados.value.has(padre)) return false
      padre = porCodigo.get(padre)?.codigo_padre
    }
    return true
  })
})
const totales = ref({ sumas_debe: 0, sumas_haber: 0, saldo_deudor: 0, saldo_acreedor: 0 })
const cuadrada = ref(true)
const total = ref(0)
const totalDetalle = ref(0)
const cargando = ref(false)
const error = ref('')
const filtroPeriodo = ref(null)
const filtroMes = ref(null)
const tipoBalanza = ref(null)
const hayAjustes = ref(true)
const periodos = ref([])
const periodoSeleccionado = computed(() => periodos.value.find(p => Number(p.id) === Number(filtroPeriodo.value)) || null)
const nombresMeses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

function fmt(value) {
  return Number(value || 0).toFixed(2)
}

async function cargar() {
  if (!filtroPeriodo.value || !tipoBalanza.value) return
  cargando.value = true
  error.value = ''
  try {
    const res = tipoBalanza.value === 'AJUSTADA'
      ? await reportesService.balanzaAjustada(filtroPeriodo.value, filtroMes.value)
      : await reportesService.balanza(filtroPeriodo.value, filtroMes.value)
    lineas.value = res.lineas || []
    totales.value = res.totales || { sumas_debe: 0, sumas_haber: 0, saldo_deudor: 0, saldo_acreedor: 0 }
    cuadrada.value = res.cuadrada
    total.value = res.total || 0
    totalDetalle.value = res.total_detalle ?? res.total ?? 0
    hayAjustes.value = res.hay_ajustes !== false
  } catch (err) {
    lineas.value = []
    totalDetalle.value = 0
    error.value = `No se pudo cargar la balanza. (${err.message})`
  } finally {
    cargando.value = false
  }
}

function seleccionarPeriodo(periodo) {
  filtroPeriodo.value = Number(periodo.id)
  filtroMes.value = null
  tipoBalanza.value = null
  lineas.value = []
}

function seleccionarTipo(tipo) {
  tipoBalanza.value = tipo
  gruposColapsados.value = new Set()
  cargar()
}

function alternarGrupo(codigo) {
  const nuevos = new Set(gruposColapsados.value)
  if (nuevos.has(codigo)) nuevos.delete(codigo)
  else nuevos.add(codigo)
  gruposColapsados.value = nuevos
}

function expandirTodo() {
  gruposColapsados.value = new Set()
}

function contraerTodo() {
  gruposColapsados.value = new Set(lineas.value.filter(linea => linea.tipo_linea === 'RESUMEN').map(linea => linea.codigo))
}

function volverTipos() {
  tipoBalanza.value = null
  filtroMes.value = null
  lineas.value = []
  error.value = ''
}

function volverPeriodos() {
  volverTipos()
  filtroPeriodo.value = null
}

function exportar() {
  const columnas = [
    { label: 'N°', value: fila => lineas.value.indexOf(fila) + 1 },
    { label: 'Cuenta', value: fila => `${fila.codigo} · ${fila.nombre}` },
    { label: 'Sumas Debe', field: 'sumas_debe' },
    { label: 'Sumas Haber', field: 'sumas_haber' },
    { label: 'Saldo Deudor', field: 'saldo_deudor' },
    { label: 'Saldo Acreedor', field: 'saldo_acreedor' },
    ...(tipoBalanza.value === 'AJUSTADA' ? [
      { label: 'Movimiento', field: 'movimiento_ajuste' },
      { label: 'Variación de saldo', field: 'variacion_saldo' }
    ] : [])
  ]
  columnas[0].value = fila => fila.total ? '' : lineas.value.indexOf(fila) + 1
  columnas[1].value = fila => fila.total ? 'TOTAL GENERAL (solo cuentas de último nivel)' : `${fila.codigo} · ${fila.nombre}${fila.tipo_linea === 'RESUMEN' ? ' · SUBTOTAL' : ''}`
  descargarExcel(tipoBalanza.value === 'AJUSTADA' ? 'balanza-comprobacion-ajustada' : 'balanza-comprobacion', columnas, filasBalanza(), [
    ...filtrosReporte(),
    'Se muestra desde el nivel 3. Las filas Subtotal agrupan cuentas hijas; el total general solo suma cuentas de último nivel.'
  ])
}

function filasBalanza() {
  return [...lineas.value, {
    total: true, sumas_debe: totales.value.sumas_debe, sumas_haber: totales.value.sumas_haber,
    saldo_deudor: totales.value.saldo_deudor, saldo_acreedor: totales.value.saldo_acreedor,
    movimiento_ajuste: '', variacion_saldo: ''
  }]
}

function filtrosReporte() {
  const mes = filtroMes.value ? nombresMeses[Number(filtroMes.value) - 1] : 'Ejercicio completo'
  return [`Tipo: ${tipoBalanza.value === 'AJUSTADA' ? 'Balanza de comprobación ajustada' : 'Balanza de comprobación'}`, `Ejercicio: ${periodoSeleccionado.value?.anio || ''}`, `Corte: ${mes}`]
}

function exportarPdf() {
  const columnas = [
    { label: 'N.º', value: fila => fila.total ? '' : lineas.value.indexOf(fila) + 1 },
    { label: 'Cuenta', value: fila => fila.total ? 'TOTAL GENERAL (solo cuentas de último nivel)' : `${fila.codigo} · ${fila.nombre}${fila.tipo_linea === 'RESUMEN' ? ' · SUBTOTAL' : ''}` },
    { label: 'Sumas Debe', field: 'sumas_debe' }, { label: 'Sumas Haber', field: 'sumas_haber' },
    { label: 'Saldo Deudor', field: 'saldo_deudor' }, { label: 'Saldo Acreedor', field: 'saldo_acreedor' },
    ...(tipoBalanza.value === 'AJUSTADA' ? [{ label: 'Movimiento', field: 'movimiento_ajuste' }, { label: 'Variación', field: 'variacion_saldo' }] : [])
  ]
  imprimirReporte({ titulo: tipoBalanza.value === 'AJUSTADA' ? 'Balanza de comprobación ajustada' : 'Balanza de comprobación', subtitulo: `${total.value} cuentas y subtotales · ${cuadrada.value ? 'Cuadrada' : 'Descuadrada'}`, filtros: filtrosReporte(), nota: 'Se muestra desde el nivel 3. Las filas Subtotal agrupan cuentas hijas; el total general solo suma cuentas de último nivel.', columnas, filas: filasBalanza() })
}

onMounted(async () => {
  try {
    const result = await asientosService.periodos()
    periodos.value = result.periodos.map(period => ({ ...period, anio: String(period.anio) }))
  } catch (err) {
    error.value = err.message
  }
})
</script>

<style scoped>
.balanza-resumen {
  font-weight: 700;
  background: rgba(22, 163, 147, 0.12);
}
.tree-toggle-placeholder {
  display: inline-block;
  width: 28px;
}
</style>
