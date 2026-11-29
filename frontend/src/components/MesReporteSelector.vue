<template>
  <q-select
    :model-value="modelValue"
    :options="opciones"
    label="Mes del ejercicio"
    outlined
    dense
    emit-value
    map-options
    @update:model-value="$emit('update:modelValue', $event)"
  />
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Number, default: null },
  meses: { type: Array, default: () => [] }
})
defineEmits(['update:modelValue'])

const nombres = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
const opciones = computed(() => [
  { label: 'Ejercicio completo', value: null },
  ...props.meses.map(mes => ({
    label: `${nombres[Number(mes.mes) - 1]} · ${mes.estado === 'CERRADO' ? 'cerrado' : 'abierto'}`,
    value: Number(mes.mes)
  }))
])
</script>
