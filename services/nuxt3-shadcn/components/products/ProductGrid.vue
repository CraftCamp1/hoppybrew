<script setup lang="ts">
/**
 * The Product Catalog's grid view: one card per product, with selection and
 * card actions.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: the cards
 * and the selection come from the page, and every action is an emit.
 *
 * The name and the picture are links to the product (#711); the card itself
 * is not, so the price is only a price and text can be selected.
 */
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Checkbox } from '@/components/ui/checkbox'
import type { ScrapingSupplier, SupplierProduct } from '~/composables/useSupplierScraper'
import {
  productCategoryIcon,
  productCategoryIconBackground,
  supplierNameFor,
  type ProductCatalogFormatters,
} from '@/composables/productCatalog'
import { useProductImage } from '@/composables/productImage'

const props = defineProps<{
  products: SupplierProduct[]
  suppliers: ScrapingSupplier[]
  selectedProducts: Set<number>
  formatters: ProductCatalogFormatters
  /** A viewer: the edit and delete buttons are not offered (#767). */
  readOnly?: boolean
}>()

const { imageSrc, onImageError } = useProductImage()

const emit = defineEmits<{
  'toggle-select': [productId: number]
  edit: [product: SupplierProduct]
  delete: [product: SupplierProduct]
}>()

const isProductSelected = (productId: number) => props.selectedProducts.has(productId)
const getSupplierName = (supplierId: number) => supplierNameFor(props.suppliers, supplierId)
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
    <Card
      v-for="product in products" :key="product.id"
      class="hover:border-primary/50 transition-colors"
      :class="{ 'border-primary bg-muted/30': isProductSelected(product.id!) }">
      <CardContent class="pt-4">
        <!-- Checkbox at top -->
        <div class="flex items-center justify-between mb-3">
          <div>
            <Checkbox
              :checked="isProductSelected(product.id!)" :aria-label="`Select ${product.name}`"
              @update:checked="() => emit('toggle-select', product.id!)" />
          </div>
          <Badge v-if="product.in_stock" variant="outline" class="text-green-600 border-green-600">In
            Stock</Badge>
          <Badge v-else variant="outline" class="text-muted-foreground">Out</Badge>
        </div>
        <!-- Large product image or category icon fallback -->
        <NuxtLink
          v-if="imageSrc(product)" :to="`/products/${product.id}`" tabindex="-1" aria-hidden="true"
          class="block w-full h-36 rounded-lg overflow-hidden border mb-3" data-testid="product-card-image">
          <img
            :src="imageSrc(product)!" alt="" loading="lazy"
            class="w-full h-full object-contain bg-white" @error="onImageError($event, product)" />
        </NuxtLink>
        <NuxtLink
          v-else :to="`/products/${product.id}`" tabindex="-1" aria-hidden="true"
          class="w-full h-36 rounded-lg flex items-center justify-center mb-3" data-testid="product-card-image"
          :class="productCategoryIconBackground(product.category)">
          <Icon
            :name="productCategoryIcon(product.category).icon" class="w-16 h-16"
            :class="productCategoryIcon(product.category).color" />
        </NuxtLink>
        <!-- Product info -->
        <div class="min-w-0">
          <h3 class="font-medium truncate">
            <NuxtLink
              :to="`/products/${product.id}`" class="hover:text-primary hover:underline"
              data-testid="product-card-name">{{ product.name }}</NuxtLink>
          </h3>
          <p class="text-sm text-muted-foreground truncate">{{ product.manufacturer || 'Unknown manufacturer' }}</p>
          <div class="flex items-center gap-2 mt-2">
            <span class="text-lg font-bold">{{ formatters.formatPrice(product.price, product.currency) }}</span>
            <span
              v-if="product.currency && product.currency !== formatters.displayCurrency"
              class="text-xs text-muted-foreground">
              ({{ formatters.formatPriceWithOriginal(product.price, product.currency).original }})
            </span>
          </div>
        </div>
        <div class="flex items-center justify-between mt-4 pt-4 border-t">
          <NuxtLink
            :to="`/suppliers/${product.supplier_id}`"
            class="flex items-center gap-2 text-sm text-muted-foreground hover:text-primary hover:underline">
            {{formatters.getCountryFlag(suppliers.find(s => s.id === product.supplier_id)?.country_code ?? '')}}
            {{ getSupplierName(product.supplier_id) }}
          </NuxtLink>
          <div v-if="!readOnly" class="flex gap-1">
            <Button variant="ghost" size="icon" class="h-8 w-8" :aria-label="`Edit ${product.name}`" @click="emit('edit', product)">
              <Icon name="lucide:pencil" class="w-3 h-3" />
            </Button>
            <Button variant="ghost" size="icon" class="h-8 w-8" :aria-label="`Delete ${product.name}`" @click="emit('delete', product)">
              <Icon name="lucide:trash-2" class="w-3 h-3 text-destructive" />
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  </div>
</template>
