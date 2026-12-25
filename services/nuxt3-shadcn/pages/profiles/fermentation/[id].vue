<script setup lang="ts">
import { plural } from '~/lib/plural'
import { ref, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import PressureInput from '@/components/PressureInput.vue'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  useFermentationProfiles,
  STEP_TYPES,
  type FermentationProfile,
  type FermentationStep,
} from '@/composables/useFermentationProfiles'
import ProfileTemperatureChart from '~/components/batch/ProfileTemperatureChart.vue'
import ConfirmDialog from '~/components/ConfirmDialog.vue'
import { tx } from '@/lib/translate'

const router = useRouter()
const route = useRoute()
const {
  getProfile,
  updateProfile,
  addStep: apiAddStep,
  updateStep: apiUpdateStep,
  deleteStep: apiDeleteStep,
} = useFermentationProfiles()

const profileId = computed(() => parseInt(route.params.id as string))
const profile = ref<FermentationProfile | null>(null)
const loading = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)
// Asks before a step is deleted, in the app (#709); was the browser's confirm().
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
// Why a step's last save was refused, by step id. Shown on the step itself,
// next to its boxes, where a refused blur-save can be seen (#676).
const stepErrors = ref<Record<number, string>>({})
// Why a step's delete was refused, by step id. Said on the step, once: no
// toast, and not above the form, far from the step (#685).
const deleteErrors = ref<Record<number, string>>({})
// Each step as the server last took it, by step id. The chart draws these,
// not the boxes, so a refused value is never plotted (#676).
const savedSteps = ref<Record<number, FermentationStep>>({})

const rememberSaved = (steps: FermentationStep[] = []) => {
  for (const step of steps) {
    if (step.id) savedSteps.value[step.id] = { ...step }
  }
}

async function fetchProfile() {
  loading.value = true
  error.value = null

  try {
    const response = await getProfile(profileId.value)
    if (response.error.value) {
      error.value = response.error.value
    } else {
      profile.value = response.data.value
      rememberSaved(profile.value?.steps)
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : tx('Failed to fetch profile')
  } finally {
    loading.value = false
  }
}

async function addStep() {
  if (!profile.value) return

  const newOrder = (profile.value.steps?.length || 0) + 1
  const newStep: FermentationStep = {
    step_order: newOrder,
    name: '',
    step_type: 'primary',
    temperature: 20,
    duration_days: 7,
    ramp_days: 0,
  }

  try {
    const response = await apiAddStep(profileId.value, newStep)
    if (response.error.value) {
      error.value = response.error.value
    } else {
      // Refresh the profile to get the new step with ID
      await fetchProfile()
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : tx('Failed to add step')
  }
}

async function removeStep(stepId: number, index: number) {
  const name = profile.value?.steps?.[index]?.name
  const ok = await confirmDialog.value?.ask({
    title: tx('Delete this step?'),
    description: tx('Step {0}, "{1}", is deleted from this profile straight away.', [index + 1, name || 'unnamed']),
  })
  if (!ok) return

  delete deleteErrors.value[stepId]
  try {
    // A refused delete keeps the step on screen and says why (#626), on the
    // step (#685).
    const response = await apiDeleteStep(stepId, { toastOnError: false })
    if (response.error.value) {
      deleteErrors.value[stepId] = response.error.value
      return
    }
    // Remove from local list
    if (profile.value?.steps) {
      profile.value.steps.splice(index, 1)
      // Reorder remaining steps
      profile.value.steps.forEach((step, idx) => {
        step.step_order = idx + 1
      })
    }
  } catch (e) {
    deleteErrors.value[stepId] =
      e instanceof Error ? e.message : tx('Failed to delete step')
  }
}

// Null when the step was saved, else the server's reason. A refused save
// used to be dropped, and Save went back to the list as if all was well
// (#626). The reason is shown on the step, and Save Changes puts it above the
// form too. No toast as well: each blur and each Save Changes raised one, and
// they stacked up, all saying the same thing (#676).
async function saveStep(step: FermentationStep): Promise<string | null> {
  if (!step.id) return null
  const id = step.id

  let refusal: string | null
  try {
    const response = await apiUpdateStep(id, step, { toastOnError: false })
    refusal = response.error.value
  } catch (e) {
    refusal = e instanceof Error ? e.message : tx('Failed to update step')
  }

  if (refusal) {
    stepErrors.value[id] = refusal
    return refusal
  }
  const previous = stepErrors.value[id]
  delete stepErrors.value[id]
  // Saved now: the message above the form about it is out of date too.
  if (previous && error.value === previous) error.value = null
  rememberSaved([step])
  return null
}

const totalDays = computed(() => {
  if (!profile.value?.steps) return 0
  return profile.value.steps.reduce(
    (sum, step) => sum + (step.duration_days || 0),
    0
  )
})

// Steps mapped for the shared temperature-vs-time chart (same one the batch
// planning phase uses). It draws each step as last saved (#676): a box is
// saved as it is left, so the graph follows each edit then, and a value the
// server refused is not drawn.
const chartSteps = computed(() =>
  (profile.value?.steps || [])
    .map((step) => (step.id && savedSteps.value[step.id]) || step)
    .map((step) => ({
      name: step.name || getStepTypeLabel(step.step_type),
      temperature: Number(step.temperature) || 0,
      hold: Number(step.duration_days) || 0,
      ramp: Number(step.ramp_days) || 0,
    }))
)

async function handleSave() {
  if (!profile.value) return

  if (!profile.value.name.trim()) {
    error.value = tx('Profile name is required')
    return
  }

  saving.value = true
  error.value = null

  try {
    // Update profile details
    const response = await updateProfile(profileId.value, {
      name: profile.value.name,
      description: profile.value.description,
      is_pressurized: profile.value.is_pressurized,
      is_template: profile.value.is_template,
    })

    if (response.error.value) {
      error.value = response.error.value
    } else {
      // Save all steps; stay on the page if one is refused, so its reason
      // can be read and the step fixed.
      let firstRefusal: string | null = null
      for (const step of profile.value.steps ?? []) {
        const refusal = await saveStep(step)
        firstRefusal ??= refusal
      }
      // Navigate back to the list
      if (firstRefusal) error.value = firstRefusal
      else router.push('/profiles/fermentation')
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : tx('Failed to update profile')
  } finally {
    saving.value = false
  }
}

function getStepTypeLabel(value: string): string {
  const type = STEP_TYPES.find((t) => t.value === value)
  return type?.label || value
}

onMounted(fetchProfile)
</script>

<template>
  <div class="max-w-4xl mx-auto">
    <div class="mb-6">
      <h1 class="text-2xl font-semibold">Edit Fermentation Profile</h1>
      <p class="text-sm text-muted-foreground mt-1">
        Update your fermentation schedule
      </p>
    </div>

    <div
      v-if="error"
      class="bg-destructive/10 border border-destructive text-destructive px-4 py-3 rounded mb-4"
    >
      {{ error }}
    </div>

    <div v-if="loading" class="flex items-center justify-center py-8">
      <p class="text-muted-foreground">Loading profile...</p>
    </div>

    <div v-else-if="profile">
      <!-- Profile Details -->
      <Card class="mb-6">
        <CardHeader>
          <CardTitle>Profile Details</CardTitle>
        </CardHeader>
        <CardContent class="space-y-4">
          <div>
            <Label for="name">Profile Name *</Label>
            <Input
              id="name"
              v-model="profile.name"
              placeholder="e.g., My Custom Ale Profile"
            />
          </div>

          <div>
            <Label for="description">Description</Label>
            <Textarea
              id="description"
              v-model="profile.description"
              placeholder="Describe this fermentation profile..."
              rows="3"
            />
          </div>

          <div class="flex items-center space-x-2">
            <Checkbox
              id="pressurized"
              v-model:checked="profile.is_pressurized"
            />
            <Label for="pressurized" class="cursor-pointer"
              >Use pressurized fermentation</Label
            >
          </div>

          <div class="flex items-center space-x-2">
            <Checkbox id="template" v-model:checked="profile.is_template" />
            <Label for="template" class="cursor-pointer"
              >Save as template</Label
            >
          </div>
        </CardContent>
      </Card>

      <!-- Temperature Schedule graph -->
      <Card v-if="chartSteps.length" class="mb-6">
        <CardHeader>
          <CardTitle>Temperature Schedule</CardTitle>
          <CardDescription>
            Temperature vs. time across the {{ plural(chartSteps.length, 'step') }}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ProfileTemperatureChart
            :steps="chartSteps"
            time-unit="days"
            :height="220"
          />
        </CardContent>
      </Card>

      <!-- Fermentation Steps -->
      <Card class="mb-6">
        <CardHeader>
          <div class="flex items-center justify-between">
            <div>
              <CardTitle>Fermentation Steps</CardTitle>
              <CardDescription>
                Total duration: {{ plural(totalDays, 'day') }}
              </CardDescription>
            </div>
            <Button variant="outline" size="sm" @click="addStep"
              >Add Step</Button
            >
          </div>
        </CardHeader>
        <CardContent>
          <div
            v-if="!profile.steps || profile.steps.length === 0"
            class="text-center py-8 text-muted-foreground"
          >
            No steps added yet. Click "Add Step" to create your first
            fermentation step.
          </div>

          <div v-else class="space-y-4">
            <Card
              v-for="(step, index) in profile.steps"
              :key="step.id || index"
              class="border"
            >
              <CardContent class="pt-6">
                <div class="flex items-start gap-4">
                  <div class="flex-1 grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <!-- Step Name -->
                    <div>
                      <Label :for="`step-name-${index}`">Step Name</Label>
                      <Input
                        :id="`step-name-${index}`"
                        v-model="step.name"
                        placeholder="e.g., Primary Fermentation"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Step Type -->
                    <div>
                      <Label :for="`step-type-${index}`">Step Type</Label>
                      <Select
                        v-model="step.step_type"
                        @update:model-value="saveStep(step)"
                      >
                        <SelectTrigger :id="`step-type-${index}`">
                          <SelectValue>{{
                            getStepTypeLabel(step.step_type)
                          }}</SelectValue>
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem
                            v-for="type in STEP_TYPES"
                            :key="type.value"
                            :value="type.value"
                          >
                            {{ type.label }}
                          </SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <!-- Temperature -->
                    <div>
                      <Label :for="`step-temp-${index}`"
                        >Temperature (°C)</Label
                      >
                      <Input
                        :id="`step-temp-${index}`"
                        v-model.number="step.temperature"
                        type="number"
                        step="0.5"
                        placeholder="20"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Duration -->
                    <div>
                      <Label :for="`step-duration-${index}`"
                        >Duration (days)</Label
                      >
                      <Input
                        :id="`step-duration-${index}`"
                        v-model.number="step.duration_days"
                        type="number"
                        placeholder="7"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Ramp Days -->
                    <div>
                      <Label :for="`step-ramp-${index}`"
                        >Ramp Time (days)</Label
                      >
                      <Input
                        :id="`step-ramp-${index}`"
                        v-model.number="step.ramp_days"
                        type="number"
                        placeholder="0"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Pressure (if pressurized) -->
                    <div v-if="profile.is_pressurized">
                      <!-- Stored in psi; typed in psi or bar. -->
                      <Label :for="`step-pressure-${index}`"
                        >Pressure</Label
                      >
                      <PressureInput
                        :id="`step-pressure-${index}`"
                        :model-value="step.pressure_psi"
                        stored-unit="psi"
                        :placeholder="15"
                        @update:model-value="(v) => (step.pressure_psi = v)"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Notes -->
                    <div class="sm:col-span-2">
                      <Label :for="`step-notes-${index}`">Notes</Label>
                      <Textarea
                        :id="`step-notes-${index}`"
                        v-model="step.notes"
                        placeholder="Optional notes..."
                        rows="2"
                        @blur="saveStep(step)"
                      />
                    </div>

                    <!-- Why this step's last save was refused (#676) -->
                    <p
                      v-if="step.id && stepErrors[step.id]"
                      role="alert"
                      class="sm:col-span-2 text-sm text-destructive"
                    >
                      Not saved: {{ stepErrors[step.id] }}
                    </p>

                    <!-- Why this step's delete was refused (#685) -->
                    <p
                      v-if="step.id && deleteErrors[step.id]"
                      role="alert"
                      class="sm:col-span-2 text-sm text-destructive"
                    >
                      Not deleted: {{ deleteErrors[step.id] }}
                    </p>
                  </div>

                  <!-- Step Controls -->
                  <div class="flex flex-col gap-2">
                    <Button
                      variant="destructive"
                      size="icon"
                      title="Remove step"
                      :disabled="!step.id"
                      @click="step.id && removeStep(step.id, index)"
                    >
                      ✕
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>

      <!-- Actions -->
      <div class="flex justify-between">
        <Button variant="outline" @click="router.push('/profiles/fermentation')"
          >Back to List</Button
        >
        <Button :disabled="saving" @click="handleSave">
          {{ saving ? 'Saving...' : 'Save Changes' }}
        </Button>
      </div>
    </div>

    <ConfirmDialog ref="confirmDialog" />
  </div>
</template>
