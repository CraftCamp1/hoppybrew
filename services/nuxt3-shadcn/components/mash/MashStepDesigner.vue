<script setup lang="ts">
import { plural } from '~/lib/plural'
import { ref, computed, nextTick } from 'vue'
import { Card, CardContent } from '~/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '~/components/ui/dialog'
import { Button } from '~/components/ui/button'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import { Badge } from '~/components/ui/badge'
import { Alert, AlertDescription } from '~/components/ui/alert'
import { useDialogFocusReturn } from '~/composables/useDialogFocusReturn'
import ConfirmDialog from '~/components/ConfirmDialog.vue'

// Props
const props = defineProps<{
  modelValue: MashStep[]
}>()

// Emits
const emit = defineEmits<{
  'update:modelValue': [value: MashStep[]]
}>()

// Types
interface MashStep {
  id?: number
  name: string
  type: string
  step_temp: number
  step_time: number
  ramp_time?: number
  description?: string
  infuse_amount?: number
  decoction_amt?: string
  water_grain_ratio?: string
}

// Local state
const steps = computed({
  get: () => props.modelValue || [],
  set: (value) => emit('update:modelValue', value),
})

const editingStep = ref<MashStep | null>(null)
const showStepDialog = ref(false)
// Why Save Step was refused, shown in the dialog (#685). They were a
// window.alert on top of it.
const stepErrors = ref<string[]>([])
// Several buttons open the editor; focus goes back to the one used (#644).
const { rememberOpener, returnFocus } = useDialogFocusReturn()
const root = ref<HTMLElement | null>(null)
// Asks before a step is deleted, in the app (#709); was the browser's confirm().
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
// The index of a step just added, until the editor has closed.
let addedStep: number | null = null

// Step types with descriptions
const stepTypes = [
  {
    value: 'Infusion',
    label: 'Infusion',
    description: 'Add hot water to raise temperature',
  },
  {
    value: 'Temperature',
    label: 'Temperature',
    description: 'Apply direct heat to raise temperature',
  },
  {
    value: 'Decoction',
    label: 'Decoction',
    description: 'Remove and boil portion of mash',
  },
]

// No number in the box: empty (or spaces), or not there at all.
const isBlank = (value: unknown) =>
  value === null ||
  value === undefined ||
  (typeof value === 'string' && value.trim() === '') ||
  (typeof value === 'number' && Number.isNaN(value))

// Validation
const validateStep = (step: MashStep) => {
  const errors: string[] = []

  if (!step.name || step.name.trim() === '') {
    errors.push('Step name is required')
  }

  if (!step.type) {
    errors.push('Step type is required')
  }

  // Both are marked required (*). An emptied box holds "" (what
  // `v-model.number` leaves), which is neither below 0 nor above the limit,
  // so it used to pass and the step was saved with no value (#676).
  if (isBlank(step.step_temp)) {
    errors.push('Temperature is required')
  } else if (step.step_temp < 0 || step.step_temp > 100) {
    errors.push('Temperature must be between 0°C and 100°C')
  }

  if (isBlank(step.step_time)) {
    errors.push('Duration is required')
  } else if (step.step_time < 0 || step.step_time > 300) {
    errors.push('Time must be between 0 and 300 minutes')
  }

  if (step.ramp_time && (step.ramp_time < 0 || step.ramp_time > 60)) {
    errors.push('Ramp time must be between 0 and 60 minutes')
  }

  return errors
}

// Calculate total mash time
const totalMashTime = computed(() => {
  return steps.value.reduce((total, step) => {
    return total + (step.step_time || 0) + (step.ramp_time || 0)
  }, 0)
})

// Add new step
const addNewStep = () => {
  editingStep.value = {
    name: '',
    type: 'Infusion',
    step_temp: 66,
    step_time: 60,
    ramp_time: 2,
    description: '',
  }
  stepErrors.value = []
  rememberOpener()
  showStepDialog.value = true
}

// Edit existing step
const editStep = (step: MashStep, index: number) => {
  editingStep.value = { ...step, index } as any
  stepErrors.value = []
  rememberOpener()
  showStepDialog.value = true
}

// Save step
const saveStep = () => {
  if (!editingStep.value) return

  stepErrors.value = validateStep(editingStep.value)
  if (stepErrors.value.length > 0) return

  const index = (editingStep.value as any).index
  if (index !== undefined) {
    // Update existing step
    const newSteps = [...steps.value]
    newSteps[index] = { ...editingStep.value }
    delete (newSteps[index] as any).index
    steps.value = newSteps
  } else {
    // Add new step
    addedStep = steps.value.length
    steps.value = [...steps.value, { ...editingStep.value }]
  }

  closeStepDialog()
}

/**
 * Delete step. Its Delete button goes with it, and focus fell to the page
 * body (#670). It goes to the step now in its place, else the one before,
 * else "Add First Step".
 */
const deleteStep = async (index: number) => {
  const step = steps.value[index]
  const ok = await confirmDialog.value?.ask({
    title: 'Delete this step?',
    description: `Step ${index + 1}, "${step?.name || 'unnamed'}", is taken off the schedule.`,
  })
  if (!ok) return
  steps.value = steps.value.filter((_, i) => i !== index)
  await nextTick()
  const next = Math.min(index, steps.value.length - 1)
  const target =
    next >= 0
      ? root.value?.querySelector<HTMLElement>(`[data-step-row="${next}"]`)
      : root.value?.querySelector<HTMLElement>('[data-add-first-step]')
  target?.focus()
}

// Move step up
const moveStepUp = (index: number) => {
  if (index === 0) return
  const newSteps = [...steps.value]
  ;[newSteps[index - 1], newSteps[index]] = [
    newSteps[index],
    newSteps[index - 1],
  ]
  steps.value = newSteps
}

// Move step down
const moveStepDown = (index: number) => {
  if (index === steps.value.length - 1) return
  const newSteps = [...steps.value]
  ;[newSteps[index], newSteps[index + 1]] = [
    newSteps[index + 1],
    newSteps[index],
  ]
  steps.value = newSteps
}

// Close dialog. The step being edited stays until the next open replaces it,
// so the dialog still has its fields while it fades out.
const closeStepDialog = () => {
  showStepDialog.value = false
}

// Escape or the corner cross
const onStepDialogOpenChange = (open: boolean) => {
  if (!open) closeStepDialog()
}

/**
 * Focus goes back to the button that opened the editor -- but "Add First
 * Step" is gone once the first step is there, and focus fell to the page
 * body (#654). Then it goes to the new step's row, whose own buttons are the
 * next Tab stops.
 */
const onStepDialogCloseAutoFocus = async (event: Event) => {
  const added = addedStep
  addedStep = null
  returnFocus(event)
  if (added === null) return
  await nextTick()
  const active = document.activeElement
  if (active && active !== document.body && active.isConnected) return
  root.value
    ?.querySelector<HTMLElement>(`[data-step-row="${added}"]`)
    ?.focus()
}

// Get step type color. Light pills in light mode; in dark mode a dark fill
// under pale text, 8:1 or more (#685, found by the #180 audit).
const getStepTypeColor = (type: string) => {
  switch (type) {
    case 'Infusion':
      return 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-900 dark:text-blue-100 dark:border-blue-700'
    case 'Temperature':
      return 'bg-orange-100 text-orange-800 border-orange-300 dark:bg-orange-900 dark:text-orange-100 dark:border-orange-700'
    case 'Decoction':
      return 'bg-purple-100 text-purple-800 border-purple-300 dark:bg-purple-900 dark:text-purple-100 dark:border-purple-700'
    default:
      return 'bg-gray-100 text-gray-800 border-gray-300 dark:bg-gray-800 dark:text-gray-100 dark:border-gray-600'
  }
}
</script>

<template>
  <div ref="root" class="space-y-4">
    <!-- Header with summary -->
    <div class="flex justify-between items-center">
      <div>
        <h3 class="text-lg font-semibold">Mash Steps</h3>
        <p class="text-sm text-muted-foreground">
          {{ steps.length }} step{{ steps.length !== 1 ? 's' : '' }} • Total
          time: {{ plural(totalMashTime, 'minute') }}
        </p>
      </div>
      <Button size="sm" @click="addNewStep">
        <Icon name="lucide:plus" class="h-4 w-4 mr-2" />
        Add Step
      </Button>
    </div>

    <!-- Steps list -->
    <div
      v-if="steps.length === 0"
      class="text-center py-8 border-2 border-dashed rounded-lg"
    >
      <p class="text-muted-foreground mb-4">No mash steps defined yet</p>
      <Button variant="outline" data-add-first-step @click="addNewStep">
        <Icon name="lucide:plus" class="h-4 w-4 mr-2" />
        Add First Step
      </Button>
    </div>

    <div v-else class="space-y-3">
      <Card
        v-for="(step, index) in steps"
        :key="index"
        :data-step-row="index"
        :aria-label="`Step ${index + 1}: ${step.name}`"
        role="group"
        tabindex="-1"
        class="relative focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      >
        <CardContent class="pt-6">
          <div class="flex items-start gap-4">
            <!-- Step number badge -->
            <div class="flex-shrink-0">
              <div
                class="w-10 h-10 rounded-full bg-primary text-primary-foreground flex items-center justify-center font-semibold"
              >
                {{ index + 1 }}
              </div>
            </div>

            <!-- Step details -->
            <div class="flex-1 min-w-0">
              <div class="flex items-start justify-between mb-2">
                <div>
                  <h4 class="font-semibold text-lg">{{ step.name }}</h4>
                  <!-- Outline: the default variant turned the pill the theme
                       colour on hover, and it is not a button (#709). -->
                  <Badge
                    variant="outline"
                    :class="getStepTypeColor(step.type)"
                    class="mt-1"
                  >
                    {{ step.type }}
                  </Badge>
                </div>
              </div>

              <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3 text-sm">
                <div>
                  <span class="text-muted-foreground">Temperature:</span>
                  <span class="font-semibold ml-1">{{ step.step_temp }}°C</span>
                </div>
                <div>
                  <span class="text-muted-foreground">Duration:</span>
                  <span class="font-semibold ml-1"
                    >{{ step.step_time }} min</span
                  >
                </div>
                <div v-if="step.ramp_time">
                  <span class="text-muted-foreground">Ramp Time:</span>
                  <span class="font-semibold ml-1"
                    >{{ step.ramp_time }} min</span
                  >
                </div>
                <div v-if="step.decoction_amt">
                  <span class="text-muted-foreground">Decoction:</span>
                  <span class="font-semibold ml-1">{{
                    step.decoction_amt
                  }}</span>
                </div>
              </div>

              <p
                v-if="step.description"
                class="text-sm text-muted-foreground mt-2"
              >
                {{ step.description }}
              </p>
            </div>

            <!-- Actions -->
            <div class="flex-shrink-0 flex flex-col gap-1">
              <Button
                variant="ghost"
                size="sm"
                :disabled="index === 0"
                class="h-8 w-8 p-0"
                :aria-label="`Move step ${index + 1} up`"
                @click="moveStepUp(index)"
              >
                <Icon name="lucide:chevron-up" class="h-4 w-4" />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                :disabled="index === steps.length - 1"
                class="h-8 w-8 p-0"
                :aria-label="`Move step ${index + 1} down`"
                @click="moveStepDown(index)"
              >
                <Icon name="lucide:chevron-down" class="h-4 w-4" />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                class="h-8 w-8 p-0"
                :aria-label="`Edit step ${index + 1}`"
                @click="editStep(step, index)"
              >
                <span class="text-xs">✏️</span>
              </Button>
              <Button
                variant="ghost"
                size="sm"
                class="h-8 w-8 p-0 text-destructive"
                :aria-label="`Delete step ${index + 1}`"
                @click="deleteStep(index)"
              >
                <Icon name="lucide:trash" class="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>

    <!--
      Step Edit Dialog: the shared dialog (#644), announced as one, focus kept
      inside, Escape and the corner cross close it like Cancel. A click on the
      page outside does not -- it never did, and it would lose what was typed.
      As wide as the overlay was (42rem, less a margin), and 90dvh at every
      width (#641), the phone sheet included.
    -->
    <Dialog :open="showStepDialog" @update:open="onStepDialogOpenChange">
      <DialogContent
        class="sm:max-w-[min(42rem,calc(100vw-2rem))] max-h-[90dvh] max-sm:!max-h-[90dvh] overflow-y-auto"
        @interact-outside="(event: Event) => event.preventDefault()"
        @close-auto-focus="onStepDialogCloseAutoFocus"
      >
        <DialogHeader>
          <DialogTitle
            >{{
              (editingStep as any)?.index !== undefined ? 'Edit' : 'Add'
            }}
            Mash Step</DialogTitle
          >
          <DialogDescription
            >Configure the mash step parameters</DialogDescription
          >
        </DialogHeader>
        <div v-if="editingStep" class="space-y-4">
          <div class="space-y-2">
            <Label for="stepName">Step Name *</Label>
            <Input
              id="stepName"
              v-model="editingStep.name"
              placeholder="e.g., Saccharification Rest"
            />
          </div>

          <div class="space-y-2">
            <Label for="stepType">Step Type *</Label>
            <select
              id="stepType"
              v-model="editingStep.type"
              class="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            >
              <option
                v-for="type in stepTypes"
                :key="type.value"
                :value="type.value"
              >
                {{ type.label }} - {{ type.description }}
              </option>
            </select>
          </div>

          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="stepTemp">Temperature (°C) *</Label>
              <Input
                id="stepTemp"
                v-model.number="editingStep.step_temp"
                type="number"
                min="0"
                max="100"
                step="0.5"
              />
            </div>

            <div class="space-y-2">
              <Label for="stepTime">Duration (minutes) *</Label>
              <Input
                id="stepTime"
                v-model.number="editingStep.step_time"
                type="number"
                min="0"
                max="300"
                step="5"
              />
            </div>
          </div>

          <div class="space-y-2">
            <Label for="rampTime">Ramp Time (minutes)</Label>
            <Input
              id="rampTime"
              v-model.number="editingStep.ramp_time"
              type="number"
              min="0"
              max="60"
              step="1"
            />
            <p class="text-xs text-muted-foreground">
              Time to reach target temperature
            </p>
          </div>

          <div v-if="editingStep.type === 'Decoction'" class="space-y-2">
            <Label for="decoctionAmt">Decoction Amount</Label>
            <Input
              id="decoctionAmt"
              v-model="editingStep.decoction_amt"
              placeholder="e.g., 30%"
            />
          </div>

          <div class="space-y-2">
            <Label for="stepDescription">Description</Label>
            <textarea
              id="stepDescription"
              v-model="editingStep.description"
              class="flex min-h-[80px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              placeholder="Additional notes about this step..."
            />
          </div>

          <Alert>
            <AlertDescription>
              <strong>Validation:</strong>
              <ul class="list-disc list-inside text-sm mt-1">
                <li>Temperature: 0-100°C</li>
                <li>Duration: 0-300 minutes</li>
                <li>Ramp time: 0-60 minutes</li>
              </ul>
            </AlertDescription>
          </Alert>

          <!-- Why Save Step was refused (#685) -->
          <div
            v-if="stepErrors.length"
            id="mash-step-errors"
            role="alert"
            class="rounded-md border border-destructive bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            <p class="font-semibold">The step was not saved:</p>
            <ul class="list-disc list-inside mt-1">
              <li v-for="message in stepErrors" :key="message">
                {{ message }}
              </li>
            </ul>
          </div>

          <div class="flex justify-end gap-2">
            <Button variant="outline" @click="closeStepDialog">Cancel</Button>
            <Button @click="saveStep">Save Step</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>

    <ConfirmDialog ref="confirmDialog" />
  </div>
</template>
