<script setup lang="ts" generic="T extends string">
/**
 * The list/grid switch of a list page (#122): one segmented button group, each
 * button named for screen readers and marked pressed when it is the current
 * view. Pages keep their own mode names ('table' | 'cards', 'grid' | 'table')
 * and their own persistence (`useViewMode`).
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { TABLE_AND_CARDS, type ListViewOption } from './listViewOptions'

const props = defineProps<{
  /** Defaults to table + cards. */
  options?: ListViewOption<T>[]
}>()
const mode = defineModel<T>({ required: true })
const views = computed(
  () => props.options ?? (TABLE_AND_CARDS as unknown as ListViewOption<T>[])
)
</script>

<template>
  <div class="flex rounded-md border" role="group" aria-label="View" data-testid="list-view-toggle">
    <Button
      v-for="(option, i) in views"
      :key="option.value"
      type="button"
      variant="ghost"
      size="icon"
      :class="[
        { 'bg-muted': mode === option.value },
        i > 0 ? 'rounded-l-none border-l' : '',
        i < views.length - 1 ? 'rounded-r-none' : '',
      ]"
      :aria-label="option.label"
      :title="option.label"
      :aria-pressed="mode === option.value"
      :data-testid="`list-view-${option.value}`"
      @click="mode = option.value"
    >
      <Icon :name="option.icon" class="h-4 w-4" aria-hidden="true" />
    </Button>
  </div>
</template>
