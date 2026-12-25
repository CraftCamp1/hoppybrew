<script setup lang="ts">
/**
 * The trend chart's toolbar: the time window, "Show whole plan" on a phone,
 * Reset zoom, the metric switches and, with more than one fermenter, the
 * fermenter switches.
 *
 * Extracted from FermentationTracker.vue (#66). The state belongs to
 * `useFermentationChart` in the tracker; every button is an event.
 */
import { useColorMode } from '@vueuse/core'
import { Button } from '@/components/ui/button'
import {
  RANGE_PRESETS,
  type ChartFilters,
  type ChartToggleKey,
  type RangePreset,
  type ReadingSource,
} from '@/composables/useFermentationSeries'
import { swatchColor, swatchDash } from '@/composables/fermentationTracker'

const colorMode = useColorMode()

withDefaults(
  defineProps<{
    filters: ChartFilters
    zoomed: boolean
    pitchedAt: string | null
    showWholePlanToggle: boolean
    wholePlanOn: boolean
    metricToggles: { key: ChartToggleKey; label: string }[]
    /** Laid out for a phone. */
    compact: boolean
    multiSource: boolean
    sources: ReadingSource[]
    colors: Record<string, string>
    /**
     * The time windows offered; the fermentation page's by default. The
     * conditioning page leaves out "Since pitch".
     */
    presets?: { key: RangePreset; label: string }[]
    /**
     * Metrics drawn as markers without a line, so their swatch is the marker.
     * None on the fermentation page (pH and pressure are markers there
     * already); the conditioning page's temperature, which is read by hand.
     */
    spotChecks?: ChartToggleKey[]
  }>(),
  { presets: () => RANGE_PRESETS, spotChecks: () => [] }
)

const emit = defineEmits<{
  'set-preset': [preset: RangePreset]
  'toggle-whole-plan': []
  'reset-zoom': []
  'toggle-metric': [key: ChartToggleKey]
  'toggle-source': [key: string]
}>()
</script>

<template>
  <div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm" data-testid="chart-toolbar">
    <!-- Time window -->
    <div class="flex flex-wrap items-center gap-1" role="group" aria-label="Time window">
      <Button
        v-for="preset in presets"
        :key="preset.key"
        size="sm"
        :variant="!zoomed && filters.preset === preset.key ? 'default' : 'outline'"
        :data-testid="`range-${preset.key}`"
        :disabled="preset.key === 'pitch' && !pitchedAt"
        :title="preset.key === 'pitch' && !pitchedAt ? 'Set the pitch time on the plan first' : undefined"
        @click="emit('set-preset', preset.key)"
      >
        {{ preset.label }}
      </Button>
      <!-- On a phone the window ends a little after now (compactRange);
           the rest of the plan is one tap away. -->
      <Button
        v-if="showWholePlanToggle"
        size="sm"
        :variant="wholePlanOn ? 'default' : 'outline'"
        class="min-h-11"
        data-testid="whole-plan"
        :aria-pressed="wholePlanOn"
        @click="emit('toggle-whole-plan')"
      >
        <Icon name="mdi:arrow-expand-horizontal" class="mr-1 h-4 w-4" />
        {{ wholePlanOn ? 'Back to now' : 'Show whole plan' }}
      </Button>
      <!-- Always laid out, hidden until there is a zoom or pan to undo:
           appearing must not re-wrap the toolbar and move the chart. -->
      <Button
        size="sm"
        variant="secondary"
        data-testid="reset-zoom"
        :class="zoomed ? '' : 'invisible'"
        :aria-hidden="zoomed ? undefined : 'true'"
        :tabindex="zoomed ? undefined : -1"
        :disabled="!zoomed"
        @click="emit('reset-zoom')"
      >
        <Icon name="mdi:close" class="mr-1 h-4 w-4" />
        Reset zoom
      </Button>
    </div>
    <!-- Metrics -->
    <div class="flex flex-wrap items-center gap-1" role="group" aria-label="Metrics">
      <Button
        v-for="toggle in metricToggles"
        :key="toggle.key"
        size="sm"
        :variant="filters.hiddenMetrics.includes(toggle.key) ? 'outline' : 'secondary'"
        :aria-pressed="!filters.hiddenMetrics.includes(toggle.key)"
        :data-testid="`toggle-${toggle.key}`"
        :class="filters.hiddenMetrics.includes(toggle.key) ? 'opacity-60 line-through' : ''"
        @click="emit('toggle-metric', toggle.key)"
      >
        <!-- On a phone there is no chart legend: these buttons are the
             key, so each shows how its line is drawn. -->
        <svg
          v-if="compact"
          class="mr-1.5 h-3 w-5 shrink-0"
          viewBox="0 0 20 12"
          aria-hidden="true"
          :data-testid="`swatch-${toggle.key}`"
        >
          <line
            v-if="
              !spotChecks.includes(toggle.key) &&
              (toggle.key === 'gravity' || toggle.key === 'temperature' || toggle.key === 'target' || toggle.key === 'carbonation')
            "
            x1="1"
            y1="6"
            x2="19"
            y2="6"
            :stroke="swatchColor(toggle.key, multiSource, colorMode === 'dark')"
            :stroke-width="toggle.key === 'gravity' || toggle.key === 'carbonation' ? 2.5 : 2"
            :stroke-dasharray="swatchDash(toggle.key)"
          />
          <rect
            v-else-if="toggle.key === 'ph'"
            x="6"
            y="2"
            width="8"
            height="8"
            :fill="swatchColor(toggle.key, multiSource, colorMode === 'dark')"
          />
          <path
            v-else-if="toggle.key === 'pressure'"
            d="M10 1 L15 6 L10 11 L5 6 Z"
            :fill="swatchColor(toggle.key, multiSource, colorMode === 'dark')"
          />
          <path v-else d="M10 2 L15 10 L5 10 Z" :fill="swatchColor(toggle.key, multiSource, colorMode === 'dark')" />
        </svg>
        {{ toggle.label }}
      </Button>
    </div>
    <!-- Fermenters (only when there is more than one to tell apart) -->
    <div
      v-if="multiSource"
      class="flex flex-wrap items-center gap-1"
      role="group"
      aria-label="Fermenters"
    >
      <Button
        v-for="source in sources"
        :key="source.key"
        size="sm"
        :variant="filters.hiddenSources.includes(source.key) ? 'outline' : 'secondary'"
        :aria-pressed="!filters.hiddenSources.includes(source.key)"
        :data-testid="`source-${source.key}`"
        :class="filters.hiddenSources.includes(source.key) ? 'opacity-60 line-through' : ''"
        @click="emit('toggle-source', source.key)"
      >
        <span
          class="mr-1.5 inline-block h-2.5 w-2.5 rounded-full"
          :style="{ backgroundColor: colors[source.key] }"
          aria-hidden="true"
        ></span>
        {{ source.name }}
      </Button>
    </div>
  </div>
</template>
