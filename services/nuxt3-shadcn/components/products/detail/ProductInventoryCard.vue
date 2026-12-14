<script setup lang="ts">
/**
 * The product view's Inventory card: what is on hand of this product in the
 * stock ledger, the nearest expiry, and the linked inventory items. Extracted
 * from pages/products/[id]/index.vue (#66).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { StockItem } from '@/composables/useInventoryLedger'
import { localDate } from '@/composables/calendarDay'

defineProps<{
  items: StockItem[]
  loading: boolean
  error: string | null
  summary: { totalStock: number; unit: string; nearestExpiry: string | null | undefined } | null
}>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:package" class="w-5 h-5" />
        Inventory
      </CardTitle>
      <CardDescription>Your on-hand inventory and expiry information</CardDescription>
    </CardHeader>
    <CardContent>
      <div v-if="loading" class="text-muted-foreground">
        Loading inventory...
      </div>
      <Alert v-else-if="error" variant="destructive">
        <Icon name="lucide:alert-circle" class="w-4 h-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>
      <div v-else-if="items.length === 0" class="text-muted-foreground">
        No inventory entries for this product yet. Add it to your shopping list and mark it as received to create an inventory entry.
      </div>
      <div v-else class="space-y-4">
        <div class="flex flex-wrap gap-3">
          <Badge variant="outline">
            On hand: {{ summary?.totalStock }} {{ summary?.unit }}
          </Badge>
          <Badge v-if="summary?.nearestExpiry" variant="outline">
            Nearest expiry: {{ localDate(summary.nearestExpiry)?.toLocaleDateString('en-GB') }}
          </Badge>
        </div>

        <div class="rounded-lg border border-border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow class="hover:bg-transparent border-border">
                <TableHead>Inventory Item</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>On Hand</TableHead>
                <TableHead>Nearest Expiry</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="item in items" :key="item.id" class="border-border">
                <TableCell class="font-medium">
                  <NuxtLink :to="`/inventory/items/${item.id}`" class="text-primary hover:underline">
                    {{ item.name }}
                  </NuxtLink>
                </TableCell>
                <TableCell>{{ item.category || '—' }}</TableCell>
                <TableCell>{{ item.current_stock ?? 0 }} {{ item.current_stock_unit || item.default_unit }}</TableCell>
                <TableCell>
                  {{ localDate(item.nearest_expiry)?.toLocaleDateString('en-GB') ?? '—' }}
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
