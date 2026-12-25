<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from '@/composables/useApi'
import {
  mashProfileWriteBody,
  mashStepWriteBody,
  type MashProfileForm,
} from '@/composables/mashProfileForm'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '~/components/ui/card'
import { Button } from '~/components/ui/button'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '~/components/ui/tabs'
import MashStepDesigner from '~/components/mash/MashStepDesigner.vue'
import MashTemplateSelector from '~/components/mash/MashTemplateSelector.vue'
import { tx } from '@/lib/translate'

// useApi goes through fetch, which plugins/auth.client.ts wraps to attach the
// bearer token. This page used axios (XHR) and so saved nothing while signed
// in -- 401, no message (GitHub #365).
const api = useApi()

const router = useRouter()

// State
const showTemplateSelector = ref(true)
// A new profile: no name, no steps, the page's usual starting temperatures.
const blankMash = (): MashProfileForm => ({
  name: '',
  version: 1,
  grain_temp: 20,
  tun_temp: 20,
  sparge_temp: 76,
  ph: 5.4,
  tun_weight: 15,
  tun_specific_heat: 3,
  notes: '',
  display_grain_temp: '20 °C',
  display_tun_temp: '20 °C',
  display_sparge_temp: '76 °C',
  display_tun_weight: '15 lb',
})
const mash = ref(blankMash())

const mashSteps = ref<any[]>([])
const isLoading = ref(false)
const error = ref('')
// Why the chosen template was refused (a name already taken, say). It is
// shown in the picker, which stays open (#670): this page's error box is
// behind the dialog, and the toast was the only sign of it.
const templateRefusal = ref('')
// The request for the chosen template is running: the picker's "Use
// Template" is disabled until it is answered (#685).
const creatingFromTemplate = ref(false)

// Handle template selection
const handleTemplateSelected = async (template: any, customName: string) => {
  if (creatingFromTemplate.value) return
  creatingFromTemplate.value = true
  isLoading.value = true
  error.value = ''
  templateRefusal.value = ''

  // custom_name is a query parameter on the backend, not part of the body.
  const query = customName
    ? `?custom_name=${encodeURIComponent(customName)}`
    : ''
  const { data, error: postError } = await api.post<{ id: string }>(
    `/api/mash/from-template/${template.id}${query}`,
    null,
    // The picker says why, next to the name.
    { toastOnError: false }
  )
  isLoading.value = false
  creatingFromTemplate.value = false

  if (postError.value || !data.value?.id) {
    templateRefusal.value =
      postError.value || tx('Failed to create profile from template')
    return
  }
  // Navigate to the edit page of the newly created profile
  router.push(`/profiles/mash/${data.value.id}`)
}

/**
 * The picker gives focus back to the "Use Template" button that opened it
 * (#644). The first time it opens with the page, so there is none, and focus
 * fell to the page body (#670). Then it goes to Profile Name, the first box
 * of the form.
 */
const focusFormIfLost = async () => {
  await nextTick()
  const active = document.activeElement
  if (active && active !== document.body && active.isConnected) return
  document.getElementById('name')?.focus()
}

// Close template selector and keep whatever the form holds
const closeTemplateSelector = () => {
  showTemplateSelector.value = false
  templateRefusal.value = ''
  focusFormIfLost()
}

// "Start from Scratch" + Continue (#498): the form, emptied -- also when the
// chooser was reopened with "Use Template" after something was typed.
const startFromScratch = () => {
  mash.value = blankMash()
  mashSteps.value = []
  error.value = ''
  templateRefusal.value = ''
  showTemplateSelector.value = false
  focusFormIfLost()
}

// Save mash profile
const saveMash = async () => {
  // Validate
  if (!mash.value.name.trim()) {
    error.value = tx('Please provide a name for the mash profile')
    return
  }

  isLoading.value = true
  error.value = ''

  // The message lands twice on purpose: in this page's destructive error box,
  // and in useApi's toast. On an expired session the auth wrapper redirects to
  // /login straight away, which unmounts this page -- the toast is the only
  // thing that survives to tell the user why.
  const { data, error: postError } = await api.post<{ id: number }>(
    '/api/mash',
    // Empty number boxes as null, and the display fields to match (#626).
    mashProfileWriteBody(mash.value)
  )

  if (postError.value || !data.value?.id) {
    isLoading.value = false
    error.value = postError.value || tx('Failed to save mash profile')
    return
  }

  // Create mash steps if any. A step that fails leaves the profile in place
  // with the steps saved so far, so name the step rather than imply nothing
  // was written.
  const profileId = data.value.id
  for (const [index, step] of mashSteps.value.entries()) {
    const { error: stepError } = await api.post(
      `/api/mash/${profileId}/steps`,
      // Empty number boxes as null, as for the profile (#626).
      mashStepWriteBody(step),
      // The box below says which step failed, in more detail than the toast.
      { toastOnError: false }
    )
    if (stepError.value) {
      isLoading.value = false
      error.value = tx('Profile "{0}" was saved, but step {1} failed: {2}', [mash.value.name, index + 1, stepError.value])
      return
    }
  }

  isLoading.value = false
  // Navigate back
  router.push('/profiles/mash')
}

// Cancel
const cancel = () => {
  router.back()
}
</script>

<template>
  <div class="w-full py-6 space-y-6">
    <!-- Template selector dialog -->
    <MashTemplateSelector
      v-if="showTemplateSelector"
      :refusal="templateRefusal"
      :pending="creatingFromTemplate"
      @template-selected="handleTemplateSelected"
      @start-from-scratch="startFromScratch"
      @close="closeTemplateSelector"
    />

    <!-- Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-3xl font-bold tracking-tight">Create Mash Profile</h1>
        <p class="text-muted-foreground">Design a step-by-step mash schedule</p>
      </div>
      <Button variant="outline" @click="showTemplateSelector = true">
        Use Template
      </Button>
    </div>

    <!-- Error display -->
    <div
      v-if="error"
      class="bg-destructive/10 text-destructive border border-destructive rounded-lg p-4"
    >
      {{ error }}
    </div>

    <!-- Main form -->
    <Tabs default-value="basic" class="w-full">
      <TabsList>
        <TabsTrigger value="basic">Basic Info</TabsTrigger>
        <TabsTrigger value="steps">Mash Steps</TabsTrigger>
      </TabsList>

      <!-- Basic Info Tab -->
      <TabsContent value="basic" class="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Profile Information</CardTitle>
            <CardDescription>Basic mash profile settings</CardDescription>
          </CardHeader>
          <CardContent class="space-y-4">
            <div class="space-y-2">
              <Label for="name">Profile Name *</Label>
              <Input
                id="name"
                v-model="mash.name"
                placeholder="e.g., Single Infusion - Medium Body"
                required
              />
            </div>

            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div class="space-y-2">
                <Label for="grain_temp">Grain Temperature (°C)</Label>
                <Input
                  id="grain_temp"
                  v-model.number="mash.grain_temp"
                  type="number"
                  min="0"
                  max="50"
                />
              </div>

              <div class="space-y-2">
                <Label for="tun_temp">Tun Temperature (°C)</Label>
                <Input
                  id="tun_temp"
                  v-model.number="mash.tun_temp"
                  type="number"
                  min="0"
                  max="50"
                />
              </div>

              <div class="space-y-2">
                <Label for="sparge_temp">Sparge Temperature (°C)</Label>
                <Input
                  id="sparge_temp"
                  v-model.number="mash.sparge_temp"
                  type="number"
                  min="60"
                  max="85"
                />
              </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div class="space-y-2">
                <Label for="ph">Target pH</Label>
                <Input
                  id="ph"
                  v-model.number="mash.ph"
                  type="number"
                  min="4.0"
                  max="6.0"
                  step="0.1"
                />
              </div>

              <div class="space-y-2">
                <Label for="tun_weight">Tun Weight (lb)</Label>
                <Input
                  id="tun_weight"
                  v-model.number="mash.tun_weight"
                  type="number"
                  min="0"
                />
              </div>

              <div class="space-y-2">
                <Label for="tun_specific_heat">Tun Specific Heat</Label>
                <Input
                  id="tun_specific_heat"
                  v-model.number="mash.tun_specific_heat"
                  type="number"
                  min="0"
                  step="0.1"
                />
              </div>
            </div>

            <div class="space-y-2">
              <Label for="notes">Notes</Label>
              <textarea
                id="notes"
                v-model="mash.notes"
                class="flex min-h-[100px] w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
                placeholder="Add any additional notes about this mash profile..."
              />
            </div>
          </CardContent>
        </Card>
      </TabsContent>

      <!-- Mash Steps Tab -->
      <TabsContent value="steps" class="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Mash Schedule</CardTitle>
            <CardDescription
              >Define the step-by-step mash process</CardDescription
            >
          </CardHeader>
          <CardContent>
            <MashStepDesigner v-model="mashSteps" />
          </CardContent>
        </Card>
      </TabsContent>
    </Tabs>

    <!-- Actions -->
    <div class="flex justify-end gap-4">
      <Button variant="outline" :disabled="isLoading" @click="cancel">
        Cancel
      </Button>
      <Button :disabled="isLoading" @click="saveMash">
        {{ isLoading ? 'Saving...' : 'Save Profile' }}
      </Button>
    </div>
  </div>
</template>
