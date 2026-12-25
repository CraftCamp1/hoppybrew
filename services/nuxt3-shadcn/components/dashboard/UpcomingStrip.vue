<script setup lang="ts">
/**
 * "Next up": the next 14 days of tasks for ongoing batches, with countdowns.
 *
 * Overdue and due-today tasks are in "Needs attention" instead -- the strip is
 * what is coming, not what is late. Milestones (dry hop, cold crash, keg day,
 * ready) are marked, because those are the days that cannot slip.
 */
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import type { UpcomingItem } from '@/composables/useDashboardSummary'
import { tx, uiLocale } from '@/lib/translate'

defineProps<{ items: UpcomingItem[] }>()

const countdown = (days: number) =>
  days === 0 ? 'today' : days === 1 ? 'tomorrow' : tx('in {0} days', [days])

const dayLabel = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString(uiLocale(), {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
</script>

<template>
  <Card data-testid="upcoming">
    <CardHeader class="pb-2">
      <CardTitle class="flex items-center gap-ha-sm text-ha-lg">
        <Icon name="mdi:calendar" class="h-5 w-5 text-water" /> Next up
      </CardTitle>
      <CardDescription>The next 14 days</CardDescription>
    </CardHeader>
    <CardContent>
      <p v-if="!items.length" class="text-sm text-muted-foreground">
        Nothing scheduled in the next 14 days.
      </p>
      <ol v-else class="grid gap-1">
        <li v-for="item in items" :key="item.task_id" data-testid="upcoming-item">
          <NuxtLink
            :to="`/batches/${item.batch_id}`"
            class="flex items-center gap-3 rounded -mx-2 px-2 py-1.5 hover:bg-muted/50"
          >
            <span class="w-24 shrink-0 text-xs text-muted-foreground">{{ dayLabel(item.date) }}</span>
            <span class="min-w-0 flex-1">
              <span class="flex items-center gap-1 text-sm" :class="item.is_milestone ? 'font-medium' : ''">
                <Icon v-if="item.is_milestone" name="mdi:check-circle-outline" class="h-3.5 w-3.5 text-muted-foreground" />
                {{ item.title }}
              </span>
              <span class="block truncate text-xs text-muted-foreground">{{ item.batch_name }}</span>
            </span>
            <span class="shrink-0 text-xs tabular-nums text-muted-foreground">{{ countdown(item.days_until) }}</span>
          </NuxtLink>
        </li>
      </ol>
    </CardContent>
  </Card>
</template>
