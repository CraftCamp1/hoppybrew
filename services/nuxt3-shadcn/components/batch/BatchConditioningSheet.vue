<template>
  <!--
    Full screen and scrollable on a phone, a normal centred dialog from `sm`
    up. The class string is the one the device settings established in
    `pages/settings.vue` (#303) and T7b2 reused for the packaging sheet; this
    is the third user of it, not a third pattern.

    Four inputs rather than the packaging sheet's dozen, so this one fits a
    390x844 viewport without scrolling -- but the action bar is sticky all the
    same, because the notes box grows and the native date picker does not care
    how tall the form was when it was designed.
  -->
  <AlertDialog :open="open" @update:open="onOpenChange">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none pb-0
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>Conditioning</AlertDialogTitle>
        <!--
          No "--" in copy a brewer reads: it wraps as a stray "- -" at
          390x844, which is what this sentence did on the first preview run.
        -->
        <AlertDialogDescription>
          What this beer is doing while it conditions. Leave anything you have
          not decided or not measured empty. An empty field reads "not
          recorded", and the calendar only shows a date you actually entered.
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-5 py-4">
        <div class="space-y-2">
          <Label for="cond-start">Conditioning started</Label>
          <Input
            id="cond-start"
            v-model="form.conditioning_start_date"
            type="date"
            class="h-11"
            data-testid="conditioning-start-date"
          />
          <p class="text-xs text-muted-foreground">
            HoppyBrew fills this in on the day you move the batch into
            conditioning. Change it if the beer really went in on another day.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="cond-temp">Conditioning temperature (C)</Label>
          <Input
            id="cond-temp"
            v-model="raw.conditioning_temp_c"
            type="number"
            inputmode="decimal"
            step="0.5"
            class="h-11"
            placeholder="e.g. 2"
            data-testid="conditioning-temp"
          />
        </div>

        <div class="space-y-2">
          <Label for="cond-planned">Planned packaging date</Label>
          <Input
            id="cond-planned"
            v-model="form.planned_packaging_date"
            type="date"
            class="h-11"
            data-testid="conditioning-planned-date"
            @update:model-value="plannedTouched = true"
          />
          <p class="text-xs text-muted-foreground">
            When you expect to keg or bottle it. This is what the calendar
            shows as "Package / Keg" until you actually package the batch, and
            it keeps the Kegging Day task on your schedule in step.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="cond-notes">Notes</Label>
          <Textarea
            id="cond-notes"
            v-model="form.conditioning_notes"
            rows="4"
            placeholder="Finings, dry hop, how it tastes out of the fermenter"
            data-testid="conditioning-notes"
          />
          <!--
            The design note's reason there is no fining field: one user, one
            fining agent, and nothing in the data suggesting it is tracked. So
            it goes here, where it costs nothing and needs no schema (2.1).
          -->
          <p class="text-xs text-muted-foreground">
            Finings go here too: what you used and when, rather than in a
            field of their own.
          </p>
        </div>
      </div>

      <!--
        Cancel and Save, reachable at any scroll position. Same construction as
        the packaging sheet, including the `pb-0` / `sm:-mb-6` pairing that
        stops a sliver of the form showing under the bar on a full-screen
        sheet; the comment on `BatchPackagingSheet.vue` has the long version.
      -->
      <div
        class="sticky bottom-0 z-10 -mx-6 border-t border-border
               bg-background px-6 py-4 sm:-mb-6"
        data-testid="conditioning-actions"
      >
        <!--
          The server's sentence, in the bar rather than at the foot of the
          form, so a refused save is on screen where the person who pressed
          Save is looking (the review correction to T7b2).
        -->
        <p
          v-if="saveError"
          class="mb-3 text-sm text-destructive"
          data-testid="conditioning-error"
        >
          {{ saveError }}
        </p>
        <AlertDialogFooter class="gap-2">
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="conditioning-cancel"
            @click="cancel"
          >
            Cancel
          </Button>
          <Button
            type="button"
            class="h-11 w-full sm:w-auto"
            :disabled="saving"
            data-testid="conditioning-save"
            @click="save"
          >
            {{ saving ? 'Saving...' : 'Save conditioning' }}
          </Button>
        </AlertDialogFooter>
      </div>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The conditioning edit sheet (T7c, design note sections 2.1 and 5).
 *
 * Conditioning is small enough to be an inline card on the phase page, so the
 * card shows the record and this sheet is what its edit action opens -- the
 * split the design note asks for, and the reason this is not a second
 * always-editable form competing with `BatchConditioningPhase.vue`.
 *
 * Two things here are deliberate and easy to undo by accident:
 *
 *  1. **The planned packaging date is seeded from the `keg_day` task when the
 *     column is empty.** The column is authoritative and saving upserts the
 *     task to match, so a blank box on a batch that already has a Kegging Day
 *     task -- live's batches 3 and 34 both do -- would clear that task's date
 *     the first time anything else on this form was saved. Seeding it instead
 *     migrates the existing plan into the column.
 *
 *  2. **A temperature box that is not a number is sent as typed.** Converting
 *     it to null here would look like a save that quietly cleared the field.
 *     The server refuses it and its sentence is shown above, which keeps one
 *     definition of a valid temperature rather than two that can disagree.
 */
import { reactive, ref, watch } from 'vue'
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
import { Textarea } from '@/components/ui/textarea'
// Imported rather than left to Nuxt's auto-import, matching the packaging
// sheet: it keeps the component mountable in vitest, where there is no
// auto-import transform.
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import type { Batch, BatchTask } from '@/composables/useBatches'

const props = defineProps<{
  open: boolean
  batch: Batch
  /** The batch's tasks, for the `keg_day` seeding above. */
  tasks?: BatchTask[]
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  /** Saved; the parent refetches the batch *and* its tasks. */
  saved: []
}>()

const { updateConditioning } = useBatches()
const toast = useToast()

/**
 * Two halves of the same form, as in the packaging sheet.
 *
 * `form` holds what is already the right type; `raw` holds the number box as
 * the string the input gives, because `v-model.number` on an emptied box
 * yields NaN and NaN cannot be told apart from "he cleared it".
 */
const form = reactive({
  conditioning_start_date: '',
  planned_packaging_date: '',
  conditioning_notes: '',
})

const raw = reactive({
  conditioning_temp_c: '',
})

const saving = ref(false)
const saveError = ref<string | null>(null)

/** A date column as the `type="date"` input wants it. */
function toDateInput(value: unknown): string {
  return value ? String(value).slice(0, 10) : ''
}

/** A stored number as a number box's value: "" for a column that is null. */
function toInput(value: unknown): string {
  return value === null || value === undefined ? '' : String(value)
}

/** The scheduled date of the batch's `keg_day` milestone, or ''. */
function kegDayDate(): string {
  const task = (props.tasks ?? []).find(
    (t) => t.is_milestone && t.milestone_type === 'keg_day'
  )
  return toDateInput(task?.scheduled_date)
}

/**
 * Whether the brewer has touched the planned-date box himself.
 *
 * Until he has, it follows the seed. Once he has, it is his -- including when
 * he has deliberately *cleared* it to drop the plan, which is why this is a
 * flag and not an `if (empty)` test. Same shape as `readyDateTouched` in the
 * packaging sheet.
 */
const plannedTouched = ref(false)

function prefill() {
  const b: Partial<Batch> = props.batch ?? {}
  form.conditioning_start_date = toDateInput(b.conditioning_start_date)
  // The column first; the existing task only when there is no column value.
  form.planned_packaging_date =
    toDateInput(b.planned_packaging_date) || kegDayDate()
  form.conditioning_notes = b.conditioning_notes ?? ''
  raw.conditioning_temp_c = toInput(b.conditioning_temp_c)
  plannedTouched.value = false
  saveError.value = null
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) prefill()
  },
  { immediate: true }
)

/**
 * Re-seed if the tasks arrive after the sheet is already open (a
 * non-blocking review point).
 *
 * The seed runs on open, and the batch page loads its tasks alongside the
 * batch -- so in practice they are there first. But if the sheet were opened
 * in the gap, the box would be blank, and saving would send
 * `planned_packaging_date: null` and clear a `keg_day` date the brewer had
 * set months ago. That is precisely the loss the seeding exists to prevent,
 * so it should not depend on a race being won.
 *
 * Guarded twice: only while the column itself is empty (otherwise the column
 * wins, as everywhere else), and only while he has not touched the box.
 */
watch(
  () => props.tasks,
  () => {
    if (!props.open || plannedTouched.value) return
    if (props.batch?.planned_packaging_date) return
    form.planned_packaging_date = kegDayDate()
  },
  { deep: true }
)

function onOpenChange(value: boolean) {
  if (!value) cancel()
}

/** Close without writing anything. */
function cancel() {
  emit('update:open', false)
}

/**
 * The temperature as it should go to the server.
 *
 * An empty box is null -- he cleared it, and null is how "not recorded" is
 * stored. Anything else goes as a number when it parses and **as the string he
 * typed** when it does not, so the refusal names the field rather than the
 * value vanishing.
 */
function temperaturePayload(): number | string | null {
  const typed = String(raw.conditioning_temp_c ?? '').trim()
  if (typed === '') return null
  const n = Number(typed)
  return Number.isFinite(n) ? n : typed
}

async function save() {
  if (saving.value) return
  saving.value = true
  saveError.value = null

  const { data, error } = await updateConditioning(String(props.batch?.id), {
    conditioning_start_date: form.conditioning_start_date || null,
    conditioning_temp_c: temperaturePayload(),
    planned_packaging_date: form.planned_packaging_date || null,
    conditioning_notes: form.conditioning_notes.trim() || null,
  })

  saving.value = false

  if (error.value) {
    // The sheet stays open with everything still typed in, and the server's
    // own sentence is shown -- already unwrapped from FastAPI's `detail` array
    // and prefixed with the field it is about by `errorMessageFrom`.
    saveError.value = error.value
    return
  }
  if (!data.value) return

  toast.success('Conditioning saved.')
  emit('update:open', false)
  emit('saved')
}
</script>
