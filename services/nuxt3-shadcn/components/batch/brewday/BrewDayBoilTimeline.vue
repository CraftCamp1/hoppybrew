<script setup lang="ts">
/**
 * The boil timeline: additions along 0..boilTime, clustered by time so
 * same-time items don't overlap, with a live "now" marker from the boil
 * timer. Extracted from BrewDayWorkflow.vue (#66).
 */
import { boilAdditionLeftPct, type BoilAddition } from '@/composables/brewDay'

const props = defineProps<{
  groups: { time: number; items: BoilAddition[] }[]
  boilTime: number
  progressPct: number | null
  done: Record<string, boolean>
}>()

const leftPct = (time: number) => Math.min(96, Math.max(4, boilAdditionLeftPct(time, props.boilTime)))
</script>

<template>
  <div class="mt-3 rounded-lg border bg-card px-4 pb-2 pt-5">
    <div class="relative h-14">
      <!-- baseline -->
      <div class="absolute inset-x-0 top-7 h-0.5 bg-border"></div>
      <!-- progress fill + now marker -->
      <template v-if="progressPct != null">
        <div class="absolute left-0 top-7 h-0.5 bg-orange-500" :style="{ width: progressPct + '%' }"></div>
        <div class="absolute top-2 h-7 w-0.5 -translate-x-1/2 bg-orange-500" :style="{ left: progressPct + '%' }">
          <span class="absolute -top-4 left-1/2 -translate-x-1/2 text-[9px] font-semibold text-orange-600">now</span>
        </div>
      </template>
      <!-- addition markers, clustered by time so same-time items don't overlap -->
      <div
        v-for="g in groups"
        :key="g.time"
        class="absolute top-1 flex -translate-x-1/2 flex-col items-center"
        :style="{ left: leftPct(g.time) + '%' }"
      >
        <div class="flex items-center gap-0.5">
          <Icon
            v-for="add in g.items"
            :key="add.key"
            :name="String(add.key).startsWith('hop') ? 'lucide:hop' : 'mdi:flask'"
            class="h-4 w-4"
            :class="done[add.key]
              ? 'text-muted-foreground/40'
              : (String(add.key).startsWith('hop') ? 'text-green-600' : 'text-orange-500')"
            :title="`${add.name} · ${add.amount} · @ ${add.time} min`"
          />
        </div>
        <div class="h-3 w-px bg-border"></div>
        <span class="whitespace-nowrap text-[9px] text-muted-foreground">{{ g.time }}m</span>
      </div>
    </div>
  </div>
</template>
