<script setup lang="ts">
/**
 * A money tile in a list page's stats row (#122): label and icon, the number
 * of things it covers, the total and the lines that break it down (excl. VAT,
 * VAT). The shopping list and the orders use the same three, so they share
 * one card. Like `ListStatCard`, a tile that filters the list is a real button
 * and shows a ring while its filter is on.
 */
import { computed } from 'vue'
import { badgeVariants } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

const props = withDefaults(
  defineProps<{
    label: string
    icon: string
    /** Classes for the icon, e.g. 'text-yellow-500'. */
    iconClass?: string
    count: number
    /** Pre-formatted, e.g. "48,00 €". */
    total: string
    lines?: string[]
    interactive?: boolean
    active?: boolean
  }>(),
  { iconClass: 'text-primary', lines: () => [], interactive: false, active: false }
)
const emit = defineEmits<{ select: [] }>()

const classes = computed(() =>
  cn(
    'block w-full rounded-lg border bg-card p-ha-md text-left text-card-foreground shadow-sm',
    props.interactive &&
      'cursor-pointer transition-colors hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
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
    data-testid="list-total"
    @click="interactive && emit('select')"
  >
    <span class="flex items-center gap-2 pb-2 text-sm font-medium leading-none text-muted-foreground">
      <Icon :name="icon" :class="cn('h-4 w-4', iconClass)" aria-hidden="true" />
      {{ label }}
      <!-- The badge's look on a span: a button holds only inline content. -->
      <span :class="cn(badgeVariants({ variant: 'secondary' }), 'ml-auto')" data-testid="list-total-count">{{ count }}</span>
    </span>
    <span class="block text-2xl font-bold" data-testid="list-total-value">{{ total }}</span>
    <span v-if="lines.length" class="mt-1 block space-y-0.5 text-xs text-muted-foreground">
      <span v-for="line in lines" :key="line" class="block">{{ line }}</span>
    </span>
  </component>
</template>
