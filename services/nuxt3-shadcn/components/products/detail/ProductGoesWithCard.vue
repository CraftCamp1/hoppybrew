<script setup lang="ts">
/**
 * The product page's "Goes with" (#712): a short list of what a brewer
 * buying this product usually needs with it, each with one line saying why
 * ("Taps the keg · fits Ball lock"). The name and picture open the product;
 * the price is only a price. Nothing to suggest: the card is not shown.
 */
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { GoesWithProduct } from '@/composables/useSupplierProducts'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useProductImage } from '@/composables/productImage'

defineProps<{
  items: GoesWithProduct[]
  loading: boolean
  error: string | null
  supplierName: (supplierId?: number) => string
}>()

const { formatPrice } = useSupplierScraper()
const { imageSrc, onImageError } = useProductImage()

const price = (item: GoesWithProduct) =>
  item.price == null ? '—' : formatPrice(Number(item.price), item.currency ?? undefined)
</script>

<template>
  <Card v-if="loading || error || items.length" data-testid="goes-with">
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon name="lucide:puzzle" class="w-5 h-5 text-yeast" />
        Goes with
      </CardTitle>
    </CardHeader>
    <CardContent>
      <p v-if="loading && !items.length" class="text-sm text-muted-foreground">Finding what goes with it…</p>
      <Alert v-else-if="error" variant="destructive">
        <Icon name="lucide:alert-circle" class="w-4 h-4" />
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>
      <ul v-else class="divide-y">
        <li v-for="item in items" :key="item.id" class="flex items-center gap-3 py-2 first:pt-0 last:pb-0">
          <NuxtLink
            :to="`/products/${item.id}`" tabindex="-1" aria-hidden="true"
            class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-white">
            <img
              v-if="imageSrc(item)" :src="imageSrc(item)!" alt="" loading="lazy"
              class="h-full w-full object-contain" @error="onImageError($event, item)" />
            <Icon v-else name="lucide:package" class="h-4 w-4 text-muted-foreground" />
          </NuxtLink>
          <div class="min-w-0 flex-1">
            <NuxtLink
              :to="`/products/${item.id}`"
              class="block truncate text-sm font-medium hover:text-primary hover:underline">
              {{ item.name }}
            </NuxtLink>
            <p class="truncate text-xs text-muted-foreground">
              {{ item.reason }}
            </p>
          </div>
          <div class="shrink-0 text-right">
            <p class="text-sm font-medium">{{ price(item) }}</p>
            <p class="text-[11px] text-muted-foreground">
              {{ item.in_stock === false ? 'Out of stock' : supplierName(item.supplier_id ?? undefined) }}
            </p>
          </div>
        </li>
      </ul>
    </CardContent>
  </Card>
</template>
