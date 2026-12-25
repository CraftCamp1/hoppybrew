<script setup lang="ts">
/**
 * The product view's "Price History": each recorded price, newest first,
 * with the change from the one before. Extracted from
 * pages/products/[id]/index.vue (#66).
 */
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { formatProductDate, type PriceRecord } from '@/composables/productDetail'

defineProps<{ priceHistory: PriceRecord[] }>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:trending-up" class="w-5 h-5 text-here" />
        Price History
      </CardTitle>
      <CardDescription>Track price changes over time</CardDescription>
    </CardHeader>
    <CardContent>
      <div v-if="priceHistory.length === 0" class="text-center py-8 text-muted-foreground">
        <Icon name="lucide:history" class="w-12 h-12 mx-auto mb-2 opacity-30" />
        <p>No price history available yet</p>
        <p class="text-sm">Price changes will be recorded as the product is updated</p>
      </div>
      <div v-else class="space-y-2">
        <div
          v-for="(record, index) in priceHistory" :key="index"
          class="flex items-center justify-between py-3 border-b last:border-0">
          <div class="flex items-center gap-3">
            <div class="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center">
              <Icon name="lucide:dollar-sign" class="w-4 h-4 text-primary" />
            </div>
            <div>
              <span class="text-sm text-muted-foreground">{{ formatProductDate(record.recorded_at)
                }}</span>
              <div v-if="index < priceHistory.length - 1" class="text-xs text-muted-foreground">
                {{ (record.price - priceHistory[index + 1].price) > 0 ? '+' : '' }}{{
                  (record.price - priceHistory[index + 1].price).toFixed(2) }} {{ record.currency
                }}
              </div>
            </div>
          </div>
          <div class="text-lg font-bold">
            {{ record.price.toFixed(2) }} {{ record.currency }}
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
