<script setup lang="ts">
/**
 * The product view's main card: image (or the category icon), name, match
 * status, manufacturer, price with the latest change, and stock. Extracted
 * from pages/products/[id]/index.vue (#66).
 */
import { computed } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { productDetailCategoryIcon } from '@/composables/productDetail'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useProductImage } from '@/composables/productImage'

const props = defineProps<{
  product: SupplierProduct
  priceChange: { amount: number; percentage: string; isIncrease: boolean } | null
}>()

const { formatPrice, getMatchStatusColor, getMatchStatusLabel } = useSupplierScraper()
const { imageSrc, onImageError } = useProductImage()
const image = computed(() => imageSrc(props.product))
const categoryIcon = computed(() => productDetailCategoryIcon(props.product.category))
</script>

<template>
  <Card>
    <CardContent class="pt-6">
      <div class="flex items-start gap-4 sm:gap-6">
        <!-- Category Icon / Image -->
        <div v-if="image" class="w-20 h-20 sm:w-32 sm:h-32 rounded-lg overflow-hidden flex-shrink-0 border">
          <img
            :src="image" :alt="product.name" class="w-full h-full object-cover"
            @error="onImageError($event, product)" />
        </div>
        <div
          v-else class="w-20 h-20 sm:w-32 sm:h-32 rounded-lg flex items-center justify-center flex-shrink-0"
          :class="categoryIcon.bg">
          <Icon
            :name="categoryIcon.icon" class="w-10 h-10 sm:w-16 sm:h-16"
            :class="categoryIcon.color" />
        </div>

        <!-- Details -->
        <div class="flex-1 min-w-0">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1 mb-2">
            <h2 class="text-2xl font-bold min-w-0 break-words">{{ product.name }}</h2>
            <Badge variant="outline" :class="getMatchStatusColor(product.match_status || 'pending')">
              {{ getMatchStatusLabel(product.match_status || 'pending') }}
            </Badge>
          </div>

          <p v-if="product.manufacturer" class="text-lg text-muted-foreground mb-4">
            {{ product.manufacturer }}
          </p>

          <div class="flex flex-wrap gap-4">
            <div class="flex items-center gap-2">
              <span class="text-3xl font-bold">{{ formatPrice(product.price, product.currency)
                }}</span>
              <div
                v-if="priceChange" class="flex items-center gap-1"
                :class="priceChange.isIncrease ? 'text-red-500' : 'text-green-500'">
                <Icon
                  :name="priceChange.isIncrease ? 'lucide:trending-up' : 'lucide:trending-down'"
                  class="w-4 h-4" />
                <span class="text-sm">{{ priceChange.isIncrease ? '+' : '' }}{{
                  priceChange.percentage }}%</span>
              </div>
            </div>
            <Badge
              v-if="product.in_stock" variant="default"
              class="bg-green-700 hover:bg-green-800">
              <Icon name="lucide:check" class="w-3 h-3 mr-1" />
              In Stock
            </Badge>
            <Badge v-else variant="secondary">
              <Icon name="lucide:x" class="w-3 h-3 mr-1" />
              Out of Stock
            </Badge>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
