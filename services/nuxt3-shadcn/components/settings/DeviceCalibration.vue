<template>
  <div class="mt-3 rounded-md border p-3 text-sm space-y-3" data-testid="device-calibration">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <span class="font-medium">Calibration</span>
      <span class="text-xs text-muted-foreground" data-testid="calibration-summary">
        {{ summary }}
      </span>
    </div>

    <p v-if="loading" class="text-xs text-muted-foreground">Loading…</p>
    <template v-else-if="state">
      <p class="text-xs text-muted-foreground">
        Device polynomial ({{ state.device_polynomial_unit === 'plato' ? 'Plato' : 'SG' }}):
        <span class="font-mono">{{ state.device_polynomial }}</span>
      </p>

      <div v-if="state.fit" class="space-y-2">
        <p class="font-mono text-xs break-all" data-testid="calibration-formula">
          {{ state.fit.formula }}
        </p>
        <table class="w-full text-xs">
          <thead class="text-muted-foreground">
            <tr>
              <th class="text-left font-normal">Tilt</th>
              <th class="text-left font-normal">Known</th>
              <th class="text-left font-normal">Fit gives</th>
              <th class="text-left font-normal">Off by</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(point, index) in state.fit.points"
              :key="index"
              data-testid="calibration-point"
            >
              <td>{{ point.angle.toFixed(2) }}°</td>
              <td>{{ point.gravity_sg.toFixed(3) }}</td>
              <td>{{ point.predicted_sg != null ? point.predicted_sg.toFixed(3) : '–' }}</td>
              <td>{{ residualLabel(point.residual_sg) }}</td>
              <td class="text-right">
                <button
                  type="button"
                  class="text-destructive hover:underline disabled:opacity-50"
                  :disabled="busy"
                  :aria-label="`Remove the point at ${point.angle.toFixed(2)} degrees`"
                  @click="removePoint(index)"
                >
                  Remove
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- One known gravity is all a brewer usually has: the hydrometer
           reading of the wort the sensor is floating in. Leave the tilt empty
           to use the device's newest reading. -->
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <div class="space-y-1">
          <Label :for="`cal-sg-${deviceId}`" class="text-xs">Known gravity (SG)</Label>
          <Input
            :id="`cal-sg-${deviceId}`"
            v-model="newGravity"
            inputmode="decimal"
            placeholder="1.060"
            class="h-9"
            data-testid="calibration-gravity"
          />
        </div>
        <div class="space-y-1">
          <Label :for="`cal-tilt-${deviceId}`" class="text-xs">Tilt (°)</Label>
          <Input
            :id="`cal-tilt-${deviceId}`"
            v-model="newTilt"
            inputmode="decimal"
            placeholder="latest reading"
            class="h-9"
            data-testid="calibration-tilt"
          />
        </div>
        <Button
          size="sm"
          class="col-span-2 sm:col-span-1 h-9"
          :disabled="busy || !newGravity.trim()"
          data-testid="calibration-add"
          @click="addPoint"
        >
          Add point
        </Button>
      </div>

      <!-- Shown without a fit too: after "Remove calibration" this is how the
           stored readings go back to what the device sent. -->
      <div class="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          :disabled="busy"
          data-testid="calibration-apply"
          @click="applyToReadings"
        >
          {{ applyLabel }}
        </Button>
        <Button
          v-if="state.fit"
          size="sm"
          variant="ghost"
          :disabled="busy"
          data-testid="calibration-clear"
          @click="clearFit"
        >
          Remove calibration
        </Button>
      </div>
    </template>

    <p v-if="message" class="text-xs text-good" data-testid="calibration-message">{{ message }}</p>
    <p v-if="error" class="text-xs text-destructive" data-testid="calibration-error">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
/**
 * HoppyBrew's own calibration of one iSpindel, from tilt.
 *
 * Batch 34 (7 Dec 2026): both iSpindels floated in 1.060 wort and read 1.078
 * and 1.080 on the firmware's default polynomial. Recalibrating on the device
 * would have meant opening the fermenters, so HoppyBrew fits the tilt it
 * already stores instead. One point shifts the device's own polynomial; two
 * draw a line; three or more fit a curve (backend:
 * `modules/ispindel_calibration.py`).
 *
 * Saving a point changes only new readings. "Recalculate" rewrites the stored
 * ones from their tilt; removing the calibration and recalculating puts them
 * back to what the device sent.
 */
import { computed, onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { onRefused, refusalText } from '@/composables/useApi'
import { useDevices } from '@/composables/useDevices'
import type { CalibrationState } from '@/composables/useDevices'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

const props = defineProps<{
  deviceId: number
  /** The batch the device reports into; "Recalculate" is limited to it. */
  batchId?: number | null
}>()

const { getCalibration, saveCalibration, clearCalibration, applyCalibration } =
  useDevices()

const loading = ref(true)
const busy = ref(false)
const state = ref<CalibrationState | null>(null)
const newGravity = ref('')
const newTilt = ref('')
const message = ref('')
const error = ref('')

const METHOD_LABELS: Record<string, string> = {
  offset: tx('device polynomial, shifted through 1 point'),
  linear: tx('straight line through 2 points'),
}

const summary = computed(() => {
  const fit = state.value?.fit
  if (!fit) return tx('Off: gravity is stored as the device sends it')
  const count = fit.points.length
  const how =
    fit.method === 'quadratic'
      ? tx('curve fitted to {0} points', [count])
      : METHOD_LABELS[fit.method] || fit.method
  return tx('On: {0}', [how])
})

const applyLabel = computed(() => {
  if (state.value?.fit) return props.batchId != null ? tx("Recalculate this batch's readings") : tx('Recalculate stored readings')
  return props.batchId != null ? tx("Restore this batch's readings as sent") : tx('Restore stored readings as sent')
})

/** "+0.0004" style, in SG points; blank when there is nothing to show. */
function residualLabel(value?: number | null) {
  if (value == null) return '–'
  const rounded = Math.abs(value) < 0.00005 ? 0 : value
  return `${rounded >= 0 ? '+' : ''}${rounded.toFixed(4)}`
}

/** A refused request: show the server's reason, carry on with `null`. */
const showRefusal = onRefused((refused): null => {
  error.value = refusalText(refused)
  return null
})

async function load() {
  loading.value = true
  try {
    const loaded = await getCalibration(props.deviceId).catch(showRefusal)
    if (loaded) state.value = loaded
  } catch {
    error.value = tx('Could not load the calibration.')
  } finally {
    loading.value = false
  }
}

/** The saved points as the PUT takes them back. */
const savedPoints = () =>
  (state.value?.fit?.points || []).map((p) => ({
    angle: p.angle,
    gravity_sg: p.gravity_sg,
    note: p.note ?? null,
    taken_at: p.taken_at ?? null,
    source: p.source === 'latest_reading' ? 'latest_reading' : 'manual',
    reading_id: p.reading_id ?? null,
  }))

async function save(points: unknown[], done: string) {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const saved = await saveCalibration(props.deviceId, points).catch(showRefusal)
    if (!saved) return false
    state.value = saved
    message.value = done
    return true
  } catch {
    error.value = tx('Could not save the calibration.')
    return false
  } finally {
    busy.value = false
  }
}

async function addPoint() {
  const gravity = Number(newGravity.value.replace(',', '.'))
  if (!Number.isFinite(gravity)) {
    error.value = tx('Enter the known gravity as a number, e.g. 1.060.')
    return
  }
  const tiltText = newTilt.value.trim().replace(',', '.')
  const point: Record<string, unknown> = { gravity_sg: gravity }
  if (tiltText) {
    const tilt = Number(tiltText)
    if (!Number.isFinite(tilt)) {
      error.value = tx('Enter the tilt in degrees, or leave it empty to use the latest reading.')
      return
    }
    point.angle = tilt
  } else {
    point.from_latest_reading = true
  }
  const saved = await save(
    [...savedPoints(), point],
    tx('Saved. New readings use it; recalculate to update the stored ones.')
  )
  if (saved) {
    newGravity.value = ''
    newTilt.value = ''
  }
}

async function removePoint(index: number) {
  const points = savedPoints().filter((_, i) => i !== index)
  if (points.length === 0) {
    await clearFit()
    return
  }
  await save(points, tx('Point removed.'))
}

async function clearFit() {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const cleared = await clearCalibration(props.deviceId).catch(showRefusal)
    if (!cleared) return
    state.value = cleared
    message.value =
      tx('Calibration removed. New readings are stored as sent; recalculate to restore the stored ones.')
  } catch {
    error.value = tx('Could not remove the calibration.')
  } finally {
    busy.value = false
  }
}

async function applyToReadings() {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const body = props.batchId != null ? { batch_id: props.batchId } : {}
    const result = await applyCalibration(props.deviceId, body).catch(showRefusal)
    if (!result) return
    message.value = tx('Recalculated {0}.', [plural(result.updated, 'reading')])
  } catch {
    error.value = tx('Could not recalculate the readings.')
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>
