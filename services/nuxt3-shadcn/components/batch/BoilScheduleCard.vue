<script setup lang="ts">
/**
 * Boil schedule timeline for the batch planning phase.
 *
 * Presentational: renders boil additions (hops/misc) along a 0..boilTime
 * timeline. Extracted from the oversized BatchPlanningPhase.vue (#66); takes its
 * data via props and has no internal state.
 */
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'

interface BoilScheduleItem {
  kind: 'hop' | 'misc'
  time: number
  tooltip: string
}

interface BoilScheduleGroup {
  time: number
  items: BoilScheduleItem[]
}

defineProps<{
  boilTime: number
  groups: BoilScheduleGroup[]
}>()
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:pot-steam" class="h-5 w-5 text-stage-brewing" />
          Boil Schedule
        </CardTitle>
        <span class="text-xs text-muted-foreground">{{ boilTime }} min</span>
      </div>
    </CardHeader>
    <CardContent>
      <div class="p-3 bg-muted/50 rounded-lg">
        <div class="relative h-12">
          <!-- Timeline axis labels -->
          <div class="absolute left-0 bottom-0 text-[10px] text-muted-foreground">{{ boilTime }}m</div>
          <div class="absolute right-0 bottom-0 text-[10px] text-muted-foreground">0m</div>
          <!-- Main timeline line -->
          <div class="absolute top-4 left-0 right-0 h-0.5 bg-border"></div>
          <!-- Addition markers (grouped to avoid overlap) -->
          <TooltipProvider :delay-duration="100">
            <div
              v-for="(group, gidx) in groups"
              :key="`${group.time}-${gidx}`"
              class="absolute top-0 flex flex-col items-center -translate-x-1/2"
              :style="{ left: `${Math.max(0, Math.min(100, (1 - group.time / boilTime) * 100))}%` }"
            >
              <div class="flex items-center justify-center gap-1">
                <Tooltip v-for="(item, idx) in group.items" :key="`${item.kind}-${idx}`">
                  <TooltipTrigger as-child>
                    <div class="p-0.5 rounded bg-background/80 shadow-sm">
                      <Icon
                        :name="item.kind === 'hop' ? 'lucide:hop' : 'mdi:flask'"
                        class="h-4 w-4"
                        :class="item.kind === 'hop' ? 'text-hop' : 'text-extra'"
                      />
                    </div>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p class="text-xs">{{ item.tooltip }}</p>
                  </TooltipContent>
                </Tooltip>
              </div>
              <div class="w-0.5 h-2 bg-border"></div>
              <!-- The axis already says the time at both ends. -->
              <span
                v-if="group.time > 0 && group.time < boilTime"
                class="text-[10px] whitespace-nowrap mt-0.5 text-muted-foreground"
              >
                {{ group.time }}m
              </span>
            </div>
          </TooltipProvider>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
