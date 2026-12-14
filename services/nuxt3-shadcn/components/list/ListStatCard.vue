<script setup lang="ts">
/**
 * One figure tile in a list page's stats row (#122): a tinted icon, the
 * number and its label. A tile that filters the list is a real button
 * (keyboard and screen reader reachable) and shows a ring while its filter is
 * on; a tile that only informs is a plain box.
 */
import { computed } from 'vue'
import { cn } from '@/lib/utils'

const props = withDefaults(
  defineProps<{
    label: string
    value: string | number
    icon: string
    /** Classes for the icon's tile, e.g. 'bg-amber-100 text-amber-600 dark:…'. */
    tone?: string
    /** Clickable: renders a button and emits `select`. */
    interactive?: boolean
    /** This tile's filter is the one applied. */
    active?: boolean
  }>(),
  { tone: 'bg-primary/10 text-primary', interactive: false, active: false }
)
const emit = defineEmits<{ select: [] }>()

const classes = computed(() =>
  cn(
    'flex w-full min-w-0 items-center gap-3 rounded-lg border bg-card p-3 text-left text-card-foreground shadow-sm',
    props.interactive &&
      'cursor-pointer transition-colors hover:border-primary/50 hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
    props.active && 'ring-2 ring-primary'
  )
)
</script>

<template>
  <component
    :is="interactive ? 'button' : 'div'"
    :type="interactive ? 'button' : undefined"
    :class="classes"
    :aria-pressed="interactive ? active : undefined"
    data-testid="list-stat"
    @click="interactive && emit('select')"
  >
    <span :class="cn('flex h-9 w-9 shrink-0 items-center justify-center rounded-lg', tone)">
      <Icon :name="icon" class="h-4 w-4" aria-hidden="true" />
    </span>
    <span class="min-w-0">
      <span class="block text-xl font-bold leading-tight tabular-nums" data-testid="list-stat-value">{{ value }}</span>
      <span class="block truncate text-xs text-muted-foreground">{{ label }}</span>
    </span>
  </component>
</template>
