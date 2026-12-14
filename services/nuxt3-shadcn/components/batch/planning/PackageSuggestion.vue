<script setup lang="ts">
/**
 * The packages an order dialog suggests buying, what they cost and where the
 * sizes came from (#39): the supplier's own sizes, or -- labelled as such --
 * the fixed fallback rule when the product has no size data.
 *
 * Shared by the fermentable, hop and misc order dialogs. Presentational: the
 * suggestion is worked out in `useBatchIngredientOrders`; "Use" emits the
 * suggested amount.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import {
  describePackages,
  describeSource,
  formatPackageAmount,
  isSuggestedAmount,
  type PackageSuggestion,
} from '@/composables/packageSuggestion'
import { formatCurrency } from '@/composables/useSupplierCatalog'

const props = defineProps<{
  suggestion: PackageSuggestion | null
  /** The amount now in the dialog, in the suggestion's unit. */
  amount: number
}>()

const emit = defineEmits<{
  use: [amount: number]
}>()

const headline = computed(() => {
  const s = props.suggestion
  if (!s || s.kind === 'covered') return ''
  const total = formatPackageAmount(s.total, s.unit)
  if (s.kind === 'fallback') return total
  const cost = s.cost != null ? ` · ${formatCurrency(s.cost, s.currency)}` : ''
  const packages = describePackages(s)
  const sameAsTotal = s.lines.length === 1 && s.lines[0].count === 1
  return sameAsTotal ? `${packages}${cost}` : `${packages} = ${total}${cost}`
})

const showUse = computed(
  () =>
    !!props.suggestion &&
    props.suggestion.kind !== 'covered' &&
    props.suggestion.total > 0 &&
    (props.suggestion.kind === 'fallback'
      ? Math.abs(props.amount - props.suggestion.total) > 1e-9
      : !isSuggestedAmount(props.suggestion, props.amount))
)
</script>

<template>
  <div
    v-if="suggestion"
    class="rounded-md border p-3 text-sm space-y-1"
    :class="suggestion.kind === 'fallback' ? 'border-dashed' : ''"
    data-testid="package-suggestion"
    :data-kind="suggestion.kind"
  >
    <template v-if="suggestion.kind === 'covered'">
      <div class="text-muted-foreground" data-testid="package-suggestion-covered">
        Stock covers the batch — nothing is short.
      </div>
    </template>
    <template v-else>
      <div class="flex items-center justify-between gap-2">
        <div class="min-w-0">
          <span class="text-muted-foreground">Suggested:</span>
          <span class="font-medium ml-1" data-testid="package-suggestion-packages">{{ headline }}</span>
        </div>
        <Button
          v-if="showUse"
          variant="outline"
          size="sm"
          class="h-7 shrink-0"
          data-testid="package-suggestion-use"
          @click="emit('use', suggestion.total)"
        >
          Use
        </Button>
      </div>
      <div class="text-xs text-muted-foreground" data-testid="package-suggestion-source">
        {{ describeSource(suggestion) }}
      </div>
    </template>
  </div>
</template>
