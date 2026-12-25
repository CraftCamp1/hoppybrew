<script setup lang="ts">
/**
 * The From Product tab of Add Inventory Item: search the supplier catalog,
 * narrow it to one supplier, pick a product.
 *
 * Extracted from pages/inventory/manage.vue (#66). The search box and the
 * supplier are `v-model`s; the search itself (debounced) and the results
 * belong to `useInventoryAddItem` in the page.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { ScrapingSupplier, SupplierProduct } from '~/composables/useSupplierScraper'
import { withIds } from '~/lib/withIds'

const props = defineProps<{
  suppliers: ScrapingSupplier[]
  results: SupplierProduct[]
  loading: boolean
  error: string | null
  selected: SupplierProduct | null
}>()

const suppliersById = computed(() => {
  const map = new Map<number, ScrapingSupplier>()
  for (const supplier of props.suppliers) {
    if (supplier.id != null && !map.has(supplier.id)) map.set(supplier.id, supplier)
  }
  return map
})
const getSupplierName = (supplierId?: number) =>
  (supplierId == null ? undefined : suppliersById.value.get(supplierId)?.name) || 'Unknown supplier'

const query = defineModel<string>('query', { required: true })
const supplier = defineModel<number | 'all'>('supplier', { required: true })

const emit = defineEmits<{
  select: [product: SupplierProduct]
}>()
</script>

<template>
  <div class="grid gap-3">
    <div>
      <Label>Search products *</Label>
      <Input v-model="query" placeholder="Type at least 2 characters..." />
      <p class="mt-1 text-xs text-muted-foreground">
        Search by name, manufacturer, aliases, or description.
      </p>
    </div>
    <div>
      <Label>Supplier</Label>
      <Select v-model="supplier">
        <SelectTrigger>
          <SelectValue placeholder="All suppliers" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All suppliers</SelectItem>
          <SelectItem v-for="s in withIds(suppliers)" :key="s.id" :value="s.id">
            {{ s.name }}
          </SelectItem>
        </SelectContent>
      </Select>
    </div>
  </div>

  <div class="rounded-md border">
    <div class="max-h-60 overflow-y-auto">
      <div v-if="loading" class="p-4 text-sm text-muted-foreground">
        Searching...
      </div>
      <div v-else-if="error" class="p-4 text-sm text-destructive">
        {{ error }}
      </div>
      <div v-else-if="query.trim().length >= 2 && results.length === 0"
        class="p-4 text-sm text-muted-foreground">
        No results.
      </div>
      <button v-for="p in results" :key="p.id" type="button"
        class="w-full px-4 py-3 text-left border-b last:border-b-0 hover:bg-accent transition-colors"
        :class="selected?.id === p.id ? 'bg-accent' : ''" @click="emit('select', p)">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <div class="font-medium truncate">{{ p.name }}</div>
            <div class="text-xs text-muted-foreground truncate">
              {{ getSupplierName(p.supplier_id) }}
              <span v-if="p.package_size"> • {{ p.package_size }}</span>
            </div>
          </div>
          <div class="text-sm text-muted-foreground whitespace-nowrap">
            <span v-if="p.price != null">{{ p.price }} {{ p.currency }}</span>
            <span v-else>—</span>
          </div>
        </div>
      </button>
    </div>
  </div>

  <div v-if="selected" class="rounded-md border p-3">
    <div class="flex items-start justify-between gap-3">
      <div class="min-w-0">
        <div class="font-medium truncate">{{ selected.name }}</div>
        <div class="text-xs text-muted-foreground truncate">
          {{ getSupplierName(selected.supplier_id) }}
          <span v-if="selected.package_size"> • {{ selected.package_size }}</span>
          <span v-if="selected.price != null"> • {{ selected.price }} {{ selected.currency }}</span>
        </div>
      </div>
      <Button as-child variant="outline" size="sm">
        <NuxtLink :href="`/products/${selected.id}`">View</NuxtLink>
      </Button>
    </div>
    <p class="mt-2 text-xs text-muted-foreground">
      After creating the inventory item, you can record your purchase (quantity, cost, lot, expiry).
    </p>
  </div>
</template>
