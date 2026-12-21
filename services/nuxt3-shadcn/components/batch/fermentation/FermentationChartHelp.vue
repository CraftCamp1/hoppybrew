<script setup lang="ts">
/**
 * The lines under the trend chart: how to zoom, pan and click (worded for a
 * finger or a mouse), the link to all readings, and why some gravity is
 * missing or some readings are hidden.
 *
 * Extracted from FermentationTracker.vue (#66).
 *
 * The wording follows the pointer, not the chart's width (#695): a phone
 * held sideways has a desktop-width chart and was told "Shift+drag" and
 * "Click", and a narrow desktop window was told to pinch. A coarse primary
 * pointer (a finger) gets "pinch" and "tap"; a fine one (a mouse) "drag",
 * "Shift+drag" and "click". Where the browser cannot say, the chart's width
 * decides, as before.
 */
import { computed } from 'vue'
import { useMediaQuery, useSupported } from '@vueuse/core'

const props = defineProps<{
  compact: boolean
  readingCount: number
  flatReadingCount: number
  excludedReadingCount: number
  /** Look, not change: nothing is said about editing a reading or adding a note. */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'open-readings': []
}>()

const canAsk = useSupported(
  () => typeof window !== 'undefined' && typeof window.matchMedia === 'function'
)
const coarse = useMediaQuery('(pointer: coarse)')
const touch = computed(() => (canAsk.value ? coarse.value : props.compact))
</script>

<template>
  <p class="mt-1 text-xs text-muted-foreground" data-testid="chart-help">
    <template v-if="touch">
      Pinch the chart to zoom; drag the bar below it to move left and
      right.
      <template v-if="!readOnly">
        Tap a point to edit, hide or delete that reading; tap
        anywhere else to add a note there.
      </template>
    </template>
    <template v-else>
      Drag across the chart to zoom in (pinch on a phone);
      <kbd class="rounded border px-1 font-sans">Shift</kbd>+drag, or the
      bar below it, to move left and right.
      <template v-if="!readOnly">
        Click a
        point to edit, hide or delete that reading; click anywhere else to add
        a note there.
      </template>
    </template>
    <button
      v-if="readingCount"
      type="button"
      class="relative underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-3 pointer-coarse:after:inset-x-0"
      data-testid="open-all-readings"
      @click="emit('open-readings')"
    >
      All readings ({{ readingCount }})
    </button>
  </p>
  <!-- Say why gravity is missing rather than leave a gap (batch 34's
       first evening was all flat readings and the chart looked empty). -->
  <p
    v-if="flatReadingCount > 0"
    data-testid="flat-readings-note"
    class="mt-2 text-xs text-muted-foreground"
  >
    <Icon name="mdi:information" class="h-3 w-3 inline" />
    Gravity left out for {{ flatReadingCount }}
    {{ flatReadingCount === 1 ? 'reading' : 'readings' }}: the hydrometer
    was lying flat (tilt above 80°), not floating. Their temperatures are
    charted.
  </p>
  <p
    v-if="excludedReadingCount > 0"
    data-testid="excluded-readings-note"
    class="mt-1 text-xs text-muted-foreground"
  >
    <Icon name="mdi:eye-off" class="h-3 w-3 inline" />
    {{ excludedReadingCount }}
    {{ excludedReadingCount === 1 ? 'reading is' : 'readings are' }} hidden from
    the chart.
    <button type="button" class="underline" @click="emit('open-readings')">Manage</button>
  </p>
</template>
