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
             grid-rows-[auto_1fr_auto] sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>{{ picking ? 'Pick flavours' : 'How was it?' }}</AlertDialogTitle>
        <AlertDialogDescription v-if="picking">
          Tick what you smell and taste. Search for a word, open a part of the
          list, or let a few questions help you.
        </AlertDialogDescription>
        <AlertDialogDescription v-else>
          What this {{ noun }} actually tasted like, and what you would give it out
          of 100. Leave anything empty if you would rather not say; an empty
          field reads "not recorded".
        </AlertDialogDescription>
      </AlertDialogHeader>

      <!--
        Picking flavours takes over the sheet instead of opening a second one
        on top of it: on a phone the sheet is the whole screen already. What
        is typed below stays as it is.
      -->
      <FlavourPicker v-if="picking" v-model="form.taste_flavours" class="py-4" />

      <div v-show="!picking" class="space-y-5 py-4">
        <div class="space-y-2" data-testid="taste-flavours">
          <p class="text-sm font-medium leading-none">Flavours</p>
          <FlavourChips
            v-if="form.taste_flavours.length"
            :flavours="form.taste_flavours"
            removable
            @remove="removeFlavour"
          />
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="pick-flavours"
            @click="setPicking(true)"
          >
            <Icon name="lucide:chart-pie" class="mr-2 h-4 w-4" aria-hidden="true" />
            {{ form.taste_flavours.length ? 'Change flavours' : 'Pick flavours' }}
          </Button>
        </div>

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
        ref="actions"
        class="sticky bottom-0 z-10 -mx-6 border-t border-border
               bg-background px-6 py-4 sm:-bottom-6 sm:-mb-6"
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
        <AlertDialogFooter v-if="picking">
          <Button
            type="button"
            class="h-11 w-full sm:w-auto"
            data-testid="flavours-done"
            @click="setPicking(false)"
          >
            Done{{ form.taste_flavours.length ? ` (${form.taste_flavours.length})` : '' }}
          </Button>
        </AlertDialogFooter>
        <AlertDialogFooter v-else class="gap-2">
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
 * The flavours, the notes and the rating, so the complete phase is an inline
 * card with this behind its edit action -- the split the design note asks for
 * for the small phases, and the reason this is not a second always-editable
 * form competing with `BatchCompletedPhase.vue`. The conditioning page's Setup
 * view opens the same sheet, for the beer that is tasted while it carbonates.
 *
 * The one thing here that is deliberate and easy to undo by accident: **a
 * rating box that is not a valid rating is sent as typed.** Converting it to
 * null, or clamping it to 1..100, would look like a save that quietly changed
 * what the brewer wrote. The server refuses it and its sentence is shown
 * above, which keeps one definition of a valid rating -- the schema's bound
 * and `ck_batches_taste_rating` -- rather than a third copy in here that can
 * disagree with both.
 */
import { nextTick, reactive, ref, watch } from 'vue'
import { Icon } from '#components'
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
import FlavourChips from '@/components/flavour/FlavourChips.vue'
import FlavourPicker from '@/components/flavour/FlavourPicker.vue'
import { storedFlavourKeys } from '@/lib/flavours'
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
  taste_flavours: [] as string[],
})

const raw = reactive({
  taste_rating: '',
})

/** The flavour picker is shown instead of the form. */
const picking = ref(false)
const actions = ref<HTMLElement | null>(null)

/** Switch, and start at the top: the picker is much longer than the form. */
async function setPicking(on: boolean) {
  picking.value = on
  await nextTick()
  const sheet = actions.value?.parentElement
  if (sheet) sheet.scrollTop = 0
}

function removeFlavour(key: string) {
  form.taste_flavours = form.taste_flavours.filter((other) => other !== key)
}

const saving = ref(false)
const saveError = ref<string | null>(null)

/** A stored number as a number box's value: "" for a column that is null. */
function toInput(value: unknown): string {
  return value === null || value === undefined ? '' : String(value)
}

function prefill() {
  const b: Partial<Batch> = props.batch ?? {}
  form.taste_notes = b.taste_notes ?? ''
  form.taste_flavours = storedFlavourKeys(b.taste_flavours)
  raw.taste_rating = toInput(b.taste_rating)
  picking.value = false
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
    taste_flavours: form.taste_flavours,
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
