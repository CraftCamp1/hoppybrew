<script setup lang="ts">
/**
 * The four figures at the top of Manage Inventory's Dashboard tab: items,
 * value, low inventory and expiring soon.
 *
 * Extracted from pages/inventory/manage.vue (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { InventoryDashboard } from '~/composables/useInventoryLedger'
import { useStockCurrency } from '@/composables/inventoryManage'

// In the currency picked for the app, 0 as a price (#538).
const formatCost = useStockCurrency()

defineProps<{
  dashboard: InventoryDashboard | null
}>()
</script>

<template>
  <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
    <Card>
      <CardHeader class="pb-2">
        <CardTitle class="text-sm font-medium text-muted-foreground">
          Total Items
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div class="text-2xl font-bold">{{ dashboard?.total_items || 0 }}</div>
      </CardContent>
    </Card>
    <Card>
      <CardHeader class="pb-2">
        <CardTitle class="text-sm font-medium text-muted-foreground flex items-center gap-2">
          <Icon name="lucide:dollar-sign" class="h-4 w-4 text-good" />
          Total Value
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div class="text-2xl font-bold">{{ formatCost(dashboard?.total_value) }}</div>
      </CardContent>
    </Card>
    <Card :class="{ 'border-bad': (dashboard?.low_stock_count || 0) > 0 }">
      <CardHeader class="pb-2">
        <CardTitle class="text-sm font-medium text-muted-foreground flex items-center gap-2">
          <Icon name="lucide:triangle-alert" class="h-4 w-4 text-destructive" />
          Low Inventory
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div class="text-2xl font-bold text-destructive">{{ dashboard?.low_stock_count || 0 }}</div>
      </CardContent>
    </Card>
    <Card :class="{ 'border-warn': (dashboard?.expiring_soon_count || 0) > 0 }">
      <CardHeader class="pb-2">
        <CardTitle class="text-sm font-medium text-muted-foreground flex items-center gap-2">
          <Icon name="lucide:calendar" class="h-4 w-4 text-warn" />
          Expiring Soon
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div class="text-2xl font-bold text-warn">{{ dashboard?.expiring_soon_count || 0
          }}</div>
      </CardContent>
    </Card>
  </div>
</template>
