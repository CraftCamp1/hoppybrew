<script setup lang="ts">
/**
 * Water additions card for the batch planning phase.
 *
 * Presentational: lists water-agent misc additions with stock/on-order status
 * and shopping-list actions. Extracted from the oversized BatchPlanningPhase.vue
 * (#66). Takes the rows via props and emits `order` / `removeOrder` (each with
 * the row's `_idx`) for the parent to handle.
 */
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { tx } from '@/lib/translate'

interface WaterMisc {
  _idx: number
  name: string
  use?: string
  amount: number
  unit?: string
  stockAmount: number
  onOrder?: boolean
}

defineProps<{
  waterMiscs: WaterMisc[]
  /** A viewer: no shopping-list actions (#628). */
  readOnly?: boolean
}>()
defineEmits<{
  (e: 'order', idx: number): void
  (e: 'removeOrder', idx: number): void
}>()
</script>

<template>
  <Card v-if="waterMiscs.length > 0">
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon name="mdi:water" class="h-5 w-5 text-water" />
        Water Additions
      </CardTitle>
    </CardHeader>
    <CardContent>
      <div class="grid sm:grid-cols-2 md:grid-cols-3 gap-3">
        <div
          v-for="misc in waterMiscs"
          :key="misc._idx"
          class="flex items-center justify-between rounded-lg border px-3 py-2"
        >
          <div>
            <p class="font-medium text-sm">{{ misc.name }}</p>
            <p class="text-xs text-muted-foreground">{{ tx(misc.use || '') }}</p>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-sm font-medium">{{ misc.amount }}{{ misc.unit }}</span>
            <Badge
              v-if="misc.stockAmount >= misc.amount"
              variant="default"
              class="text-xs bg-good text-good-foreground"
            >
              <Icon name="mdi:check" class="h-3 w-3" />
            </Badge>
            <Badge
              v-else-if="misc.onOrder"
              variant="default"
              class="text-xs bg-neutral text-neutral-foreground"
            >
              <Icon name="mdi:truck-delivery" class="h-3 w-3" />
            </Badge>
            <Badge v-else variant="destructive" class="text-xs">Need</Badge>
            <Button
              v-if="!readOnly && !misc.onOrder"
              variant="ghost"
              size="sm"
              class="h-6 w-6 p-0"
              :title="tx('Add {0} to shopping list', [misc.name])"
              @click="$emit('order', misc._idx)"
            >
              <Icon name="mdi:cart-plus" class="h-3.5 w-3.5 text-muted-foreground hover:text-primary" />
            </Button>
            <Button
              v-else-if="!readOnly"
              variant="ghost"
              size="sm"
              class="h-6 w-6 p-0"
              :title="tx('Remove {0} from shopping list', [misc.name])"
              @click="$emit('removeOrder', misc._idx)"
            >
              <Icon name="mdi:cart-remove" class="h-3.5 w-3.5 text-neutral hover:text-destructive" />
            </Button>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
