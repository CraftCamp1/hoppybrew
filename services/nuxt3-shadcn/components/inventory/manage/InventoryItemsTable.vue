<script setup lang="ts">
/**
 * Manage Inventory's item list: what is on hand, at what cost, when it
 * expires and where it is kept, with Purchase / Use / Adjust / History /
 * Delete on each row. With nothing to show, an empty state that offers to
 * add the first item.
 *
 * Extracted from pages/inventory/manage.vue (#66); every button is an event.
 */
import { tx } from '@/lib/translate'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { StockItem } from '~/composables/useInventoryLedger'
import {
  expiresSoon,
  useStockCurrency,
  formatStockDate,
  formatStockQuantity,
} from '@/composables/inventoryManage'

// In the currency picked for the app, 0 as a price (#538).
const formatCost = useStockCurrency()

defineProps<{
  items: StockItem[]
}>()

const emit = defineEmits<{
  'add-item': []
  purchase: [item: StockItem]
  use: [item: StockItem]
  adjust: [item: StockItem]
  history: [item: StockItem]
  delete: [item: StockItem]
}>()
</script>

<template>
  <!-- Empty State -->
  <Card v-if="items.length === 0" class="text-center py-12">
    <CardContent>
      <Icon name="lucide:package" class="mx-auto h-12 w-12 text-muted-foreground mb-4" />
      <h3 class="text-lg font-semibold mb-2">No inventory items</h3>
      <p class="text-muted-foreground mb-4">
        Add your first inventory item to start tracking inventory
      </p>
      <Button @click="emit('add-item')">
        <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
        Add Inventory Item
      </Button>
    </CardContent>
  </Card>

  <!-- Items Table -->
  <Card v-else>
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Item</TableHead>
          <TableHead>Category</TableHead>
          <TableHead class="text-right">On Hand</TableHead>
          <TableHead class="text-right">Avg Cost</TableHead>
          <TableHead>Expiry</TableHead>
          <TableHead>Location</TableHead>
          <TableHead class="text-right">Actions</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow v-for="item in items" :key="item.id"
          :class="{ 'bg-bad/10': item.is_low_stock }">
          <TableCell>
            <div class="font-medium">{{ item.name }}</div>
            <div v-if="item.subcategory" class="text-xs text-muted-foreground">
              {{ item.subcategory }}
            </div>
          </TableCell>
          <TableCell>
            <Badge variant="outline">{{ tx(item.category) }}</Badge>
          </TableCell>
          <TableCell class="text-right">
            <span :class="{ 'text-destructive font-bold': item.is_low_stock }">
              {{ formatStockQuantity(item.current_stock, item.current_stock_unit) }}
            </span>
            <div v-if="item.reorder_point" class="text-xs text-muted-foreground">
              Reorder at {{ formatStockQuantity(item.reorder_point, item.default_unit) }}
            </div>
          </TableCell>
          <TableCell class="text-right">
            {{ formatCost(item.average_cost) }}
          </TableCell>
          <TableCell>
            <span v-if="item.nearest_expiry" :class="{
              'text-destructive': expiresSoon(item.nearest_expiry)
            }">
              {{ formatStockDate(item.nearest_expiry) }}
            </span>
            <span v-else class="text-muted-foreground">–</span>
          </TableCell>
          <TableCell>
            <div v-if="item.storage_location" class="flex items-center gap-1 text-sm">
              <Icon name="lucide:map-pin" class="h-3 w-3" />
              {{ item.storage_location }}
            </div>
            <span v-else class="text-muted-foreground">–</span>
          </TableCell>
          <TableCell class="text-right">
            <div class="flex justify-end gap-1">
              <Button variant="ghost" size="sm" title="Purchase"
                @click="emit('purchase', item)">
                <Icon name="lucide:plus" class="h-4 w-4 text-good" />
              </Button>
              <Button variant="ghost" size="sm" title="Use"
                @click="emit('use', item)">
                <Icon name="lucide:minus" class="h-4 w-4 text-neutral" />
              </Button>
              <Button variant="ghost" size="sm" title="Adjust"
                @click="emit('adjust', item)">
                <Icon name="lucide:square-pen" class="h-4 w-4" />
              </Button>
              <Button variant="ghost" size="sm" title="View History"
                @click="emit('history', item)">
                <Icon name="lucide:rotate-ccw-clock" class="h-4 w-4" />
              </Button>
              <Button variant="ghost" size="sm"
                class="text-destructive hover:text-destructive" title="Delete"
                @click="emit('delete', item)">
                <Icon name="lucide:trash" class="h-4 w-4" />
              </Button>
            </div>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </Card>
</template>
