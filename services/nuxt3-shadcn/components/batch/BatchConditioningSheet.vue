<template>
  <!--
    Full screen and scrollable on a phone, a normal centred dialog from `sm`
    up. The class string is the one the device settings established in
    `pages/settings.vue` (#303) and T7b2 reused for the packaging sheet; this
    is the third user of it, not a third pattern.

    Three inputs rather than the packaging sheet's dozen, so this one fits a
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
          How this {{ noun }} is kept while it conditions in the keg or the bottle.
          Leave anything you have not measured empty. An empty field reads
          "not recorded".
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
            Conditioning starts on the day you keg or bottle the {{ noun }}, and
            HoppyBrew fills this in from the packaging date. Change it if the
            {{ noun }} really went in on another day.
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
          <Label for="cond-notes">Notes</Label>
          <Textarea
            id="cond-notes"
            v-model="form.conditioning_notes"
            rows="4"
            placeholder="Where the kegs or bottles are kept, how it tastes"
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
 * Since 2.3.0 conditioning is what happens in the keg or the bottle, after
 * packaging, so the planned packaging date is no longer asked for here (the
 * column stays: the calendar reads it, and the schedule's Kegging Day task is
 * where a plan lives). For a kegged beer the temperature is the keg
 * temperature, which the carbonation guide edits too; the server keeps the
 * packaging record's `carb_temp_c` in step.
 *
 * One thing here is deliberate and easy to undo by accident: **a temperature
 * box that is not a number is sent as typed.** Converting it to null here
 * would look like a save that quietly cleared the field. The server refuses
 * it and its sentence is shown above, which keeps one definition of a valid
 * temperature rather than two that can disagree.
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
import type { Batch } from '@/composables/useBatches'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { tx } from '@/lib/translate'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun } = useBeverageNoun()

const props = defineProps<{
  open: boolean
  batch: Batch
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  /** Saved; the parent refetches the batch. */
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

function prefill() {
  const b: Partial<Batch> = props.batch ?? {}
  form.conditioning_start_date = toDateInput(b.conditioning_start_date)
  form.conditioning_notes = b.conditioning_notes ?? ''
  raw.conditioning_temp_c = toInput(b.conditioning_temp_c)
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

  toast.success(tx('Conditioning saved.'))
  emit('update:open', false)
  emit('saved')
}
</script>
