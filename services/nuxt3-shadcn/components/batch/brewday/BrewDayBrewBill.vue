<script setup lang="ts">
/**
 * The brew bill on the Initialization card: what to mill, lay out and build
 * for this batch. Extracted from BrewDayWorkflow.vue (#66).
 */
import type {
  BrewDayFermentableLine,
  BrewDayHopLine,
  BrewDayMiscLine,
  BrewDayYeastLine,
} from '@/composables/brewDay'
import { tx } from '@/lib/translate'

defineProps<{
  fermentables: BrewDayFermentableLine[]
  hops: BrewDayHopLine[]
  miscs: BrewDayMiscLine[]
  yeasts: BrewDayYeastLine[]
}>()
</script>

<template>
  <div class="mt-4 border-t pt-3">
    <p class="mb-2 flex items-center gap-2 text-sm font-medium">
      <Icon name="mdi:receipt-text-outline" class="h-4 w-4 text-stage-brewing" />
      Brew bill
    </p>
    <div class="grid gap-4 sm:grid-cols-2">
      <!-- Fermentables (to mill) -->
      <div>
        <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Fermentables — grind
        </p>
        <ul class="space-y-0.5 text-sm">
          <li v-for="f in fermentables" :key="f.id" class="flex justify-between gap-2">
            <span>{{ f.name }}</span>
            <span class="font-medium tabular-nums">{{ f.amount }} kg</span>
          </li>
          <li v-if="!fermentables.length" class="text-xs text-muted-foreground">None</li>
        </ul>
      </div>
      <!-- Hops -->
      <div>
        <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Hops — lay out
        </p>
        <ul class="space-y-0.5 text-sm">
          <li v-for="h in hops" :key="h.id" class="flex justify-between gap-2">
            <span>{{ h.name }}<span class="text-xs text-muted-foreground"> · {{ tx(h.use || '') }} {{ h.time }}m</span></span>
            <span class="font-medium tabular-nums">{{ h.amount }} g</span>
          </li>
          <li v-if="!hops.length" class="text-xs text-muted-foreground">None</li>
        </ul>
      </div>
      <!-- Misc -->
      <div>
        <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Misc & water salts
        </p>
        <ul class="space-y-0.5 text-sm">
          <li v-for="m in miscs" :key="m.id" class="flex justify-between gap-2">
            <span>{{ m.name }}<span v-if="m.use" class="text-xs text-muted-foreground"> · {{ tx(m.use || '') }}</span></span>
            <span class="font-medium tabular-nums">{{ m.amount }}{{ m.unit || '' }}</span>
          </li>
          <li v-if="!miscs.length" class="text-xs text-muted-foreground">None</li>
        </ul>
      </div>
      <!-- Yeast -->
      <div>
        <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Yeast & nutrients
        </p>
        <ul class="space-y-0.5 text-sm">
          <li v-for="y in yeasts" :key="y.id" class="flex justify-between gap-2">
            <span>{{ y.name }}<span v-if="y.form || y.type" class="text-xs text-muted-foreground"> · {{ [y.form, y.type].filter(Boolean).map((word) => tx(String(word))).join(' ') }}</span></span>
          </li>
          <li v-if="!yeasts.length" class="text-xs text-muted-foreground">None</li>
        </ul>
      </div>
    </div>
  </div>
</template>
