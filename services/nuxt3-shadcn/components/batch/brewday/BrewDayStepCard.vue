<script setup lang="ts">
/**
 * One collapsible step card of the brewing phase: its icon and name, a
 * chevron, and its contents while it is open.
 *
 * The guided brew day drew this inline for each of its five phases
 * (BrewDayWorkflow.vue); it is a component so the must workflow of a cider
 * batch (must/MustWorkflow.vue) shows its steps in the same card and not in
 * a copy of it. The markup is what the brew day rendered.
 *
 * The contents are unmounted while the card is closed, as before: state that
 * must outlive that lives in the workflow, not in a card.
 */
import { Card, CardContent } from '@/components/ui/card'

defineProps<{
  icon: string
  label: string
  open: boolean
}>()

defineEmits<{ toggle: [] }>()
</script>

<template>
  <Card>
    <button
      type="button"
      class="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
      @click="$emit('toggle')"
    >
      <span class="flex items-center gap-2.5">
        <Icon :name="icon" class="h-5 w-5 text-stage-brewing" />
        <span class="font-medium">{{ label }}</span>
        <slot name="badge" />
      </span>
      <Icon
        name="lucide:chevron-down"
        class="h-4 w-4 text-muted-foreground transition-transform"
        :class="open ? 'rotate-180' : ''"
      />
    </button>

    <CardContent v-if="open" class="border-t pt-3">
      <slot />
    </CardContent>
  </Card>
</template>
