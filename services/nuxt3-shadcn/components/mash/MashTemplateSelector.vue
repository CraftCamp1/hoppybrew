<script setup lang="ts">
import { plural } from '~/lib/plural'
import { ref, onMounted, nextTick, watch } from 'vue'
import { Card, CardContent } from '~/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '~/components/ui/dialog'
import { Button } from '~/components/ui/button'
import { Badge } from '~/components/ui/badge'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import { refusedAs } from '~/composables/useApi'
import { useMashProfiles } from '~/composables/useMashProfiles'
import { useDialogFocusReturn } from '~/composables/useDialogFocusReturn'

const { listMashTemplates } = useMashProfiles()

const props = defineProps<{
  /**
   * Why the page refused the chosen template, such as a name already taken
   * (#670). Shown here, in the dialog, which stays open: the page's own
   * error box is behind it.
   */
  refusal?: string
  /**
   * The page's request for the chosen template is running. "Use Template"
   * is disabled meanwhile: a double press sent two requests, and the second
   * was refused as a taken name (#685).
   */
  pending?: boolean
}>()

// Emits
const emit = defineEmits<{
  'template-selected': [template: MashTemplate, customName: string]
  /** "Start from Scratch" was chosen: open the empty form (#498). */
  'start-from-scratch': []
  close: []
}>()

// The picker is a dialog for as long as it is mounted: its page shows it with
// `v-if` and takes it away on `close` (#644). The button that mounted it still
// has focus here, before the dialog takes it, so that is where it goes back.
const { rememberOpener, returnFocus } = useDialogFocusReturn()
rememberOpener()

const onOpenChange = (open: boolean) => {
  if (!open) emit('close')
}

// Types
interface MashTemplate {
  id: string
  name: string
  description: string
  grain_temp: number
  tun_temp: number
  sparge_temp: number
  ph: number
  notes: string
  steps: any[]
}

// State
const templates = ref<MashTemplate[]>([])
const selectedTemplate = ref<MashTemplate | null>(null)
const customName = ref('')
const loading = ref(false)
const error = ref('')

// Fetch templates
const fetchTemplates = async () => {
  loading.value = true
  error.value = ''

  try {
    const data = await listMashTemplates<MashTemplate>().catch(
      refusedAs('Failed to fetch templates')
    )
    templates.value = data
  } catch (err: any) {
    error.value = err.message || 'Failed to load templates'
    console.error('Error fetching templates:', err)
  } finally {
    loading.value = false
  }
  // The list has come; if nobody has moved focus meanwhile, it goes to the
  // chosen option (also after Retry, whose button is gone now).
  await nextTick()
  const active = document.activeElement
  if (!active || active === document.body || active === dialogBox.value) {
    focusChoice()
  }
}

/**
 * Focus starts on the chosen option (#654), "Start from Scratch" at first,
 * so the arrow keys pick a template straight away. The picker opens while
 * its templates load, and radix would put focus on Cancel; until they are
 * there it is on the dialog itself.
 */
const dialogBox = ref<HTMLElement | null>(null)
const focusChoice = () => {
  const box = dialogBox.value
  const checked = box?.querySelector<HTMLElement>(
    'input[name="mash-template"]:checked'
  )
  ;(checked ?? box)?.focus()
}
const onOpenAutoFocus = (event: Event) => {
  event.preventDefault()
  dialogBox.value = event.target as HTMLElement
  focusChoice()
}

// The refusal is shown until the name or the choice changes. Focus goes to
// the name, selected, so typing replaces it (End keeps it to add to).
const shownRefusal = ref('')
watch(
  () => props.refusal,
  async (refusal) => {
    shownRefusal.value = refusal ?? ''
    if (!refusal) return
    await nextTick()
    const name = dialogBox.value?.querySelector<HTMLInputElement>('#customName')
    name?.focus()
    name?.select()
  }
)
watch([customName, selectedTemplate], () => {
  shownRefusal.value = ''
})

// Select template
const selectTemplate = (template: MashTemplate) => {
  selectedTemplate.value = template
  customName.value = template.name
}

// Use template
const useTemplate = () => {
  // No template is the "Start from Scratch" card -- a choice, and the one
  // selected when the chooser opens. It used to be answered with
  // alert('Please select a template') (#498).
  if (!selectedTemplate.value) {
    emit('start-from-scratch')
    return
  }

  if (props.pending) return

  // An empty name is sent as no name, and the server names the profile after
  // its template (#685). It used to be refused with an alert.
  emit('template-selected', selectedTemplate.value, customName.value.trim())
}

// A card is picked through the radio inside its label (#654); the ring
// shows which card the keyboard is on.
const cardClass =
  'cursor-pointer transition-all hover:shadow-md border-2 peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2'

// Get badge color for step count. Light pills in light mode; in dark mode a
// dark fill under pale text, 8:1 or more (#685, found by the #180 audit).
const getStepCountColor = (count: number) => {
  if (count <= 2)
    return 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-100'
  if (count <= 3)
    return 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-100'
  return 'bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-100'
}

onMounted(() => {
  fetchTemplates()
})
</script>

<template>
  <!--
    The shared dialog (#644): announced as a dialog, focus kept inside, Escape
    and the corner cross close it. A click on the page outside does not, as it
    never did. As wide as the overlay was (56rem, less a margin), and 90dvh
    at every width (#641), the phone sheet included.
  -->
  <Dialog :open="true" @update:open="onOpenChange">
    <DialogContent
      class="sm:max-w-[min(56rem,calc(100vw-2rem))] max-h-[90dvh] max-sm:!max-h-[90dvh] overflow-y-auto"
      @interact-outside="(event: Event) => event.preventDefault()"
      @open-auto-focus="onOpenAutoFocus"
      @close-auto-focus="returnFocus"
    >
      <DialogHeader>
        <DialogTitle>Choose Mash Profile Template</DialogTitle>
        <DialogDescription>
          Start with a pre-configured mash profile and customize it to your
          needs
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-6">
        <!-- Loading state -->
        <div v-if="loading" class="text-center py-8">
          <p class="text-muted-foreground">Loading templates...</p>
        </div>

        <!-- Error state -->
        <div v-else-if="error" class="text-center py-8">
          <p class="text-destructive">{{ error }}</p>
          <Button class="mt-4" variant="outline" @click="fetchTemplates"
            >Retry</Button
          >
        </div>

        <!--
          Templates list: one radio group (#654). The cards were clickable
          divs a keyboard could not reach. Each card is now a label around a
          native radio: the group is one Tab stop, the arrow keys move the
          choice, and a click anywhere on a card still picks it. Each option
          is named by its heading and described by its description, not read
          out whole with its stats and steps. Only the chosen radio is a Tab
          stop (#670): the focus trap wraps to the first tabbable element,
          which was "Start from Scratch", focused but not chosen.
        -->
        <div
          v-else
          role="radiogroup"
          aria-labelledby="mash-template-group"
          class="space-y-4"
        >
          <span id="mash-template-group" class="sr-only">Template</span>
          <!-- Skip template option -->
          <label class="block">
            <input
              type="radio"
              name="mash-template"
              class="peer sr-only"
              :checked="selectedTemplate === null"
              :tabindex="selectedTemplate === null ? 0 : -1"
              aria-labelledby="mash-template-scratch"
              aria-describedby="mash-template-scratch-description"
              @change="selectedTemplate = null"
            />
            <Card
              :class="[
                cardClass,
                selectedTemplate === null
                  ? 'border-primary'
                  : 'border-transparent',
              ]"
            >
              <CardContent class="pt-6">
                <div class="flex items-center justify-between">
                  <div>
                    <h4 id="mash-template-scratch" class="font-semibold text-lg">
                      Start from Scratch
                    </h4>
                    <p
                      id="mash-template-scratch-description"
                      class="text-sm text-muted-foreground mt-1"
                    >
                      Create a custom mash profile without using a template
                    </p>
                  </div>
                  <div v-if="selectedTemplate === null" class="text-primary">
                    <svg
                      class="w-6 h-6"
                      fill="currentColor"
                      viewBox="0 0 20 20"
                      aria-hidden="true"
                    >
                      <path
                        fill-rule="evenodd"
                        d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                        clip-rule="evenodd"
                      />
                    </svg>
                  </div>
                </div>
              </CardContent>
            </Card>
          </label>

          <!-- Template cards -->
          <label v-for="template in templates" :key="template.id" class="block">
            <input
              type="radio"
              name="mash-template"
              class="peer sr-only"
              :checked="selectedTemplate?.id === template.id"
              :tabindex="selectedTemplate?.id === template.id ? 0 : -1"
              :aria-labelledby="`mash-template-${template.id}`"
              :aria-describedby="`mash-template-${template.id}-description`"
              @change="selectTemplate(template)"
            />
            <Card
              :class="[
                cardClass,
                selectedTemplate?.id === template.id
                  ? 'border-primary'
                  : 'border-transparent',
              ]"
            >
              <CardContent class="pt-6">
                <div class="flex items-start justify-between">
                  <div class="flex-1">
                    <div class="flex items-center gap-2 mb-2">
                      <h4
                        :id="`mash-template-${template.id}`"
                        class="font-semibold text-lg"
                      >
                        {{ template.name }}
                      </h4>
                      <!-- Outline: the default variant turned the pill the
                           theme colour on hover, and it is not a button
                           (#709). -->
                      <Badge
                        variant="outline"
                        class="border-transparent"
                        :class="getStepCountColor(template.steps.length)"
                      >
                        {{ plural(template.steps.length, 'step') }}
                      </Badge>
                    </div>

                    <p
                      :id="`mash-template-${template.id}-description`"
                      class="text-sm text-muted-foreground mb-3"
                    >
                      {{ template.description }}
                    </p>

                    <!-- Template stats -->
                    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                      <div>
                        <span class="text-muted-foreground">Sparge:</span>
                        <span class="font-semibold ml-1"
                          >{{ template.sparge_temp }}°C</span
                        >
                      </div>
                      <div>
                        <span class="text-muted-foreground">pH:</span>
                        <span class="font-semibold ml-1">{{ template.ph }}</span>
                      </div>
                      <div>
                        <span class="text-muted-foreground">Grain Temp:</span>
                        <span class="font-semibold ml-1"
                          >{{ template.grain_temp }}°C</span
                        >
                      </div>
                      <div>
                        <span class="text-muted-foreground">Total Time:</span>
                        <span class="font-semibold ml-1">
                          {{
                            template.steps.reduce(
                              (sum, s) =>
                                sum + (s.step_time || 0) + (s.ramp_time || 0),
                              0
                            )
                          }}
                          min
                        </span>
                      </div>
                    </div>

                    <!-- Step preview -->
                    <div class="mt-3 space-y-1">
                      <p
                        class="text-xs font-semibold text-muted-foreground uppercase"
                      >
                        Steps:
                      </p>
                      <div class="space-y-1">
                        <div
                          v-for="(step, idx) in template.steps"
                          :key="idx"
                          class="text-xs flex items-center gap-2"
                        >
                          <span class="font-mono text-muted-foreground"
                            >{{ idx + 1 }}.</span
                          >
                          <span>{{ step.name }}</span>
                          <Badge variant="outline" class="text-xs px-1 py-0">{{
                            step.type
                          }}</Badge>
                          <span class="text-muted-foreground"
                            >{{ step.step_temp }}°C /
                            {{ step.step_time }}min</span
                          >
                        </div>
                      </div>
                    </div>
                  </div>

                  <!-- Selection indicator -->
                  <div
                    v-if="selectedTemplate?.id === template.id"
                    class="flex-shrink-0 ml-4 text-primary"
                  >
                    <svg
                      class="w-6 h-6"
                      fill="currentColor"
                      viewBox="0 0 20 20"
                      aria-hidden="true"
                    >
                      <path
                        fill-rule="evenodd"
                        d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                        clip-rule="evenodd"
                      />
                    </svg>
                  </div>
                </div>
              </CardContent>
            </Card>
          </label>
        </div>

        <!-- Custom name input (only shown when a template is selected) -->
        <div v-if="selectedTemplate" class="space-y-2 pt-4 border-t">
          <Label for="customName">Profile Name</Label>
          <Input
            id="customName"
            v-model="customName"
            :placeholder="selectedTemplate.name"
            :aria-invalid="shownRefusal ? true : undefined"
            :aria-describedby="shownRefusal ? 'mash-template-refusal' : undefined"
          />
          <p class="text-xs text-muted-foreground">
            Give your profile a unique name. Leave it empty to use the
            template's name.
          </p>
        </div>

        <p
          v-if="shownRefusal"
          id="mash-template-refusal"
          role="alert"
          class="text-sm text-destructive"
        >
          {{ shownRefusal }}
        </p>

        <!-- Actions -->
        <div class="flex justify-end gap-2 pt-4 border-t">
          <Button variant="outline" @click="$emit('close')">Cancel</Button>
          <Button :disabled="pending" @click="useTemplate">
            {{
              !selectedTemplate
                ? 'Continue'
                : pending
                  ? 'Creating...'
                  : 'Use Template'
            }}
          </Button>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
