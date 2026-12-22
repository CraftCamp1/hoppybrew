<template>
  <!--
    Full screen and scrollable on a phone, a normal centred dialog from `sm`
    up. The class string is the one the device settings established in
    `pages/settings.vue` (#303), T7b2 reused for the packaging sheet and T7c
    for conditioning; this is the fourth user of it, not a fourth pattern.
  -->
  <AlertDialog :open="open" @update:open="onOpenChange">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none pb-0
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>How was it?</AlertDialogTitle>
        <AlertDialogDescription>
          What this {{ noun }} actually tasted like, and what you would give it out
          of 100. Leave either empty if you would rather not say; an empty
          field reads "not recorded".
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-5 py-4">
        <div class="space-y-2">
          <Label for="taste-notes">Tasting notes</Label>
          <Textarea
            id="taste-notes"
            v-model="form.taste_notes"
            rows="6"
            placeholder="Aroma, flavour, carbonation, what you would change"
            data-testid="taste-notes"
          />
        </div>

        <div class="space-y-2">
          <Label for="taste-rating">Rating out of 100</Label>
          <Input
            id="taste-rating"
            v-model="raw.taste_rating"
            type="number"
            inputmode="numeric"
            step="1"
            min="1"
            max="100"
            class="h-11"
            placeholder="e.g. 81"
            data-testid="taste-rating"
          />
          <!--
            Said out loud, because 0 looks like a legal answer on a 0-100
            scale and it is the one value this refuses. Better here than as a
            422 the brewer has to interpret.
          -->
          <p class="text-xs text-muted-foreground">
            A whole number from 1 to 100. Leave it empty rather than giving it
            a 0, which HoppyBrew reads as a rating nobody gave.
          </p>
        </div>
      </div>

      <!--
        Cancel and Save, reachable at any scroll position. Same construction as
        the packaging and conditioning sheets, including the `pb-0` /
        `sm:-mb-6` pairing that stops a sliver of the form showing under the
        bar on a full-screen sheet.
      -->
      <div
        class="sticky bottom-0 z-10 -mx-6 border-t border-border
               bg-background px-6 py-4 sm:-mb-6"
        data-testid="taste-actions"
      >
        <!--
          The server's sentence, in the bar rather than at the foot of the
          form, so a refused save is on screen where the person who pressed
          Save is looking (the review correction to T7b2).
        -->
        <p
          v-if="saveError"
          class="mb-3 text-sm text-destructive"
          data-testid="taste-error"
        >
          {{ saveError }}
        </p>
        <AlertDialogFooter class="gap-2">
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="taste-cancel"
            @click="cancel"
          >
            Cancel
          </Button>
          <Button
            type="button"
            class="h-11 w-full sm:w-auto"
            :disabled="saving"
            data-testid="taste-save"
            @click="save"
          >
            {{ saving ? 'Saving...' : 'Save tasting' }}
          </Button>
        </AlertDialogFooter>
      </div>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The tasting edit sheet (T7d, design note sections 2.4 and 5).
 *
 * Two inputs, so the complete phase is an inline card with this behind its
 * edit action -- the split the design note asks for for the small phases, and
 * the reason this is not a second always-editable form competing with
 * `BatchCompletedPhase.vue`.
 *
 * The one thing here that is deliberate and easy to undo by accident: **a
 * rating box that is not a valid rating is sent as typed.** Converting it to
 * null, or clamping it to 1..100, would look like a save that quietly changed
 * what the brewer wrote. The server refuses it and its sentence is shown
 * above, which keeps one definition of a valid rating -- the schema's bound
 * and `ck_batches_taste_rating` -- rather than a third copy in here that can
 * disagree with both.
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
// Imported rather than left to Nuxt's auto-import, matching its sibling
// sheets: it keeps the component mountable in vitest, where there is no
// auto-import transform.
import { useBatches } from '@/composables/useBatches'
import type { Batch } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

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

const { updateTaste } = useBatches()
const toast = useToast()

/**
 * Two halves of the same form, as in the sibling sheets.
 *
 * `form` holds what is already the right type; `raw` holds the number box as
 * the string the input gives, because `v-model.number` on an emptied box
 * yields NaN and NaN cannot be told apart from "he cleared it".
 */
const form = reactive({
  taste_notes: '',
})

const raw = reactive({
  taste_rating: '',
})

const saving = ref(false)
const saveError = ref<string | null>(null)

/** A stored number as a number box's value: "" for a column that is null. */
function toInput(value: unknown): string {
  return value === null || value === undefined ? '' : String(value)
}

function prefill() {
  const b: Partial<Batch> = props.batch ?? {}
  form.taste_notes = b.taste_notes ?? ''
  raw.taste_rating = toInput(b.taste_rating)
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
 * The rating as it should go to the server.
 *
 * An empty box is null -- he cleared it, and null is how "unrated" is stored.
 * Anything else goes as a number when it parses to a finite one and **as the
 * string he typed** when it does not, so the refusal names the field rather
 * than the value vanishing. A 0 therefore reaches the server as 0 and comes
 * back as a 422: it is a value the brewer entered, and silently treating it as
 * "unrated" here would be a guess about what he meant.
 */
function ratingPayload(): number | string | null {
  const typed = String(raw.taste_rating ?? '').trim()
  if (typed === '') return null
  const n = Number(typed)
  return Number.isFinite(n) ? n : typed
}

async function save() {
  if (saving.value) return
  saving.value = true
  saveError.value = null

  const { data, error } = await updateTaste(String(props.batch?.id), {
    taste_notes: form.taste_notes.trim() || null,
    taste_rating: ratingPayload(),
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

  toast.success('Tasting saved.')
  emit('update:open', false)
  emit('saved')
}
</script>
