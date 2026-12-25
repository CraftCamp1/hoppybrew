<script setup lang="ts">
/**
 * The Product Catalog's table view: one row per product, with selection,
 * sortable columns, stock and match status tooltips, and row actions.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: the rows,
 * the sort and the selection come from the page, and every action is an emit.
 *
 * The name and the picture are links to the product (#711); the row itself
 * is not, so the price and the rest of the row are only text.
 */
import { computed } from 'vue'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import type { ScrapingSupplier, SupplierProduct } from '~/composables/useSupplierScraper'
import type { ProductSortField } from '@/composables/useProductFilters'
import { useProductImage } from '@/composables/productImage'
import {
  formatLastSeen,
  matchStatusTooltip,
  productCategoryIcon,
  productCategoryIconBackground,
  productStockTooltip,
  productUnitPrice,
  type ProductCatalogFormatters,
} from '@/composables/productCatalog'

const { imageSrc, onImageError } = useProductImage()

const props = defineProps<{
  products: SupplierProduct[]
  suppliers: ScrapingSupplier[]
  sortBy: ProductSortField
  sortOrder: 'asc' | 'desc'
  selectAll: boolean
  selectedProducts: Set<number>
  formatters: ProductCatalogFormatters
  /** A viewer: the edit and delete buttons are not offered (#767). */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'toggle-select-all': []
  'toggle-sort': [field: ProductSortField]
  'toggle-select': [productId: number]
  edit: [product: SupplierProduct]
  delete: [product: SupplierProduct]
}>()

const isProductSelected = (productId: number) => props.selectedProducts.has(productId)
const suppliersById = computed(() => {
  const map = new Map<number, ScrapingSupplier>()
  for (const supplier of props.suppliers) {
    if (supplier.id != null && !map.has(supplier.id)) map.set(supplier.id, supplier)
  }
  return map
})
const getSupplierName = (supplierId: number) =>
  suppliersById.value.get(supplierId)?.name || 'Unknown'
const getSupplierFlag = (supplierId: number) =>
  props.formatters.getCountryFlag(suppliersById.value.get(supplierId)?.country_code ?? '')
</script>

<template>
  <Card>
    <CardContent class="pt-4">
      <div class="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead class="w-[40px]">
                <Checkbox :checked="selectAll" aria-label="Select all products" @update:checked="emit('toggle-select-all')" />
              </TableHead>
              <TableHead class="w-[50px]">Cat.</TableHead>
              <TableHead class="cursor-pointer" @click="emit('toggle-sort', 'name')">
                Product
                <Icon
                  v-if="sortBy === 'name'"
                  :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'"
                  class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead class="cursor-pointer" @click="emit('toggle-sort', 'price')">
                Price
                <Icon
                  v-if="sortBy === 'price'"
                  :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'"
                  class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead>Unit Price</TableHead>
              <TableHead>Stock</TableHead>
              <TableHead class="cursor-pointer" @click="emit('toggle-sort', 'supplier')">
                Supplier
                <Icon
                  v-if="sortBy === 'supplier'"
                  :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'"
                  class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead>Status</TableHead>
              <TableHead v-if="!readOnly" class="w-[100px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow
              v-for="product in products" :key="product.id"
              class="hover:bg-muted/50"
              :class="{ 'bg-muted/30': isProductSelected(product.id!) }">
              <TableCell>
                <Checkbox
                  :checked="isProductSelected(product.id!)" :aria-label="`Select ${product.name}`"
                  @update:checked="() => emit('toggle-select', product.id!)" />
              </TableCell>
              <TableCell>
                <!-- Product image or category icon fallback; opens the product -->
                <NuxtLink
                  v-if="imageSrc(product)" :to="`/products/${product.id}`" tabindex="-1" aria-hidden="true"
                  class="block w-8 h-8 rounded-lg overflow-hidden border" data-testid="product-row-image">
                  <img
                    :src="imageSrc(product)!" alt="" loading="lazy"
                    class="w-full h-full object-cover" @error="onImageError($event, product)" />
                </NuxtLink>
                <NuxtLink
                  v-else :to="`/products/${product.id}`" tabindex="-1" aria-hidden="true"
                  class="w-8 h-8 rounded-lg flex items-center justify-center" data-testid="product-row-image"
                  :class="productCategoryIconBackground(product.category)">
                  <Icon
                    :name="productCategoryIcon(product.category).icon" class="w-4 h-4"
                    :class="productCategoryIcon(product.category).color" />
                </NuxtLink>
              </TableCell>
              <TableCell>
                <div>
                  <NuxtLink
                    :to="`/products/${product.id}`" class="font-medium hover:text-primary hover:underline"
                    data-testid="product-row-name">{{ product.name }}</NuxtLink>
                  <div v-if="product.manufacturer" class="text-sm text-muted-foreground">
                    {{ product.manufacturer }}
                  </div>
                </div>
              </TableCell>
              <TableCell>
                <div>
                  <span class="font-medium">{{ formatters.formatPrice(product.price, product.currency)
                    }}</span>
                  <div
                    v-if="product.currency && product.currency !== formatters.displayCurrency"
                    class="text-xs text-muted-foreground">
                    ({{ formatters.formatPriceWithOriginal(product.price, product.currency).original }})
                  </div>
                </div>
                <div v-if="product.package_size" class="text-xs text-muted-foreground">
                  {{ product.package_size }}{{ product.package_unit || '' }}
                </div>
              </TableCell>
              <TableCell>
                <span class="text-sm text-muted-foreground">{{ productUnitPrice(product, formatters.formatPrice).display
                  }}</span>
              </TableCell>
              <TableCell>
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <div class="inline-block">
                        <Badge
                          v-if="product.in_stock" variant="default"
                          class="bg-good hover:bg-good/90 cursor-help">
                          <Icon name="lucide:check" class="w-3 h-3 mr-1" />
                          In Stock
                        </Badge>
                        <Badge v-else variant="secondary" class="cursor-help">
                          <Icon name="lucide:x" class="w-3 h-3 mr-1" />
                          Out
                        </Badge>
                      </div>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p class="max-w-xs text-xs">{{ productStockTooltip(product) }}</p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
                <div v-if="product.last_seen_at" class="text-xs text-muted-foreground mt-1">
                  {{ formatLastSeen(product.last_seen_at) }}
                </div>
              </TableCell>
              <TableCell>
                <NuxtLink
                  to="/suppliers"
                  class="flex items-center gap-2 hover:text-primary hover:underline"
                  :title="`View supplier: ${getSupplierName(product.supplier_id)}`">
                  {{ getSupplierFlag(product.supplier_id) }}
                  {{ getSupplierName(product.supplier_id) }}
                </NuxtLink>
              </TableCell>
              <TableCell>
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <Badge
                        variant="outline"
                        :class="formatters.getMatchStatusColor(product.match_status || 'pending')"
                        class="cursor-help">
                        {{ formatters.getMatchStatusLabel(product.match_status || 'pending') }}
                      </Badge>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p class="max-w-xs text-xs">{{
                        matchStatusTooltip(product.match_status || 'pending') }}</p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </TableCell>
              <TableCell v-if="!readOnly">
                <div class="flex gap-1">
                  <Button variant="ghost" size="icon" :aria-label="`Edit ${product.name}`" @click="emit('edit', product)">
                    <Icon name="lucide:pencil" class="w-4 h-4" />
                  </Button>
                  <Button variant="ghost" size="icon" :aria-label="`Delete ${product.name}`" @click="emit('delete', product)">
                    <Icon name="lucide:trash-2" class="w-4 h-4 text-destructive" />
                  </Button>
                </div>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </CardContent>
  </Card>
</template>
