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
      tone="bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400" />
    <ListStatCard label="Active Suppliers" :value="stats.activeSuppliers" icon="lucide:check-circle"
      tone="bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400" />
    <ListStatCard label="Total Products" :value="formatSupplierStat(stats.totalProducts)" icon="lucide:package"
      tone="bg-amber-100 text-amber-600 dark:bg-amber-900/30 dark:text-amber-400" />
    <ListStatCard label="Pending Review" :value="formatSupplierStat(stats.pendingReview)" icon="lucide:eye"
      tone="bg-orange-100 text-orange-600 dark:bg-orange-900/30 dark:text-orange-400" />
  </div>
</template>
