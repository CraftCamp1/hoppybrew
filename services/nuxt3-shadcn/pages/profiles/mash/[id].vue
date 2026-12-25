<script setup lang="ts">
import { plural } from '~/lib/plural'
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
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
import ProfileTemperatureChart from '~/components/batch/ProfileTemperatureChart.vue'
import { refusedAs } from '~/composables/useApi'
import { useMashProfiles } from '~/composables/useMashProfiles'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const route = useRoute()
const profileId = String(route.params.id || '')
const { getMashProfile, getMashSteps, addMashStep } = useMashProfiles()
const router = useRouter()

const loading = ref(false)
const error = ref<string | null>(null)

type MashProfile = { id: string; name?: string; notes?: string }

const profile = ref<MashProfile | null>(null)

type MashStep = {
  id: number
  name?: string | null
  type?: string | null
  step_temp?: number | null
  step_time?: number | null
  description?: string | null
}

const steps = ref<MashStep[]>([])

// Steps mapped for the shared temperature-vs-time chart (time in minutes).
const chartSteps = computed(() =>
  steps.value.map((s) => ({
    name: s.name || s.type || 'Step',
    temperature: Number(s.step_temp) || 0,
    hold: Number(s.step_time) || 0,
    ramp: 0,
  }))
)

const stepFormOpen = ref(false)
const stepName = ref('')
const stepType = ref('')
const stepTemperature = ref('')
const stepTime = ref('')
const stepDescription = ref('')

async function fetchProfile() {
  loading.value = true
  error.value = null
  try {
    profile.value = await getMashProfile<MashProfile>(profileId).catch(
      refusedAs(tx('Failed to load mash profile'))
    )

    const stepsData = await getMashSteps(profileId).catch(
      refusedAs(tx('Failed to load mash steps'))
    )
    steps.value = Array.isArray(stepsData) ? stepsData : []
  } catch (e: any) {
    error.value = e?.message || tx('Failed to load mash profile')
    profile.value = null
    steps.value = []
  } finally {
    loading.value = false
  }
}

function resetStepForm() {
  stepName.value = ''
  stepType.value = ''
  stepTemperature.value = ''
  stepTime.value = ''
  stepDescription.value = ''
}

async function saveStep() {
  if (!stepName.value || !stepTemperature.value || !stepTime.value) return

  try {
    await addMashStep(profileId, {
      name: stepName.value,
      type: stepType.value || undefined,
      step_temp: Number(stepTemperature.value) || undefined,
      step_time: Number(stepTime.value) || undefined,
      description: stepDescription.value || undefined,
    }).catch(refusedAs(tx('Failed to save mash step')))

    stepFormOpen.value = false
    resetStepForm()
    await fetchProfile()
  } catch (e: any) {
    error.value = e?.message || tx('Failed to save mash step')
  }
}

onMounted(fetchProfile)
</script>

<template>
  <div class="w-full py-6 space-y-6">
    <div class="flex items-start justify-between gap-4">
      <div>
        <p class="text-sm text-muted-foreground">Mash Profile</p>
        <h1 class="text-3xl font-bold">{{ profile?.name || 'Mash Profile' }}</h1>
      </div>
      <div class="flex gap-2">
        <Button variant="outline" type="button" @click="router.push('/profiles/mash')">
          Back
        </Button>
        <Button type="button" @click="stepFormOpen = true">Add Step</Button>
      </div>
    </div>

    <Card v-if="!loading && !error && chartSteps.length" class="mb-4">
      <CardHeader>
        <CardTitle>Temperature Schedule</CardTitle>
        <CardDescription>
          Mash temperature vs. time across {{ plural(chartSteps.length, 'step') }}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ProfileTemperatureChart
          :steps="chartSteps"
          time-unit="min"
          :height="220"
        />
      </CardContent>
    </Card>

    <Card>
      <CardHeader>
        <CardTitle>Profile Details</CardTitle>
        <CardDescription>{{ profile?.notes || 'Temperature steps and rests' }}</CardDescription>
      </CardHeader>
      <CardContent>
        <div v-if="loading" class="text-muted-foreground">Loading profile…</div>
        <div v-else-if="error" class="text-destructive">{{ error }}</div>
        <div v-else class="space-y-3">
          <div v-if="steps.length === 0" class="text-muted-foreground">
            No steps yet. Use Add Step to define the mash schedule.
          </div>
          <div v-else class="space-y-2">
            <div
              v-for="step in steps"
              :key="step.id"
              class="flex items-center justify-between rounded border border-border p-3"
            >
              <div>
                <div class="font-medium">{{ step.name || 'Step' }}</div>
                <div class="text-sm text-muted-foreground">
                  {{ step.type || '—' }}
                  <span v-if="step.step_temp != null"> • {{ step.step_temp }}°C</span>
                  <span v-if="step.step_time != null"> • {{ step.step_time }} min</span>
                </div>
              </div>
              <div class="text-sm text-muted-foreground">{{ step.description || '' }}</div>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>

    <Card v-if="stepFormOpen">
      <CardHeader>
        <CardTitle>Add Mash Step</CardTitle>
        <CardDescription>Define a rest step</CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <div class="space-y-2">
          <Label for="step-name">Step Name</Label>
          <Input id="step-name" v-model="stepName" placeholder="Beta rest" />
        </div>
        <div class="space-y-2">
          <Label for="step-type">Type</Label>
          <Input id="step-type" v-model="stepType" placeholder="Infusion" />
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="step-temperature">Temperature</Label>
            <Input id="step-temperature" v-model="stepTemperature" placeholder="65" />
          </div>
          <div class="space-y-2">
            <Label for="step-time">Time (min)</Label>
            <Input id="step-time" v-model="stepTime" placeholder="60" />
          </div>
        </div>
        <div class="space-y-2">
          <Label for="step-description">Description</Label>
          <Input
            id="step-description"
            v-model="stepDescription"
            placeholder="Main conversion step"
          />
        </div>
        <div class="flex items-center justify-end gap-2">
          <Button type="button" variant="outline" @click="stepFormOpen = false">Cancel</Button>
          <Button type="button" @click="saveStep">Save</Button>
        </div>
      </CardContent>
    </Card>
  </div>
</template>
