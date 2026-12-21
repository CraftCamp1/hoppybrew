<template>
  <Card data-testid="carbonation-guide">
    <CardHeader>
      <CardTitle>Carbonating in the keg</CardTitle>
      <CardDescription>
        The pressure to set on the regulator and the temperature to keep the
        kegs at.
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid gap-4 sm:grid-cols-2">
        <div class="space-y-1">
          <Label for="guide-volumes">Target carbonation (volumes of CO2)</Label>
          <Input
            id="guide-volumes"
            v-model="volumesText"
            type="number"
            inputmode="decimal"
            step="0.1"
            min="1"
            max="6"
            class="h-11"
            :disabled="!canWrite"
            data-testid="guide-volumes"
          />
          <p class="text-xs text-muted-foreground" data-testid="guide-volumes-hint">
            {{ volumesHint }}
          </p>
        </div>
        <div class="space-y-1">
          <Label for="guide-temp">Keg temperature (°C)</Label>
          <Input
            id="guide-temp"
            v-model="tempText"
            type="number"
            inputmode="decimal"
            step="0.5"
            class="h-11"
            :disabled="!canWrite"
            data-testid="guide-temp"
          />
          <p class="text-xs text-muted-foreground" data-testid="guide-temp-hint">
            {{ tempHint }}
          </p>
        </div>
      </div>

      <!-- The answer, in one sentence. Dimmed while a new one is on its way. -->
      <div
        class="rounded-lg border border-border bg-muted/30 p-4 text-sm transition-opacity"
        :class="loading ? 'opacity-60' : ''"
        data-testid="guide-answer"
      >
        <p v-if="sentence" class="font-medium">{{ sentence }}</p>
        <p v-else-if="error" class="text-destructive">{{ error }}</p>
        <p v-else class="italic text-muted-foreground">
          Fill in a target and a temperature to see the pressure.
        </p>
      </div>

      <div v-if="canWrite" class="flex flex-wrap items-center gap-3">
        <Button
          variant="outline"
          class="h-11 w-full sm:w-auto"
          :disabled="!canSave"
          data-testid="guide-save"
          @click="save"
        >
          <Icon name="mdi:content-save" class="mr-2 h-4 w-4" />
          {{ saving ? 'Saving...' : 'Save to batch' }}
        </Button>
        <span v-if="saveError" class="text-sm text-destructive" data-testid="guide-save-error">
          {{ saveError }}
        </span>
        <span
          v-else-if="savedNote"
          class="text-sm text-muted-foreground"
          data-testid="guide-saved"
        >
          Saved. Package Beer starts from these.
        </span>
      </div>

      <ul class="list-disc space-y-1 pl-5 text-xs text-muted-foreground" data-testid="guide-notes">
        <li>
          The regulator's gauge shows pressure above the air around it (gauge
          pressure). The figures here are gauge pressure too.
        </li>
        <li>
          A CO2 cylinder in the cold freezer shows a lower reading on its
          contents gauge: roughly 35–40 bar near 3 °C, against about 57 bar at
          20 °C. That is the cold, not an empty cylinder.
        </li>
        <li>
          Regulators can drift as they cool. Once everything is cold, check the
          output pressure again and reset it if it has moved.
        </li>
      </ul>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * The carbonation guide: for beer carbonating in kegs, the pressure to set
 * on the regulator and the temperature to hold.
 *
 * Shown on the conditioning page, and on the packaged page while the batch
 * is carbonating. The target and the temperature start from the batch (its
 * `target_co2_volumes`, its `carb_temp_c` or `conditioning_temp_c`) and fall
 * back to the recipe style's usual level and 3 °C (`lib/carbonationGuide.ts`
 * has the table and the reasons). The pressure is asked of the backend's
 * carbonation calculator (`useCarbonationPressure`), so it is the same formula
 * the packaging sheet uses.
 *
 * "Save to batch" writes the two inputs to `target_co2_volumes` and
 * `carb_temp_c` -- the columns the packaging record writes too, so Package
 * Beer pre-fills from them. A viewer sees the guide but cannot change or save
 * it: the API refuses a viewer's write, so the boxes are not offered.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Icon } from '#components'
import { useBatches, type Batch } from '@/composables/useBatches'
import { useCarbonationPressure } from '@/composables/useCarbonationPressure'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { formatPressure } from '@/lib/pressure'
import {
  formatKegTemp,
  formatVolumes,
  guideSentence,
  suggestedKegTemp,
  suggestedTarget,
} from '@/lib/carbonationGuide'

const props = defineProps<{ batch: Batch }>()

const { canWrite, load: loadCurrentUser } = useCurrentUser()
const { updateCarbonationPlan } = useBatches()
const { preferences } = useUserPreferences()
const pressureFirst = usePressureUnit()

const target = computed(() => suggestedTarget(props.batch))
const kegTemp = computed(() => suggestedKegTemp(props.batch))

// The boxes hold text, as typed. They start from the batch and follow it when
// it changes (a save, the conditioning sheet, another tab's refresh) -- unless
// the brewer is part way through changing them here.
const volumesText = ref(formatVolumes(target.value.volumes))
const tempText = ref(String(kegTemp.value.tempC))
const edited = ref(false)
// Set while the boxes are filled in from the batch, so that is not taken for
// typing. Cleared after the watchers below have run (they flush first).
let filling = false
watch([volumesText, tempText], () => {
  if (filling) return
  edited.value = true
  savedNote.value = false
})
watch(
  () => [target.value.volumes, kegTemp.value.tempC] as const,
  ([volumes, temp]) => {
    if (edited.value) return
    filling = true
    volumesText.value = formatVolumes(volumes)
    tempText.value = String(temp)
    nextTick(() => (filling = false))
  }
)
// Another batch in the same (kept-alive) page: start again from its record.
watch(
  () => props.batch?.id,
  () => {
    filling = true
    edited.value = false
    savedNote.value = false
    saveError.value = null
    volumesText.value = formatVolumes(target.value.volumes)
    tempText.value = String(kegTemp.value.tempC)
    nextTick(() => (filling = false))
  }
)

const asNumber = (text: unknown): number | null => {
  const trimmed = String(text ?? '').trim().replace(',', '.')
  if (trimmed === '') return null
  const n = Number(trimmed)
  return Number.isFinite(n) ? n : null
}
const volumes = computed(() => asNumber(volumesText.value))
const tempC = computed(() => asNumber(tempText.value))

const { psi, loading, error } = useCarbonationPressure(volumes, tempC)

const tempUnit = computed(() =>
  preferences.value?.temperatureUnit === 'fahrenheit' ? 'fahrenheit' : 'celsius'
)

const sentence = computed(() => {
  if (tempC.value === null || psi.value === null) return null
  return guideSentence(
    formatPressure(psi.value, pressureFirst.value),
    psi.value,
    formatKegTemp(tempC.value, tempUnit.value)
  )
})

const volumesHint = computed(() => {
  const { source, range, family } = target.value
  const span = `${formatVolumes(range.min)}–${formatVolumes(range.max)}`
  if (source === 'batch') {
    return family
      ? `Saved on this batch. Usual for ${family.label}: ${span}.`
      : `Saved on this batch. Most beers sit at ${span}.`
  }
  if (source === 'style') return `Usual for ${family!.label}: ${span}.`
  return `No style family to go by; most beers sit at ${span}.`
})

const tempHint = computed(() => {
  const shown = formatKegTemp(kegTemp.value.tempC, tempUnit.value)
  switch (kegTemp.value.source) {
    case 'carb':
      return `Saved on this batch: ${shown}.`
    case 'conditioning':
      return `The conditioning temperature on this batch: ${shown}.`
    default:
      return 'A typical keg fridge or freezer setting. Use what your controller holds.'
  }
})

// --- saving --------------------------------------------------------------

const saving = ref(false)
const saveError = ref<string | null>(null)
const savedNote = ref(false)

/** Something to save: both boxes valid, and not what the batch already has. */
const canSave = computed(() => {
  if (saving.value || volumes.value === null || tempC.value === null) return false
  return (
    volumes.value !== Number(props.batch?.target_co2_volumes ?? NaN) ||
    tempC.value !== Number(props.batch?.carb_temp_c ?? NaN)
  )
})

async function save() {
  if (!canSave.value) return
  saving.value = true
  saveError.value = null
  const { error: refused } = await updateCarbonationPlan(String(props.batch.id), {
    target_co2_volumes: volumes.value,
    carb_temp_c: tempC.value,
  })
  saving.value = false
  if (refused.value) {
    saveError.value = refused.value
    return
  }
  edited.value = false
  savedNote.value = true
}

onMounted(() => {
  loadCurrentUser()
})
</script>
