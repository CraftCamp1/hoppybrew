<script setup lang="ts">
/**
 * The fermentation tracker's compact header: the view switch, the actions, a
 * one-line status strip and the devices' last report.
 *
 * Extracted from FermentationTracker.vue (#66). Everything shown comes in as
 * props; the view switch and the buttons are events for the tracker.
 *
 * The conditioning page uses the same header with its own parts: its views
 * (`views`), a title before the switch (`#title`), its buttons (`#actions`)
 * and its own strip (`#strip`), which replaces the fermentation strip and
 * the devices' last report -- a keg has no hydrometer in it.
 */
import type { AsBrewed } from '@/composables/asBrewed'
import type { Device } from '@/composables/useDevices'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import FermentationStatusStrip from '@/components/batch/FermentationStatusStrip.vue'
import {
  FERMENTATION_VIEWS,
  type FermentationPlan,
  type FermentationView,
  type SourceLatest,
} from '@/composables/useFermentationSeries'
import type { ConditioningView } from '@/composables/fermentationSeries/preferences'
import { deviceIcon, deviceIsLate, deviceStatusLabel } from '@/composables/fermentationTracker'
import { tx } from '@/lib/translate'

withDefaults(
  defineProps<{
    view: FermentationView | ConditioningView
    /** The views offered; the fermentation page's by default. */
    views?: { key: FermentationView | ConditioningView; label: string; icon: string }[]
    /** What the view switch is called for a screen reader. */
    viewsLabel?: string
    readingCount: number
    plan: FermentationPlan | null
    latestSources: SourceLatest[]
    colors: Record<string, string>
    asBrewed: AsBrewed | null
    feedingDevices: Device[]
  }>(),
  { views: () => FERMENTATION_VIEWS, viewsLabel: tx('Fermentation views') }
)

const emit = defineEmits<{
  'set-view': [view: FermentationView | ConditioningView]
  'add-reading': []
  refresh: []
}>()
</script>

<template>
  <Card>
    <CardContent class="space-y-3 p-3 sm:p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <slot name="title" />
        <div
          role="tablist"
          :aria-label="viewsLabel"
          class="inline-flex flex-wrap rounded-lg border bg-muted/40 p-0.5"
          data-testid="view-switch"
        >
          <button
            v-for="v in views"
            :key="v.key"
            type="button"
            role="tab"
            :aria-selected="view === v.key"
            :data-testid="`view-${v.key}`"
            class="inline-flex items-center gap-1.5 rounded-md px-3 py-1 pointer-coarse:min-h-10 text-sm transition-colors"
            :class="
              view === v.key
                ? 'bg-background font-medium shadow-sm'
                : 'text-muted-foreground hover:text-foreground'
            "
            @click="emit('set-view', v.key)"
          >
            <Icon :name="v.icon" class="h-4 w-4" />
            {{ v.label }}
            <span v-if="v.key === 'readings'" class="text-xs text-muted-foreground"
              >({{ readingCount }})</span
            >
          </button>
        </div>
        <div class="ml-auto flex shrink-0 flex-wrap justify-end gap-2">
          <slot name="actions">
            <Button size="sm" variant="default" data-testid="add-reading" @click="emit('add-reading')">
              <Icon name="mdi:plus" class="mr-1 h-4 w-4" />
              Add reading
            </Button>
          </slot>
          <Button size="sm" variant="outline" aria-label="Refresh" title="Refresh" @click="emit('refresh')">
            <Icon name="mdi:refresh" class="h-4 w-4" />
          </Button>
        </div>
      </div>

      <slot name="strip">
        <FermentationStatusStrip
          :plan="plan"
          :sources="latestSources"
          :colors="colors"
          :as-brewed="asBrewed"
          @open-plan="emit('set-view', 'plan')"
        />

      <!-- Which device feeds this batch, and when it last reported. The
           stock iSpindel firmware is fire-and-forget: a reading that arrives
           while HoppyBrew is down is simply gone, so a gap in the curve has
           to be distinguishable from a quiet fermentation. -->
        <div
          v-if="feedingDevices.length"
          class="flex flex-wrap gap-x-4 gap-y-0.5 text-xs"
          data-testid="device-status"
        >
          <span
            v-for="device in feedingDevices"
            :key="device.id"
            :class="deviceIsLate(device) ? 'text-warn' : 'text-muted-foreground'"
          >
            <Icon :name="deviceIcon(device)" class="mr-1 inline h-3.5 w-3.5" />
            <span class="font-medium">{{ device.name }}</span>
            {{ deviceStatusLabel(device) }}
          </span>
        </div>
      </slot>
    </CardContent>
  </Card>
</template>
