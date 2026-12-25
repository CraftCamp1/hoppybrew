<template>
  <!--
    Full screen and scrollable on a phone, a normal centred dialog from `sm`
    up: the class string the conditioning and packaging sheets use, not a new
    pattern. Nine boxes in three groups, so it scrolls on a phone; the
    action bar is sticky because a phone keyboard takes half the screen.
  -->
  <AlertDialog :open="open" @update:open="onOpenChange">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none pb-0
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>Brew-day volumes</AlertDialogTitle>
        <AlertDialogDescription>
          The volume at each step, in litres, as you measure it. Leave a box
          empty if you did not measure that step. Every loss that does not
          need it is still worked out, and the rest read "not recorded".
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-5 py-4">
        <template v-for="section in SECTIONS" :key="section.title">
        <p
          v-if="section.title"
          class="border-t pt-4 text-xs font-medium uppercase tracking-wide text-muted-foreground"
        >
          {{ section.title }}
        </p>
        <div v-for="field in section.fields" :key="field.key" class="space-y-2">
          <Label :for="`vol-${field.key}`">
            {{ field.label }}{{ field.unit === 'L' ? ' (L)' : '' }}
          </Label>
          <!--
            `type="text"` with a decimal keypad, not `type="number"`: a number
            input drops "23,5" on a browser whose locale writes a point, and a
            phone in most of Europe types a comma.
          -->
          <Input
            :id="`vol-${field.key}`"
            v-model="raw[field.key]"
            type="text"
            inputmode="decimal"
            enterkeyhint="next"
            autocomplete="off"
            class="h-11"
            :placeholder="field.unit === 'SG' ? 'e.g. 1.046' : 'not measured'"
            :aria-invalid="Boolean(errors[field.key])"
            :data-testid="`volume-${field.key}`"
          />
          <p
            v-if="errors[field.key]"
            class="text-xs text-destructive"
            :data-testid="`volume-error-${field.key}`"
          >
            {{ errors[field.key] }}
          </p>
          <p v-else class="text-xs text-muted-foreground">{{ field.hint }}</p>
          <!-- Where the spill happened: a native select, like the packaging
               sheet's, for the phone's own picker. -->
          <div v-if="field.key === 'spilled_volume_l'" class="space-y-1 pt-1">
            <Label for="vol-spilled-step" class="text-xs text-muted-foreground">Spilled at</Label>
            <select
              id="vol-spilled-step"
              v-model="spillStep"
              class="flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
              data-testid="volume-spilled_step"
            >
              <option v-for="step in SPILL_STEPS" :key="step.value" :value="step.value">
                {{ step.label }}
              </option>
            </select>
          </div>
        </div>
        </template>

        <p class="text-xs text-muted-foreground" data-testid="volume-packaged-note">
          The packaged volume
          <template v-if="packaged">({{ packaged }})</template>
          is recorded when you package the beer.
        </p>
      </div>

      <div
        class="sticky bottom-0 z-10 -mx-6 border-t border-border
               bg-background px-6 py-4 sm:-mb-6"
        data-testid="volumes-actions"
      >
        <p v-if="saveError" class="mb-3 text-sm text-destructive" data-testid="volumes-error">
          {{ saveError }}
        </p>
        <AlertDialogFooter class="gap-2">
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="volumes-cancel"
            @click="cancel"
          >
            Cancel
          </Button>
          <Button
            type="button"
            class="h-11 w-full sm:w-auto"
            :disabled="saving"
            data-testid="volumes-save"
            @click="save"
          >
            {{ saving ? 'Saving...' : 'Save volumes' }}
          </Button>
        </AlertDialogFooter>
      </div>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The brew-day volumes sheet (#457), opened from the "Where the wort went"
 * card on the batch page.
 *
 * A box that does not hold a volume is refused here, under the box, and
 * nothing is sent: the boxes are saved together, so a half-valid form would
 * otherwise be a half-saved one. The server holds the same bounds (more than
 * 0, at most 2000 L; a gravity from 0.98 to 1.25) and its sentence is shown
 * in the action bar if it still refuses.
 *
 * Three groups (#457, round 6): the four volumes of the chain; what was
 * measured inside the steps (a spill and where, what stayed in the kettle
 * and in the fermenter); and the two gravities.
 */
import { computed, reactive, ref, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
// Imported rather than auto-imported, like the other sheets, so the
// component mounts in vitest.
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import {
  BREW_DAY_FIELDS,
  EDITABLE_VOLUMES,
  GRAVITY_FIELDS,
  PART_VOLUMES,
  SPILL_STEPS,
  buildBrewDayPayload,
  formatLitres,
  toVolumeInput,
  type BatchVolumes,
  type BrewDayField,
  type BrewDayFieldKey,
  type BrewDayInputs,
  type SpillStep,
} from '@/composables/brewVolumes'
import { tx } from '@/lib/translate'

const props = defineProps<{
  open: boolean
  batch: BatchVolumes &
    Partial<Record<BrewDayFieldKey, number | null>> & {
      id?: number | string | null
      spilled_step?: SpillStep | null
    }
}>()

const byKey = (keys: BrewDayFieldKey[]): BrewDayField[] =>
  keys.map((k) => BREW_DAY_FIELDS.find((f) => f.key === k)!).filter(Boolean)

const SECTIONS: { title: string | null; fields: BrewDayField[] }[] = [
  { title: null, fields: byKey(EDITABLE_VOLUMES.map((f) => f.key)) },
  { title: tx('Inside the steps (optional)'), fields: byKey(PART_VOLUMES.map((f) => f.key)) },
  { title: tx('Gravities'), fields: byKey(GRAVITY_FIELDS.map((f) => f.key)) },
]

const emit = defineEmits<{
  'update:open': [value: boolean]
  saved: []
}>()

const { updateBrewVolumes } = useBatches()
const toast = useToast()

const raw = reactive<BrewDayInputs>(
  Object.fromEntries(BREW_DAY_FIELDS.map((f) => [f.key, ''])) as BrewDayInputs
)
const spillStep = ref<SpillStep>('mash')
const errors = ref<Partial<Record<BrewDayFieldKey, string>>>({})
const saving = ref(false)
const saveError = ref<string | null>(null)

const packaged = computed(() => formatLitres(props.batch?.packaged_volume_l))

function prefill() {
  for (const { key } of BREW_DAY_FIELDS) {
    raw[key] = toVolumeInput(props.batch?.[key])
  }
  spillStep.value = props.batch?.spilled_step ?? 'mash'
  errors.value = {}
  saveError.value = null
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) prefill()
  },
  { immediate: true }
)

function onOpenChange(value: boolean) {
  if (!value) cancel()
}

function cancel() {
  emit('update:open', false)
}

async function save() {
  if (saving.value) return
  const { payload, errors: found } = buildBrewDayPayload(raw, spillStep.value)
  errors.value = found
  saveError.value = null
  if (!payload) return

  saving.value = true
  const { data, error } = await updateBrewVolumes(String(props.batch?.id), payload)
  saving.value = false

  if (error.value) {
    saveError.value = error.value
    return
  }
  if (!data.value) return

  toast.success(tx('Volumes saved.'))
  emit('update:open', false)
  emit('saved')
}
</script>
