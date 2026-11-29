<template>
  <q-card flat bordered>
    <q-card-section>
      <div class="text-subtitle1 q-mb-md">Selecciona el período contable</div>
      <div v-if="!periodos.length" class="text-grey-7">No hay períodos registrados.</div>
      <div class="row q-col-gutter-md">
        <div v-for="p in periodos" :key="p.id" class="col-12 col-sm-6 col-md-4">
          <q-card flat bordered class="cursor-pointer" @click="$emit('select', p)">
            <q-card-section>
              <div class="text-h6">Período {{ p.anio }}</div>
              <div class="text-caption text-grey-7">{{ fecha(p.fecha_inicio) }} – {{ fecha(p.fecha_fin) }}</div>
              <q-badge :color="p.estado === 'ABIERTO' ? 'positive' : 'grey'" class="q-mt-sm">{{ p.estado }}</q-badge>
              <div v-if="p.estado !== 'ABIERTO'" class="text-caption q-mt-xs">Solo consulta</div>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </q-card-section>
  </q-card>
</template>

<script setup>
defineProps({ periodos: { type: Array, default: () => [] } })
defineEmits(['select'])
function fecha(valor) {
  if (!valor) return ''
  const [y, m, d] = String(valor).slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}
</script>
