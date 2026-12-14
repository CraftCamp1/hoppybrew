<script setup lang="ts">
/**
 * The product view's "Timestamps" card: first and last seen on the shop,
 * created and updated here. Extracted from pages/products/[id]/index.vue
 * (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatProductDate } from '@/composables/productDetail'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

defineProps<{ product: SupplierProduct }>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:clock" class="w-5 h-5" />
        Timestamps
      </CardTitle>
    </CardHeader>
    <CardContent>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div>
          <p class="text-sm text-muted-foreground">First Seen</p>
          <p class="font-medium">{{ formatProductDate(product.first_seen_at) }}</p>
        </div>
        <div>
          <p class="text-sm text-muted-foreground">Last Seen</p>
          <p class="font-medium">{{ formatProductDate(product.last_seen_at) }}</p>
        </div>
        <div>
          <p class="text-sm text-muted-foreground">Created</p>
          <p class="font-medium">{{ formatProductDate(product.created_at) }}</p>
        </div>
        <div>
          <p class="text-sm text-muted-foreground">Updated</p>
          <p class="font-medium">{{ formatProductDate(product.updated_at) }}</p>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
