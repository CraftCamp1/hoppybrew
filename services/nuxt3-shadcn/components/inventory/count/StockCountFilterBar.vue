<script setup lang="ts">
/**
 * The stock count's sticky bar: progress, "Only uncounted", search and
 * category. The filters are the page's (v-model). Extracted from
 * pages/inventory/count.vue (#66).
 */
import type { StockCountProgress } from '@/composables/stockCount'
import { STOCK_COUNT_CONTROL as control } from '@/composables/stockCountView'

defineProps<{
  progress: StockCountProgress
  progressLabel: string
  progressPercent: number
  categoryOptions: { value: string; label: string; total: number }[]
}>()

const search = defineModel<string>('search', { required: true })
const category = defineModel<string>('category', { required: true })
const onlyUncounted = defineModel<boolean>('onlyUncounted', { required: true })
</script>

<template>
  <div class="sticky top-12 lg:top-0 [@media(max-height:500px)]:static z-20 -mx-4 space-y-2 border-b border-border bg-background px-4 py-2">
    <div class="flex items-center justify-between gap-2">
      <div class="min-w-0 flex-1">
        <p class="text-sm font-semibold tabular-nums" data-testid="count-progress">{{ progressLabel }}</p>
        <div class="mt-1 h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" :aria-valuenow="progress.counted" aria-valuemin="0" :aria-valuemax="progress.total" :aria-label="progressLabel">
          <div class="h-full rounded-full bg-primary transition-all" :style="{ width: `${progressPercent}%` }" />
        </div>
      </div>
      <button
        type="button"
        role="switch"
        :aria-checked="onlyUncounted"
        class="inline-flex h-11 shrink-0 items-center gap-2 rounded-md border px-3 text-sm font-medium transition-colors"
        :class="onlyUncounted ? 'border-primary bg-primary text-primary-foreground' : 'border-input bg-card dark:bg-secondary hover:bg-accent'"
        data-testid="count-only-uncounted"
        @click="onlyUncounted = !onlyUncounted">
        <Icon v-if="onlyUncounted" name="lucide:check" class="h-4 w-4" />
        Only uncounted
      </button>
    </div>
    <div class="flex gap-2">
      <div class="relative min-w-0 flex-1">
        <Icon name="lucide:search" class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <input v-model="search" type="search" enterkeyhint="search" autocomplete="off" placeholder="Search" aria-label="Search items" :class="[control, 'w-full pl-9 pr-3']" data-testid="count-search" />
      </div>
      <select v-model="category" aria-label="Category" :class="[control, 'w-[42%] max-w-[12rem] px-2']" data-testid="count-category">
        <option value="all">All ({{ progress.total }})</option>
        <option v-for="option in categoryOptions" :key="option.value" :value="option.value">{{ option.label }} ({{ option.total }})</option>
      </select>
    </div>
  </div>
</template>
