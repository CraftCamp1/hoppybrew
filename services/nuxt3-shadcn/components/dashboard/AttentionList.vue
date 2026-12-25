<script setup lang="ts">
/**
 * "Needs attention": one line per problem, each a link to where it is fixed.
 *
 * Severity is never colour alone: every line carries an icon and a word
 * (Critical / Warning / Note) next to its colour, so it reads in greyscale and
 * for colour-blind brewers. The parent renders this only when there is
 * something to say -- an empty "all good" box would just push the vessels down.
 */
import { fromServer } from '@/lib/translateServer'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { AttentionItem, Severity } from '@/composables/useDashboardSummary'
import { tx } from '@/lib/translate'

defineProps<{ items: AttentionItem[] }>()

const LOOK: Record<Severity, { icon: string; word: string; mark: string }> = {
  critical: { icon: 'mdi:alert-circle', word: tx('Critical'), mark: 'text-bad' },
  warning: { icon: 'mdi:alert', word: tx('Warning'), mark: 'text-warn' },
  info: { icon: 'mdi:information-outline', word: tx('Note'), mark: 'text-water' },
}
</script>

<template>
  <Card data-testid="attention" class="border-warn/40">
    <CardHeader class="pb-2">
      <CardTitle class="flex items-center gap-ha-sm text-ha-lg">
        <Icon name="mdi:alert" class="h-5 w-5 text-warn" />
        Needs attention
        <span class="text-sm font-normal text-muted-foreground">({{ items.length }})</span>
      </CardTitle>
    </CardHeader>
    <CardContent>
      <ul class="divide-y">
        <li v-for="(item, i) in items" :key="`${item.kind}-${i}`" data-testid="attention-item">
          <NuxtLink
            :to="item.link"
            class="flex items-start gap-3 py-2 hover:bg-muted/50 -mx-2 px-2 rounded"
          >
            <Icon :name="LOOK[item.severity].icon" class="mt-0.5 h-4 w-4 shrink-0" :class="LOOK[item.severity].mark" />
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-medium">{{ fromServer(item.title) }}</span>
              <span class="block text-xs text-muted-foreground">{{ fromServer(item.detail) }}</span>
            </span>
            <span class="shrink-0 text-xs font-medium" :class="LOOK[item.severity].mark">
              {{ LOOK[item.severity].word }}
            </span>
          </NuxtLink>
        </li>
      </ul>
    </CardContent>
  </Card>
</template>
