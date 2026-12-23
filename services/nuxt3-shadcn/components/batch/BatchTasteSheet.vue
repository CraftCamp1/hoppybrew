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
        <AlertDialogTitle>{{ picking ? 'Pick flavours' : tasting ? 'Edit tasting' : 'How was it?' }}</AlertDialogTitle>
        <AlertDialogDescription v-if="picking">
          Tick what you smell and taste. Search for a word, open a part of the
          list, or let a few questions help you.
        </AlertDialogDescription>
        <AlertDialogDescription v-else>
          What the {{ noun }} was like on this day. Fill in what you want and
          leave the rest empty.
        </AlertDialogDescription>
      </AlertDialogHeader>

      <!--
        Picking flavours takes over the sheet instead of opening a second one
        on top of it: on a phone the sheet is the whole screen already. What
        is typed below stays as it is.
      -->
      <FlavourPicker v-if="picking" v-model="form.flavours" class="py-4" />

      <div v-show="!picking" class="space-y-5 py-4">
        <div class="space-y-2" data-testid="taste-flavours">
          <p class="text-sm font-medium leading-none">Flavours</p>
          <ul v-if="form.flavours.length" class="divide-y divide-border" aria-label="Flavours">
            <li
              v-for="tasted in form.flavours"
              :key="tasted.key"
              class="flex flex-wrap items-center gap-x-1 gap-y-1 py-1.5"
              :data-testid="`tasted-${tasted.key}`"
            >
              <span class="min-w-0 flex-1 basis-24 text-sm">{{ flavourName(tasted.key) }}</span>
              <FlavourStrength :tasted="tasted" @change="setStrength(tasted.key, $event)" />
              <button
                type="button"
                class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-11 pointer-coarse:w-11"
                :aria-label="`Remove ${flavourName(tasted.key)}`"
                @click="removeFlavour(tasted.key)"
              >
                <Icon name="lucide:x" class="h-4 w-4" aria-hidden="true" />
              </button>
            </li>
          </ul>
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="pick-flavours"
            @click="setPicking(true)"
          >
            <Icon name="lucide:chart-pie" class="mr-2 h-4 w-4" aria-hidden="true" />
            {{ form.flavours.length ? 'Change flavours' : 'Pick flavours' }}
          </Button>
        </div>

        <div class="space-y-2">
          <Label for="taste-notes">Notes</Label>
          <Textarea
            id="taste-notes"
            v-model="form.notes"
            rows="5"
            placeholder="Aroma, flavour, carbonation, what you would change"
            data-testid="taste-notes"
          />
        </div>

        <div class="space-y-2">
          <Label for="taste-rating">Rating out of 100</Label>
          <Input
            id="taste-rating"
            v-model="form.rating"
            type="number"
            inputmode="numeric"
            step="1"
            min="1"
            max="100"
            class="h-11 sm:w-48"
            placeholder="e.g. 81"
            data-testid="taste-rating"
          />
          <!--
            Said out loud, because 0 looks like a legal answer and it is the
            one value this refuses.
          -->
          <p class="text-xs text-muted-foreground">
            A whole number from 1 to 100. Leave it empty if you do not want to
            rate it.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="taste-date">Date</Label>
          <Input
            id="taste-date"
            v-model="form.day"
            type="date"
            :max="today"
            class="h-11 sm:w-48"
            data-testid="taste-date"
          />
          <p v-if="!form.day" class="text-xs text-muted-foreground" data-testid="taste-date-unknown">
            Date unknown. Pick the day if you remember it.
          </p>
        </div>

        <Button
          v-if="tasting && !confirming"
          type="button"
          variant="ghost"
          class="h-11 w-full text-destructive hover:text-destructive sm:w-auto"
          data-testid="taste-delete"
          @click="confirming = true"
        >
          <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" aria-hidden="true" />
          Delete this tasting
        </Button>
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
          role="alert"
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
            Done{{ form.flavours.length ? ` (${form.flavours.length})` : '' }}
          </Button>
        </AlertDialogFooter>
        <!-- Asked in the bar: a dialog on top of this one is too much on a phone. -->
        <template v-else-if="confirming">
          <p class="mb-3 text-sm" role="alert">Delete this tasting? You cannot get it back.</p>
          <AlertDialogFooter class="gap-2">
            <Button
              type="button"
              variant="outline"
              class="h-11 w-full sm:w-auto"
              data-testid="taste-keep"
              @click="confirming = false"
            >
              Keep it
            </Button>
            <Button
              type="button"
              variant="destructive"
              class="h-11 w-full sm:w-auto"
              :disabled="saving"
              data-testid="taste-delete-confirm"
              @click="finish('Tasting deleted.', () => remove(tasting!.id))"
            >
              Delete
            </Button>
          </AlertDialogFooter>
        </template>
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
            @click="finish('Tasting saved.', () => save(payload(), tasting?.id ?? null))"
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
 * One tasting of a batch: a new one, or one to edit or delete.
 *
 * Opened from the list of tastings (`BatchTastings.vue`), on the conditioning
 * page's Setup view and on the finished batch.
 *
 * The one thing here that is deliberate and easy to undo by accident: **a
 * rating box that is not a valid rating is sent as typed.** Converting it to
 * null, or clamping it to 1..100, would look like a save that quietly changed
 * what the brewer wrote. The server refuses it and its sentence is shown
 * above, which keeps one definition of a valid rating.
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
import FlavourPicker from '@/components/flavour/FlavourPicker.vue'
import FlavourStrength from '@/components/flavour/FlavourStrength.vue'
import { calendarDay } from '@/composables/calendarDay'
// Imported rather than left to Nuxt's auto-import, matching its sibling
// sheets: it keeps the component mountable in vitest, where there is no
// auto-import transform.
import { useBatchTastings } from '@/composables/useBatchTastings'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { useToast } from '@/composables/useToast'
import { flavourName } from '@/lib/flavours'
import type { FlavourStrength as Strength, TastedFlavour } from '@/lib/flavours/tasted'
import { tastedAt, type Tasting, type TastingPayload } from '@/lib/tastings'

// What the batch on screen makes, for the sentences above: "beer", "cider".
const { noun } = useBeverageNoun()

const props = defineProps<{
  open: boolean
  batchId: number | string
  /** The tasting to edit; null adds one. */
  tasting: Tasting | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  /** Saved or deleted. */
  saved: []
}>()

const { save, remove } = useBatchTastings(() => props.batchId)
const toast = useToast()

/** The boxes as they are: text, also for the number and the day. */
const form = reactive({
  day: '',
  flavours: [] as TastedFlavour[],
  notes: '',
  rating: '' as string | number,
})

const today = ref('')
/** The flavour picker is shown instead of the form. */
const picking = ref(false)
/** Delete was pressed; the bar asks if that was meant. */
const confirming = ref(false)
const saving = ref(false)
const saveError = ref<string | null>(null)
const actions = ref<HTMLElement | null>(null)

/** Switch, and start at the top: the picker is much longer than the form. */
async function setPicking(on: boolean) {
  picking.value = on
  await nextTick()
  const sheet = actions.value?.parentElement
  if (sheet) sheet.scrollTop = 0
}

function removeFlavour(key: string) {
  form.flavours = form.flavours.filter((tasted) => tasted.key !== key)
}

function setStrength(key: string, strength: Strength | null) {
  form.flavours = form.flavours.map((tasted) => (tasted.key === key ? { key, strength } : tasted))
}

function prefill() {
  const { tasting } = props
  today.value = calendarDay(new Date()) ?? ''
  // A new tasting is today's; an old one without a date stays without.
  form.day = tasting ? calendarDay(tasting.tasted_at) ?? '' : today.value
  form.flavours = [...(tasting?.flavours ?? [])]
  form.notes = tasting?.notes ?? ''
  form.rating = tasting?.rating ?? ''
  picking.value = false
  confirming.value = false
  saveError.value = null
}

// What was wrong is being put right.
watch(form, () => (saveError.value = null))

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
 * What is sent. An empty box is null. A rating that is no number goes as it
 * was typed, and a 0 as a 0, so the server refuses it and says why.
 */
function payload(): TastingPayload {
  const typed = String(form.rating ?? '').trim()
  const rating = Number(typed)
  return {
    tasted_at: tastedAt(form.day, props.tasting?.tasted_at),
    rating: typed === '' ? null : Number.isFinite(rating) ? rating : typed,
    notes: form.notes.trim() || null,
    flavours: form.flavours,
  }
}

/** Save or delete; on a refusal the sheet stays open with everything in it. */
async function finish(done: string, write: () => Promise<string | null>) {
  if (saving.value) return
  saving.value = true
  saveError.value = await write()
  saving.value = false
  if (saveError.value) return
  toast.success(done)
  emit('update:open', false)
  emit('saved')
}
</script>
