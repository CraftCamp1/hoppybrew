<script setup lang="ts">
/**
 * The four tiles above the supplier list: suppliers, active suppliers, and the
 * backend's product totals (a dash until they load, #367). Extracted from
 * pages/suppliers.vue (#66); the shared list-page stat tiles since #122.
 */
import ListStatCard from '@/components/list/ListStatCard.vue'
import { formatSupplierStat } from '@/composables/supplierPage'

defineProps<{
  stats: {
    totalSuppliers: number
    activeSuppliers: number
    totalProducts: number | null
    pendingReview: number | null
  }
}>()
</script>

<template>
  <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
    <ListStatCard label="Total Suppliers" :value="stats.totalSuppliers" icon="lucide:store"
      tone="bg-neutral/15 text-neutral" />
    <ListStatCard label="Active Suppliers" :value="stats.activeSuppliers" icon="lucide:check-circle"
      tone="bg-good/15 text-good" />
    <ListStatCard label="Total Products" :value="formatSupplierStat(stats.totalProducts)" icon="lucide:package"
      tone="bg-malt/15 text-malt" />
    <ListStatCard label="Pending Review" :value="formatSupplierStat(stats.pendingReview)" icon="lucide:eye"
      tone="bg-warn/15 text-warn" />
  </div>
</template>
