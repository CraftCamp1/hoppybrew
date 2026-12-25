<script setup lang="ts">
/**
 * The tracker's Add/Edit Reading dialog.
 *
 * Extracted from FermentationTracker.vue (#66). The open state and the form
 * belong to `useFermentationReadingForm` in the tracker and come in as
 * `v-model:open` and `v-model:form`; the boxes edit the form in place, as
 * before. Save and Delete are events.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import PressureInput from '@/components/PressureInput.vue'
import { Textarea } from '@/components/ui/textarea'
import type { EditableReading, ReadingForm } from '@/composables/fermentationTracker'
import type { FermentationReading } from '@/composables/useFermentationReadings'
import type { Device } from '@/composables/useDevices'

const props = withDefaults(
  defineProps<{
    /** The reading being edited, or null for a new one. */
    editingReading: (EditableReading & Pick<FermentationReading, 'raw'>) | null
    /** A new reading has to name its fermenter. */
    fermenterRequired: boolean
    feedingDevices: Device[]
    /**
     * Which page asks. On the conditioning and packaged pages the beer is in
     * kegs: the reading is a temperature off the controller and a pressure
     * off the regulator, so those two come first. Gravity and pH are tucked
     * away behind "Gravity or pH" until asked for (or until the reading
     * being edited has one).
     */
    phase?: 'fermentation' | 'conditioning'
    /**
     * The beer is in bottles: there is no regulator to read, so the reading
     * is the temperature the bottles are kept at.
     */
    bottles?: boolean
  }>(),
  { phase: 'fermentation', bottles: false }
)

const keg = computed(() => props.phase === 'conditioning')

const open = defineModel<boolean>('open', { required: true })
const formData = defineModel<ReadingForm>('form', { required: true })

const emit = defineEmits<{
  save: []
  delete: [readingId: number]
}>()

// The conditioning page: gravity and pH stay folded away unless there is
// one to show. Decided each time the dialog opens.
const showMore = ref(false)
watch(open, (isOpen) => {
  if (isOpen) showMore.value = formData.value.gravity !== '' || formData.value.ph !== ''
})
const tucked = computed(() => keg.value && !showMore.value)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle
          >{{ editingReading ? 'Edit' : 'Add' }} Reading</DialogTitle
        >
        <DialogDescription data-testid="reading-dialog-description">{{
          bottles
            ? 'The temperature where the bottles are kept.'
            : keg
              ? 'Temperature from your controller, pressure from the regulator; gravity is optional.'
              : 'Record fermentation measurements'
        }}</DialogDescription>
      </DialogHeader>

      <!-- A column, so the keg page can put temperature and pressure first
           (`order-*`) without a second copy of every box. -->
      <div class="flex flex-col gap-4">
        <!-- With a device in each fermenter, a hand reading (pH, a hydrometer
             check) has to say which vessel it came from, or it lands on a
             "Manual" line belonging to neither. The device stands in for the
             vessel until there is a proper fermenter model. -->
        <div v-if="fermenterRequired">
          <label for="reading-fermenter" class="text-sm font-medium">Fermenter</label>
          <select
            id="reading-fermenter"
            v-model="formData.device_id"
            required
            class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            <option value="" disabled>Choose the fermenter</option>
            <option
              v-for="device in feedingDevices"
              :key="device.id"
              :value="String(device.id)"
            >
              {{ device.name }}
            </option>
          </select>
        </div>
        <div>
          <label class="text-sm font-medium">Reading Date & Time</label>
          <Input v-model="formData.timestamp" type="datetime-local" />
        </div>
        <button
          v-if="tucked"
          type="button"
          class="order-3 self-start text-sm text-muted-foreground underline pointer-coarse:min-h-10"
          data-testid="reading-more"
          @click="showMore = true"
        >
          Add a gravity or pH
        </button>
        <div v-show="!tucked" :class="keg ? 'order-3' : ''" data-testid="reading-gravity-box">
          <label class="text-sm font-medium">{{ keg ? 'Gravity (SG, optional)' : 'Gravity (SG)' }}</label>
          <Input
            v-model="formData.gravity"
            type="number"
            step="0.001"
            placeholder="1.020"
          />
        </div>
        <div :class="keg ? 'order-1' : ''">
          <label class="text-sm font-medium">Temperature (°C)</label>
          <Input
            v-model="formData.temperature"
            type="number"
            step="0.1"
            placeholder="20.5"
          />
        </div>
        <div v-show="!tucked" :class="keg ? 'order-3' : ''">
          <label class="text-sm font-medium">pH (optional)</label>
          <Input
            v-model="formData.ph"
            type="number"
            step="0.1"
            placeholder="5.4"
          />
        </div>
        <!-- The spunding valve's gauge, read by hand (0074). Stored in bar,
             like the FermZilla gauge; typed in psi or bar, whichever the
             gauge in hand reads, with the other unit shown under the box. -->
        <div v-if="!bottles" :class="keg ? 'order-2' : ''">
          <label for="reading-pressure" class="text-sm font-medium">{{
            keg ? 'Pressure on the regulator (optional)' : 'Pressure (optional)'
          }}</label>
          <PressureInput
            id="reading-pressure"
            :model-value="formData.pressure_bar"
            stored-unit="bar"
            data-testid="reading-pressure"
            :placeholder="0.7"
            @update:model-value="(v) => (formData.pressure_bar = v == null ? '' : String(v))"
          />
        </div>
        <div :class="keg ? 'order-3' : ''">
          <label class="text-sm font-medium">Notes (optional)</label>
          <Textarea
            v-model="formData.notes"
            placeholder="Additional notes about this reading..."
          />
        </div>
        <!-- The reversible fix for a reading taken while the iSpindel was
             being handled (0075): it stays here and in All readings. -->
        <label
          v-if="editingReading"
          class="flex items-center gap-2 text-sm"
          :class="keg ? 'order-3' : ''"
        >
          <input
            v-model="formData.excluded"
            type="checkbox"
            data-testid="reading-excluded"
          />
          Hide from the chart (kept, can be shown again)
        </label>
        <p
          v-if="editingReading?.raw?.angle != null"
          class="text-xs text-muted-foreground"
          :class="keg ? 'order-3' : ''"
        >
          Sent by the device: tilt {{ Number(editingReading.raw.angle).toFixed(1) }}°<span
            v-if="editingReading.raw.gravity_received != null"
          >, gravity {{ editingReading.raw.gravity_received }}
            {{ editingReading.raw.gravity_unit || '' }}</span
          >.
        </p>
      </div>

      <DialogFooter class="gap-2 sm:justify-between">
        <Button
          v-if="editingReading"
          variant="destructive"
          data-testid="reading-delete"
          @click="emit('delete', editingReading.id)"
        >
          <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
          Delete
        </Button>
        <div class="flex gap-2">
          <Button variant="outline" @click="open = false"
            >Cancel</Button
          >
          <Button data-testid="reading-save" @click="emit('save')">{{
            editingReading ? 'Update' : 'Save'
          }}</Button>
        </div>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
