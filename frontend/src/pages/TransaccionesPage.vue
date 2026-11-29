<template>
  <q-page padding>
    <div class="row items-center q-mb-md">
      <div class="text-h5">Registrar transacción</div>
    </div>

    <q-banner v-if="error" class="bg-red-1 text-red q-mb-md" rounded>
      {{ error }}
    </q-banner>
    <q-banner v-if="ok" class="bg-green-1 text-green-9 q-mb-md" rounded>
      {{ ok }}
    </q-banner>
    <q-card class="opti-card q-mb-md">
      <q-card-section>
        <div class="text-subtitle1 q-mb-md">Datos del asiento</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-2">
            <q-input
              v-model="cab.fecha"
              type="date"
              label="Fecha"
              hint="El ejercicio y el mes se asignan con esta fecha; deben estar abiertos."
              persistent-hint
              outlined
              dense
              :error="!!errorFecha"
              :error-message="errorFecha"
            />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model="cab.concepto" label="Concepto" outlined dense />
          </div>
          <div class="col-12 col-md-2">
            <q-select
              v-model="cab.tipo"
              :options="tipos"
              label="Tipo"
              outlined
              dense
              emit-value
              map-options
            />
          </div>
          <div class="col-12 col-md-2">
            <q-select
              v-model="cab.sucursal_id"
              :options="sucursales"
              option-value="id"
              option-label="nombre"
              label="Sucursal"
              outlined
              dense
              emit-value
              map-options
            />
          </div>
        </div>
      </q-card-section>
    </q-card>

    <q-card class="opti-card q-mb-md">
      <q-card-section>
        <div class="row items-center q-mb-md">
          <div class="text-subtitle1">Líneas (partida doble)</div>
          <q-space />
          <q-btn
            color="primary"
            outline
            icon="add"
            label="Agregar línea"
            dense
            @click="agregarLinea"
          />
        </div>

        <div
          v-for="(lin, i) in lineas"
          :key="i"
          class="row q-col-gutter-md q-mb-sm items-center"
        >
          <div class="col-12 col-md-5">
            <q-select
              v-model="lin.cuenta_codigo"
              :options="opcionesCuentas"
              label="Cuenta (solo hojas)"
              outlined
              dense
              use-input
              fill-input
              hide-selected
              emit-value
              map-options
              input-debounce="200"
              @filter="filtrarCuentas"
            />
          </div>
          <div class="col-6 col-md-2">
            <q-input
              v-model.number="lin.debe"
              type="number"
              min="0"
              step="0.01"
              label="Debe"
              outlined
              dense
              @update:model-value="
                () => {
                  if (lin.debe > 0) lin.haber = 0
                }
              "
            />
          </div>
          <div class="col-6 col-md-2">
            <q-input
              v-model.number="lin.haber"
              type="number"
              min="0"
              step="0.01"
              label="Haber"
              outlined
              dense
              @update:model-value="
                () => {
                  if (lin.haber > 0) lin.debe = 0
                }
              "
            />
          </div>
          <div class="col-12 col-md-1">
            <q-btn
              flat
              round
              color="negative"
              icon="delete"
              :disable="lineas.length <= 2"
              @click="lineas.splice(i, 1)"
            />
          </div>
        </div>
      </q-card-section>

      <q-card-section class="row items-center q-gutter-md">
        <q-chip color="blue-1">Debe: {{ totalDebe.toFixed(2) }}</q-chip>
        <q-chip color="orange-1">Haber: {{ totalHaber.toFixed(2) }}</q-chip>
        <q-chip :color="cuadrado ? 'green-3' : 'red-3'">
          {{
            cuadrado && totalDebe > 0
              ? 'CUADRADO'
              : `DESCUADRADO (dif. ${Math.abs(totalDebe - totalHaber).toFixed(2)})`
          }}
        </q-chip>
        <q-space />
        <q-btn
          color="primary"
          icon="save"
          label="Guardar asiento"
          :loading="guardando"
          :disable="!puedeGuardar"
          @click="guardar"
        />
      </q-card-section>
    </q-card>
  </q-page>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { asientosService, TIPOS_ASIENTO } from '@/services/asientosService.js'
import { cuentasService } from '@/services/cuentasService.js'

const route = useRoute()

const tipos = TIPOS_ASIENTO.map(t => ({
  label:
    t === 'DIARIO' ? 'Normal (DIARIO)' : t.charAt(0) + t.slice(1).toLowerCase(),
  value: t
}))

function fechaLocalHoy() {
  const hoy = new Date()
  hoy.setMinutes(hoy.getMinutes() - hoy.getTimezoneOffset())
  return hoy.toISOString().slice(0, 10)
}

const cab = ref({
  fecha: fechaLocalHoy(),
  concepto: '',
  tipo: 'DIARIO',
  sucursal_id: null
})
const lineas = ref([
  { cuenta_codigo: null, debe: 0, haber: 0, descripcion: '' },
  { cuenta_codigo: null, debe: 0, haber: 0, descripcion: '' }
])
const periodos = ref([])
const errorFecha = computed(() => {
  if (!cab.value.fecha) return 'Selecciona la fecha del asiento.'
  const coincidencias = periodos.value.filter(p => cab.value.fecha >= p.fecha_inicio && cab.value.fecha <= p.fecha_fin)
  if (!coincidencias.length) return 'No existe un ejercicio contable que incluya esta fecha.'
  if (coincidencias.length > 1) return 'La fecha coincide con más de un ejercicio contable; revisa los períodos en Control.'
  const periodo = coincidencias[0]
  if (periodo.estado !== 'ABIERTO') return `El ejercicio ${periodo.anio} está cerrado.`
  const mes = Number(String(cab.value.fecha).slice(5, 7))
  const subperiodo = periodo.meses?.find(item => Number(item.mes) === mes)
  if (!subperiodo) return 'Este mes no está habilitado dentro del ejercicio contable.'
  if (subperiodo.estado !== 'ABIERTO') return `El mes ${String(mes).padStart(2, '0')}/${periodo.anio} está cerrado y no admite asientos.`
  return ''
})
const sucursales = ref([])
const hojas = ref([])
const opcionesCuentas = ref([])
const guardando = ref(false)
const error = ref('')
const ok = ref('')

const totalDebe = computed(() =>
  lineas.value.reduce((s, l) => s + Math.round((Number(l.debe) || 0) * 100), 0) / 100
)
const totalHaber = computed(() =>
  lineas.value.reduce((s, l) => s + Math.round((Number(l.haber) || 0) * 100), 0) / 100
)
const cuadrado = computed(
  () => Math.round(totalDebe.value * 100) === Math.round(totalHaber.value * 100)
)
const lineasValidas = computed(() =>
  lineas.value.every(l => {
    const d = parseFloat(l.debe) || 0
    const h = parseFloat(l.haber) || 0
    return l.cuenta_codigo && ((d > 0 && h === 0) || (h > 0 && d === 0))
  })
)
const puedeGuardar = computed(
  () =>
    !guardando.value &&
    cab.value.concepto.trim().length >= 3 &&
    lineas.value.length >= 2 &&
    lineasValidas.value &&
    !errorFecha.value &&
    cuadrado.value &&
    totalDebe.value > 0
)

function mostrarFecha(fecha) {
  if (!fecha) return ''
  const [anio, mes, dia] = String(fecha).slice(0, 10).split('-')
  return `${dia}/${mes}/${anio}`
}

function agregarLinea() {
  lineas.value.push({ cuenta_codigo: null, debe: 0, haber: 0 })
}

function filtrarCuentas(val, update) {
  update(() => {
    const lista = hojas.value.map(c => ({
      label: `${c.codigo} · ${c.nombre}`,
      value: c.codigo
    }))
    opcionesCuentas.value = val
      ? lista
          .filter(o => o.label.toLowerCase().includes(val.toLowerCase()))
      : lista
  })
}

async function cargarBase() {
  try {
    const [cuentasRes, perRes, sucRes] = await Promise.all([
      cuentasService.listar(),
      asientosService.periodos(),
      asientosService.sucursales()
    ])
    const todas = cuentasRes.cuentas
    const padres = new Set(todas.map(c => c.codigo_padre).filter(Boolean))
    hojas.value = todas.filter(c => !padres.has(c.codigo))
    periodos.value = perRes.periodos.map(p => ({ ...p, anio: String(p.anio) }))
    sucursales.value = sucRes.sucursales
    if (sucursales.value.length && !cab.value.sucursal_id)
      cab.value.sucursal_id = sucursales.value[0].id
  } catch (e) {
    error.value = `No se pudo cargar datos base. ¿Está el backend en http://localhost:8000? (${e.message})`
  }
}

async function guardar() {
  error.value = ''
  ok.value = ''
  if (errorFecha.value) {
    error.value = errorFecha.value
    return
  }
  guardando.value = true
  try {
    const res = await asientosService.crear({
      fecha: cab.value.fecha,
      concepto: cab.value.concepto.trim(),
      tipo: cab.value.tipo,
      sucursal_id: cab.value.sucursal_id,
      detalles: lineas.value.map(l => ({
        cuenta_codigo: l.cuenta_codigo,
        debe: parseFloat(l.debe) || 0,
        haber: parseFloat(l.haber) || 0
      }))
    })
    const estado = res.estado === 'VIGENTE'
      ? 'contabilizado automáticamente'
      : 'guardado; queda pendiente de aprobación'
    ok.value = `Asiento ${res.asiento.codigo} ${estado} (${res.estado_partida}, debe ${res.total_debe}).`
    lineas.value = [
      { cuenta_codigo: null, debe: 0, haber: 0 },
      { cuenta_codigo: null, debe: 0, haber: 0 }
    ]
    cab.value.concepto = ''
  } catch (e) {
    error.value = e.message
  } finally {
    guardando.value = false
  }
}

onMounted(async () => {
  const t = String(route.query.tipo || '').toUpperCase()
  if (['APERTURA', 'DIARIO', 'AJUSTE', 'CIERRE'].includes(t)) cab.value.tipo = t
  await cargarBase()
})
</script>
