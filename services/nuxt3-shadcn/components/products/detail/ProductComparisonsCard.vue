<script setup lang="ts">
/**
 * The product page's "Same product at other shops": the same product at
 * other suppliers, scored by the backend (#36), best first. Extracted from
 * pages/products/[id]/index.vue (#66).
 *
 * Made small and clean for #712: the first five, each the name (a link),
 * the shop and why it matches in one line, and the price. The score is in
 * the line's tooltip rather than a badge.
 */
import { computed } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { ProductComparisonMatch } from '@/composables/useProductDetail'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

const props = withDefaults(
  defineProps<{
    loading: boolean
    error: string | null
    matches: { product: ProductComparisonMatch; score: number; reasons: string[] }[]
    supplierName: (supplierId?: number) => string
    /** How many are listed. */
    limit?: number
  }>(),
  { limit: 5 }
)

const { formatPrice } = useSupplierScraper()

const shown = computed(() => props.matches.slice(0, props.limit))
</script>

<template>
  <Card data-testid="same-product-elsewhere">
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon name="lucide:store" class="w-5 h-5 text-water" />
        Same product at other shops
      </CardTitle>
    </CardHeader>
    <CardContent>
      <div v-if="loading" class="text-sm text-muted-foreground">
        Loading similar products…
      </div>
      <Alert v-else-if="error" variant="destructive">
        <Icon name="lucide:alert-circle" class="w-4 h-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>
      <div v-else-if="matches.length === 0" class="text-sm text-muted-foreground">
        No obvious cross-supplier matches found yet.
      </div>
      <ul v-else class="divide-y">
        <li
          v-for="item in shown" :key="item.product.id"
          class="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0"
          :title="`Match score ${item.score}`">
          <div class="min-w-0">
            <NuxtLink
              :to="`/products/${item.product.id}`"
              class="block truncate text-sm font-medium hover:text-primary hover:underline">
              {{ item.product.name }}
            </NuxtLink>
            <p class="truncate text-xs text-muted-foreground">
              {{ [supplierName(item.product.supplier_id), ...item.reasons].join(' · ') }}
            </p>
          </div>
          <div class="shrink-0 text-right">
            <p class="text-sm font-medium">
              {{ formatPrice(item.product.price ?? undefined, item.product.currency ?? undefined) }}
            </p>
            <p class="text-[11px] text-muted-foreground">
              {{ item.product.package_size || '—' }}
            </p>
          </div>
        </li>
      </ul>
    </CardContent>
  </Card>
</template>
