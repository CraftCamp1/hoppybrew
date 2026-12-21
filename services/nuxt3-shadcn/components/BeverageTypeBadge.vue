<script setup lang="ts">
/**
 * What a recipe or a batch makes: Beer, Cider, ... (docs/beverage-types.md).
 *
 * One component wherever the type is shown, so the label, the icon and the
 * colours come from `lib/beverageTypes.ts` and nowhere else. A value this
 * build does not know, or none at all, reads as the default type -- every row
 * from before the column is a beer.
 *
 * The list pages only render it while their list holds more than one type
 * (`useBeverageTypeFilter().visible`): beside nothing but beer it says
 * nothing.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import { beverageTypeDefinition } from '@/lib/beverageTypes'

const props = defineProps<{
  /** The row's `beverage_type`, as the API sent it. */
  type?: string | null
}>()

const definition = computed(() => beverageTypeDefinition(props.type))
</script>

<template>
  <span
    class="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium"
    :class="definition.badgeClass"
    :data-testid="`beverage-type-badge-${definition.key}`"
  >
    <Icon :name="definition.icon" class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
    {{ definition.label }}
  </span>
</template>
