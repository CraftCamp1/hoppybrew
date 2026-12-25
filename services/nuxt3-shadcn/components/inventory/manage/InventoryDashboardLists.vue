<script setup lang="ts">
import { tx } from '@/lib/translate'
import { plural } from '~/lib/plural'
/**
 * The lists under the figures on Manage Inventory's Dashboard tab: low
 * inventory (with a Purchase button each), expiring soon, recent purchases,
 * and the value per category. Each shows only when it has something.
 *
 * Extracted from pages/inventory/manage.vue (#66).
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { InventoryDashboard, StockItem } from '~/composables/useInventoryLedger'
import { useStockCurrency, formatStockDate, formatStockQuantity } from '@/composables/inventoryManage'

// In the currency picked for the app, 0 as a price (#538).
const formatCost = useStockCurrency()

defineProps<{
  dashboard: InventoryDashboard | null
}>()

const emit = defineEmits<{
  purchase: [item: StockItem]
}>()
</script>

<template>
  <!-- Low Inventory Alert -->
  <Card v-if="dashboard?.low_stock_items?.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2 text-destructive">
        <Icon name="lucide:triangle-alert" class="h-5 w-5" />
        Low Inventory Items
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Item</TableHead>
            <TableHead>Category</TableHead>
            <TableHead class="text-right">On Hand</TableHead>
            <TableHead class="text-right">Reorder Point</TableHead>
            <TableHead class="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="item in dashboard.low_stock_items" :key="item.id">
            <TableCell class="font-medium">{{ item.name }}</TableCell>
            <TableCell>
              <Badge variant="outline">{{ tx(item.category) }}</Badge>
            </TableCell>
            <TableCell class="text-right text-destructive font-bold">
              {{ formatStockQuantity(item.current_stock, item.current_stock_unit) }}
            </TableCell>
            <TableCell class="text-right">
              {{ formatStockQuantity(item.reorder_point, item.default_unit) }}
            </TableCell>
            <TableCell class="text-right">
              <Button size="sm" variant="outline" @click="emit('purchase', item)">
                <Icon name="lucide:plus" class="h-4 w-4 mr-1" />
                Purchase
              </Button>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>

  <!-- Expiring Soon -->
  <Card v-if="dashboard?.expiring_soon_items?.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2 text-warn">
        <Icon name="lucide:calendar" class="h-5 w-5" />
        Expiring Soon
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Item</TableHead>
            <TableHead>Expiry Date</TableHead>
            <TableHead class="text-right">On Hand</TableHead>
            <TableHead>Location</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="item in dashboard.expiring_soon_items" :key="item.id">
            <TableCell class="font-medium">{{ item.name }}</TableCell>
            <TableCell class="text-warn font-medium">
              {{ formatStockDate(item.nearest_expiry) }}
            </TableCell>
            <TableCell class="text-right">
              {{ formatStockQuantity(item.current_stock, item.current_stock_unit) }}
            </TableCell>
            <TableCell>{{ item.storage_location || '–' }}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>

  <!-- Recent Purchases -->
  <Card v-if="dashboard?.recent_purchases?.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:rotate-ccw-clock" class="h-5 w-5" />
        Recent Purchases
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Item</TableHead>
            <TableHead class="text-right">Quantity</TableHead>
            <TableHead class="text-right">Cost</TableHead>
            <TableHead>Supplier</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="mv in dashboard.recent_purchases" :key="mv.id">
            <TableCell>{{ formatStockDate(mv.transaction_date) }}</TableCell>
            <TableCell class="font-medium">{{ mv.stock_item_name }}</TableCell>
            <TableCell class="text-right">{{ formatStockQuantity(mv.quantity, mv.unit) }}
            </TableCell>
            <TableCell class="text-right">{{ formatCost(mv.total_cost, mv.currency) }}</TableCell>
            <TableCell>{{ mv.supplier_name || '–' }}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>

  <!-- Category Breakdown -->
  <Card v-if="dashboard?.category_breakdown">
    <CardHeader>
      <CardTitle>Inventory by Category</CardTitle>
    </CardHeader>
    <CardContent>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div v-for="(data, category) in dashboard.category_breakdown" :key="category"
          class="p-4 border rounded-lg">
          <div class="text-sm text-muted-foreground capitalize">{{ tx(String(category)) }}</div>
          <div class="text-xl font-bold">{{ plural(data.count, 'item') }}</div>
          <div class="text-sm text-muted-foreground">{{ formatCost(data.value) }}</div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
