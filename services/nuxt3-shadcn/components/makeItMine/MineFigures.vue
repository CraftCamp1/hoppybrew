<script setup lang="ts">
/** What the version comes out at, each figure over the original's. */
import { computed } from 'vue'
import BeerGlass from '@/components/BeerGlass.vue'
import { recipeDetailSrmColor } from '@/composables/recipeDetail'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { useCurrency } from '@/composables/useCurrency'
import type { MakeItMine } from '@/composables/useMakeItMine'
import { storedColourIn } from '@/lib/colour'
import type { Figures } from '@/lib/makeItMine/types'

const props = defineProps<{ mine: MakeItMine }>()
const { formatPrice } = useCurrency()
const colourUnit = useColourUnit()

const both = computed(() => props.mine.figures.value)
const say = (value: number | null | undefined, digits: number) => (value === null || value === undefined ? '--' : value.toFixed(digits))
const rows = computed(() => {
  const of = (key: keyof Figures, digits: number, unit = '') => ({
    yours: `${say(both.value?.yours[key], digits)}${unit}`,
    original: `${say(both.value?.original[key], digits)}${unit}`,
  })
  const colour = (from: Figures | undefined) => say(storedColourIn(from?.srm ?? null, colourUnit.value), 0)
  return [
    { label: 'OG', ...of('og', 3) },
    { label: 'FG', ...of('fg', 3) },
    { label: 'ABV', ...of('abv', 1, '%') },
    { label: 'IBU', ...of('ibu', 0) },
    { label: colourUnitLabel(colourUnit.value), yours: colour(both.value?.yours), original: colour(both.value?.original) },
  ]
})
const sum = computed(() => props.mine.way.value?.buying)
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-6 gap-y-3" data-testid="mine-figures">
    <BeerGlass :fill-color="recipeDetailSrmColor(both?.yours.srm)" :size="44" aria-hidden="true" />
    <dl class="flex flex-wrap gap-x-6 gap-y-3">
      <div v-for="row in rows" :key="row.label">
        <dt class="text-xs text-muted-foreground">{{ row.label }}</dt>
        <dd class="text-xl font-bold leading-tight tabular-nums">{{ row.yours }}</dd>
        <dd class="text-xs text-muted-foreground tabular-nums">was {{ row.original }}</dd>
      </div>
      <div v-if="sum && sum.parcels.length">
        <dt class="text-xs text-muted-foreground">To buy</dt>
        <dd class="text-xl font-bold leading-tight tabular-nums">{{ formatPrice(sum.sum, 'EUR') }}</dd>
        <dd class="text-xs text-muted-foreground">with delivery</dd>
      </div>
    </dl>
  </div>
</template>
