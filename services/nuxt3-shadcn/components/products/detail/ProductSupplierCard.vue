<script setup lang="ts">
/**
 * The product view's "Supplier Information" card: the supplier, its website,
 * the currency and the product's page on the shop. Extracted from
 * pages/products/[id]/index.vue (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { ScrapingSupplier, SupplierProduct } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

defineProps<{
  product: SupplierProduct
  supplier: ScrapingSupplier | null | undefined
}>()

const { getCountryFlag } = useSupplierScraper()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:store" class="w-5 h-5 text-water" />
        Supplier Information
      </CardTitle>
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Supplier</span>
        <span class="font-medium">
          {{ getCountryFlag(supplier?.country_code ?? '') }}
          {{ supplier?.name || 'Unknown' }}
        </span>
      </div>
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Website</span>
        <a
          v-if="supplier?.website_url" :href="supplier.website_url" target="_blank"
          class="relative text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-2 pointer-coarse:after:inset-x-0">
          Visit Website
          <Icon name="lucide:external-link" class="w-3 h-3 inline ml-1" />
        </a>
        <span v-else class="text-muted-foreground">N/A</span>
      </div>
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Currency</span>
        <span class="font-medium">{{ product.currency || supplier?.currency || 'EUR' }}</span>
      </div>
      <div class="flex justify-between py-2">
        <span class="text-muted-foreground">Product Page</span>
        <a
          v-if="product.product_url" :href="product.product_url" target="_blank"
          class="relative text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-2 pointer-coarse:after:inset-x-0">
          View on Site
          <Icon name="lucide:external-link" class="w-3 h-3 inline ml-1" />
        </a>
        <span v-else class="text-muted-foreground">N/A</span>
      </div>
    </CardContent>
  </Card>
</template>
