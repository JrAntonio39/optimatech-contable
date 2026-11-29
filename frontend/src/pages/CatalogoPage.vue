<template>
  <q-page padding>
    <div class="row items-center q-mb-md">
      <div class="text-h5">Catálogo de Cuentas</div>
      <q-badge color="primary" class="q-ml-sm">{{ total }} cuentas</q-badge>
      <q-space />
      <q-btn
        v-if="auth.tienePermiso('cuentas.crear')"
        color="primary"
        icon="add"
        label="Agregar cuenta"
        @click="abrirDialogo"
      />
    </div>

    <q-banner v-if="error" class="bg-red-1 text-red q-mb-md" rounded>
      {{ error }}
    </q-banner>
    <q-banner v-if="ok" class="bg-green-1 text-green-9 q-mb-md" rounded>
      {{ ok }}
    </q-banner>

    <div class="row q-col-gutter-md q-mb-md">
      <div class="col-12">
        <q-input
          v-model="busqueda"
          label="Buscar por código o nombre"
          outlined
          dense
          clearable
          debounce="400"
        >
          <template #append>
            <q-icon name="search" />
          </template>
        </q-input>
      </div>
    </div>

    <q-card flat bordered>
      <q-card-section v-if="cargando" class="text-center q-pa-md">
        <q-spinner color="primary" size="24px" />
        <span class="q-ml-sm">Cargando catálogo…</span>
      </q-card-section>
      <q-tree
        v-else
        :nodes="arbol"
        node-key="codigo"
        v-model:selected="seleccionado"
        selected-color="primary"
        :filter="busqueda"
        :filter-method="filtrarNodo"
        no-results-label="Sin coincidencias"
      >
        <template #default-header="prop">
          <div class="row items-center q-gutter-x-sm">
            <span class="text-weight-medium">{{ prop.node.codigo }}</span>
            <span>{{ prop.node.nombre }}</span>
            <q-badge outline color="grey-7">{{ prop.node.naturaleza }}</q-badge>
          </div>
        </template>
      </q-tree>
    </q-card>

    <q-card v-if="seleccionada" class="opti-card q-mt-md">
      <q-card-section class="row items-center">
        <div>
          <div class="text-subtitle1">
            {{ seleccionada.cuenta.codigo }} — {{ seleccionada.cuenta.nombre }}
          </div>
          <div class="text-caption text-grey-7">
            Naturaleza {{ seleccionada.cuenta.naturaleza }} · Nivel
            {{ seleccionada.cuenta.nivel }}
          </div>
        </div>
        <q-space />
        <q-btn
          v-if="auth.tienePermiso('cuentas.crear')"
          flat color="primary" icon="edit" label="Editar cuenta"
          @click="abrirEdicion"
        />
        <q-btn
          v-if="auth.tienePermiso('cuentas.eliminar')"
          outline
          color="negative"
          icon="delete"
          label="Eliminar cuenta"
          :disable="seleccionada.hijos.length > 0"
          @click="confirmacionEliminar = true"
        >
          <q-tooltip v-if="seleccionada.hijos.length">
            Primero elimina sus subcuentas.
          </q-tooltip>
        </q-btn>
      </q-card-section>
      <q-card-section>
        <div class="text-subtitle2 q-mb-xs">Descripción de la cuenta</div>
        <div class="q-mb-md">{{ descripcionCuentaSeleccionada }}</div>
        <div class="row q-col-gutter-md q-mb-md">
          <div class="col-12 col-md-6"><strong>Se carga (Debe):</strong> {{ seleccionada.cuenta.se_carga || '—' }}</div>
          <div class="col-12 col-md-6"><strong>Se abona (Haber):</strong> {{ seleccionada.cuenta.se_abona || '—' }}</div>
        </div>
      </q-card-section>
    </q-card>

    <q-dialog v-model="dialogo">
      <q-card style="min-width: 380px">
        <q-card-section>
          <div class="text-h6">Agregar cuenta</div>
        </q-card-section>
        <q-card-section class="q-gutter-md">
          <q-input v-model="form.nombre" label="Nombre" outlined dense />
          <q-select
            v-model="form.naturaleza"
            :options="['Deudora', 'Acreedora']"
            label="Naturaleza"
            outlined
            dense
          />
          <q-checkbox v-model="form.esRaiz" label="Crear cuenta raíz (clase contable)" />
          <q-input
            v-if="form.esRaiz"
            v-model.number="form.numeroRaiz"
            type="number"
            label="Número entero de clase no usado"
            hint="El código se guardará con .0 al final. El número debe estar libre."
            min="1"
            max="999"
            step="1"
            outlined
            dense
          />
          <q-select
            v-model="form.padre"
            :options="opcionesPadre"
            :label="form.esRaiz ? 'Cuenta padre (no aplica a una raíz)' : 'Cuenta padre obligatoria'"
            :disable="form.esRaiz"
            outlined
            dense
            use-input
            fill-input
            hide-selected
            emit-value
            map-options
            input-debounce="200"
            @filter="filtrarPadre"
          />
          <div v-if="form.esRaiz && codigoRaizSugerido" class="text-caption text-primary">
            Código de raíz: {{ codigoRaizSugerido }}
          </div>
          <div v-if="!form.esRaiz" class="text-caption text-grey-7">
            Nivel asignado automáticamente: {{ nivelCalculado || 'selecciona una cuenta padre' }}
          </div>
          <div v-if="!form.esRaiz && codigoSugerido" class="text-caption text-primary">
            Código que asignará el sistema: {{ codigoSugerido }}
          </div>
          <q-input v-model="form.descripcion" type="textarea" autogrow label="Descripción: qué representa y cuándo se usa" outlined />
          <q-input v-model="form.se_carga" type="textarea" autogrow label="Se carga (Debe)" outlined />
          <q-input v-model="form.se_abona" type="textarea" autogrow label="Se abona (Haber)" outlined />
          <div class="text-caption text-grey-7">
            Las cuentas raíz usan las clases contables estándar 1 a 7. El sistema evita números repetidos. Las subcuentas conservan el código automático según su padre.
          </div>
          <q-banner v-if="errorForm" class="bg-red-1 text-red" rounded dense>
            {{ errorForm }}
          </q-banner>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn
            color="primary"
            label="Guardar"
            :loading="guardando"
            @click="guardar"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="editarDialogo">
      <q-card style="min-width: 380px; width: 720px; max-width: 95vw">
        <q-card-section><div class="text-h6">Editar cuenta {{ seleccionada?.cuenta.codigo }}</div></q-card-section>
        <q-card-section class="q-gutter-md">
          <q-input v-model="editarForm.nombre" label="Nombre de la cuenta" outlined dense />
          <q-select v-model="editarForm.naturaleza" :options="opcionesNaturalezaEdicion" label="Naturaleza" outlined dense />
          <q-input v-model="editarForm.descripcion" type="textarea" autogrow label="Descripción" outlined />
          <q-input v-model="editarForm.se_carga" type="textarea" autogrow label="Se carga (Debe)" outlined />
          <q-input v-model="editarForm.se_abona" type="textarea" autogrow label="Se abona (Haber)" outlined />
          <q-select v-model="editarForm.codigo_padre" :options="opcionesPadreEdicion" label="Cuenta padre" emit-value map-options outlined dense />
          <div class="text-caption text-grey-7">Cambiar el padre genera un nuevo código. Solo se permite si la cuenta no tiene subcuentas ni movimientos asociados.</div>
          <q-banner v-if="errorForm" class="bg-red-1 text-red" rounded dense>{{ errorForm }}</q-banner>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar cambios" :loading="guardando" @click="guardarEdicion" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="confirmacionEliminar" persistent>
      <q-card style="min-width: 360px; max-width: 480px">
        <q-card-section>
          <div class="text-h6">Eliminar cuenta</div>
        </q-card-section>
        <q-card-section>
          ¿Confirmas eliminar <strong>{{ seleccionada?.cuenta.codigo }} — {{ seleccionada?.cuenta.nombre }}</strong>?
          Solo se pueden eliminar cuentas que no tengan subcuentas ni estén usadas en movimientos, clientes, proveedores, compras, facturas o planillas.
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn
            color="negative"
            icon="delete"
            label="Eliminar"
            :loading="eliminando"
            @click="eliminarCuenta"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { cuentasService } from '@/services/cuentasService.js'
import { useAuthStore } from '@/stores/auth.js'

const auth = useAuthStore()
const total = ref(0)
const cargando = ref(false)
const error = ref('')
const ok = ref('')
const busqueda = ref('')
const seleccionada = ref(null)
const seleccionado = ref(null)
const dialogo = ref(false)
const editarDialogo = ref(false)
const confirmacionEliminar = ref(false)
const guardando = ref(false)
const eliminando = ref(false)
const errorForm = ref('')
const todas = ref([])

const form = ref({ nombre: '', naturaleza: 'Deudora', padre: null, esRaiz: false, numeroRaiz: null, descripcion: '', se_carga: '', se_abona: '' })
const editarForm = ref({})

/** Árbol anidado desde la lista plana (padre -> hijos). Solo raíces al inicio. */
const arbol = computed(() => {
  const porPadre = {}
  todas.value.forEach(c => {
    const p = c.codigo_padre || '__root__'
    ;(porPadre[p] = porPadre[p] || []).push(c)
  })
  const armar = padre =>
    (porPadre[padre] || []).map(c => ({
      label: `${c.codigo} · ${c.nombre}`,
      codigo: c.codigo,
      nombre: c.nombre,
      naturaleza: c.naturaleza,
      nivel: c.nivel,
      children: armar(c.codigo)
    }))
  return armar('__root__')
})

/** Filtro del árbol: coincide por código o por nombre. */
function filtrarNodo(nodo, filtro) {
  const f = filtro.toLowerCase()
  return (
    nodo.codigo.toLowerCase().includes(f) ||
    nodo.nombre.toLowerCase().includes(f)
  )
}

/** Al elegir un nodo del árbol se muestra su detalle debajo. */
watch(seleccionado, codigo => {
  if (codigo) verDetalle(codigo)
})
const cuentaPadre = computed(() => todas.value.find(c => c.codigo === form.value.padre))
const descripcionCuentaSeleccionada = computed(() => {
  if (!seleccionada.value) return ''
  const cuenta = seleccionada.value.cuenta
  const base = String(cuenta.descripcion || 'Descripción pendiente de completar.')
    .replace(/\s*Comprende estas cuentas:.*$/i, '')
    .trim()
  const hijos = seleccionada.value.hijos || []
  if (!hijos.length) return base
  const lista = hijos.map(h => `${h.codigo} · ${h.nombre}`).join('; ')
  return `${base} Comprende estas cuentas: ${lista}.`
})
const nivelCalculado = computed(() => cuentaPadre.value ? cuentaPadre.value.nivel + 1 : null)
const codigoRaizSugerido = computed(() => {
  const numero = form.value.numeroRaiz
  return Number.isInteger(numero) && numero >= 1 && numero <= 999 ? `${numero}.0` : ''
})
const opcionesNaturalezaEdicion = computed(() => editarForm.value.naturaleza === 'Deudora o Acreedora' ? ['Deudora','Acreedora','Deudora o Acreedora'] : ['Deudora','Acreedora'])
function tieneCodigoJerarquicoValido(cuenta) {
  const segmentos = cuenta.codigo.split('.')
  const esRaiz = cuenta.nivel === 1 && segmentos.length === 2 && segmentos[1] === '0'
  const esSubcuenta = cuenta.nivel > 1 && segmentos.length === cuenta.nivel
  return (esRaiz || esSubcuenta) && segmentos.every(x => /^\d+$/.test(x))
}
const codigoSugerido = computed(() => {
  if (!cuentaPadre.value || cuentaPadre.value.nivel >= 5) return ''
  const siblings = todas.value.filter(c => c.codigo_padre === cuentaPadre.value.codigo)
  const numbers = siblings.map(c => Number(c.codigo.split('.').at(-1))).filter(Number.isInteger)
  const next = Math.max(0, ...numbers) + 1
  const width = nivelCalculado.value <= 3 ? 1 : 2
  const segments = cuentaPadre.value.codigo.split('.')
  const prefix = cuentaPadre.value.nivel === 1 ? segments[0] : cuentaPadre.value.codigo
  return `${prefix}.${String(next).padStart(width, '0')}`
})

const opcionesPadre = ref([])
const opcionesPadreEdicion = computed(() => {
  const codigo = seleccionada.value?.cuenta.codigo
  return todas.value.filter(c => c.codigo !== codigo && c.nivel < 5 && tieneCodigoJerarquicoValido(c))
    .map(c => ({ label: `${c.codigo} · ${c.nombre}`, value: c.codigo }))
})

function filtrarPadre(val, update) {
  update(() => {
    const lista = todas.value
      .filter(c => c.nivel < 5 && tieneCodigoJerarquicoValido(c))
      .map(c => ({ label: `${c.codigo} · ${c.nombre}`, value: c.codigo }))
    opcionesPadre.value = val
      ? lista
          .filter(o => o.label.toLowerCase().includes(val.toLowerCase()))
          .slice(0, 50)
      : lista.slice(0, 50)
  })
}

async function cargar() {
  cargando.value = true
  error.value = ''
  try {
    // Se trae todo el catálogo una vez; el árbol y el buscador filtran en cliente.
    const res = await cuentasService.listar()
    todas.value = res.cuentas
    total.value = res.total
  } catch (e) {
    error.value = `No se pudo cargar el catálogo. ¿Está el backend disponible? (${e.message})`
  } finally {
    cargando.value = false
  }
}

async function verDetalle(codigo) {
  try {
    seleccionada.value = await cuentasService.detalle(codigo)
  } catch (e) {
    error.value = e.message
  }
}

function abrirDialogo() {
  form.value = { nombre: '', naturaleza: 'Deudora', padre: null, esRaiz: false, numeroRaiz: null, descripcion: '', se_carga: '', se_abona: '' }
  errorForm.value = ''
  dialogo.value = true
}

function abrirEdicion() {
  const c = seleccionada.value?.cuenta
  if (!c) return
  editarForm.value = { nombre:c.nombre, naturaleza:c.naturaleza, descripcion:c.descripcion || '', se_carga:c.se_carga || '', se_abona:c.se_abona || '', codigo_padre:c.codigo_padre }
  errorForm.value = ''
  editarDialogo.value = true
}

async function guardarEdicion() {
  errorForm.value = ''
  guardando.value = true
  try {
    const res = await cuentasService.actualizar(seleccionada.value.cuenta.codigo, editarForm.value)
    editarDialogo.value = false
    ok.value = `Cuenta ${res.cuenta.codigo} actualizada.`
    const codigoActualizado = res.cuenta.codigo
    await cargar()
    seleccionado.value = codigoActualizado
    await verDetalle(codigoActualizado)
  } catch (e) {
    errorForm.value = e.message
  } finally {
    guardando.value = false
  }
}

async function guardar() {
  errorForm.value = ''
  ok.value = ''
  if (!form.value.nombre.trim()) {
    errorForm.value = 'Ingresa el nombre de la cuenta.'
    return
  }
  if (form.value.esRaiz && (!Number.isInteger(form.value.numeroRaiz) || form.value.numeroRaiz < 1 || form.value.numeroRaiz > 999)) {
    errorForm.value = 'El número de la cuenta raíz debe ser un entero positivo libre.'
    return
  }
  if (!form.value.esRaiz && !form.value.padre) {
    errorForm.value = 'Selecciona una cuenta padre o marca la opción para crear una cuenta raíz.'
    return
  }
  guardando.value = true
  try {
    const res = await cuentasService.crear({
      nombre: form.value.nombre.trim(),
      naturaleza: form.value.naturaleza,
      descripcion: form.value.descripcion || null,
      se_carga: form.value.se_carga || null,
      se_abona: form.value.se_abona || null,
      ...(form.value.esRaiz
        ? { codigo_raiz: form.value.numeroRaiz }
        : { codigo_padre: form.value.padre })
    })
    dialogo.value = false
    ok.value = `Cuenta ${res.cuenta.codigo} creada.`
    todas.value = []
    await cargar()
  } catch (e) {
    errorForm.value = e.message
  } finally {
    guardando.value = false
  }
}

async function eliminarCuenta() {
  if (!seleccionada.value) return
  eliminando.value = true
  error.value = ''
  ok.value = ''
  const codigo = seleccionada.value.cuenta.codigo
  try {
    await cuentasService.eliminar(codigo)
    confirmacionEliminar.value = false
    seleccionado.value = null
    seleccionada.value = null
    ok.value = `Cuenta ${codigo} eliminada.`
    await cargar()
  } catch (e) {
    error.value = e.message
    confirmacionEliminar.value = false
  } finally {
    eliminando.value = false
  }
}

onMounted(cargar)
</script>
