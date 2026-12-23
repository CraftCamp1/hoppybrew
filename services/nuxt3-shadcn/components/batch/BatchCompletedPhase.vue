<template>
  <div class="space-y-6">
    <!--
      The results, when all is said and done (owner, 9 Dec 2026): the beer as
      brewed against the recipe, then what was recorded for this batch, by the
      one component that owns that (design note T7b2: extend
      `BatchMeasuredResults`, do not add a parallel summary card) -- the
      measured section with where the wort went, open, and the packaging
      record. These used to sit above every phase; this is now the one place
      they are all together (the packaged page that also showed the record
      is gone since 2.3.0).
    -->
    <BatchAsBrewed
      :as-brewed="batch?.as_brewed"
      :brew-losses="batch?.brew_losses"
      :finishing="batch?.finishing"
    />
    <BatchMeasuredResults :batch="batch" />
    <BatchMeasuredResults :batch="batch" section="packaging" />

    <!-- The tasting record ----------------------------------------------- -->
    <Card>
      <CardHeader>
        <CardTitle>Tasting</CardTitle>
        <CardDescription data-testid="taste-headline">
          {{ headline }}
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <!--
          The rating, large, because it is the one number this phase is about.
          Absent rather than 0 when there is none: a beer nobody has rated has
          not been rated 0 out of 100, and 8 of live's 10 tasting notes have a
          rating while 2 do not.
        -->
        <div
          v-if="batch?.taste_rating != null"
          class="rounded-lg border border-border bg-muted/30 p-4"
          data-testid="taste-rating-panel"
        >
          <p class="text-xs text-muted-foreground">Rating</p>
          <p class="text-3xl font-bold">
            {{ batch.taste_rating }}
            <span class="text-base font-normal text-muted-foreground">
              / 100
            </span>
          </p>
        </div>

        <!-- Only when there are some: the button below is how to add them. -->
        <div v-if="flavours.length" class="space-y-1.5">
          <p class="text-sm text-muted-foreground">Flavours</p>
          <FlavourChips :flavours="flavours" />
        </div>

        <div class="space-y-1">
          <p class="text-sm text-muted-foreground">Notes</p>
          <p
            v-if="batch?.taste_notes"
            class="whitespace-pre-line text-sm"
            data-testid="taste-notes-text"
          >
            {{ batch.taste_notes }}
          </p>
          <!-- Never a bare dash that reads like a value. -->
          <p v-else class="text-sm italic text-muted-foreground">
            not recorded
          </p>
        </div>

        <Button
          v-if="!readOnly"
          variant="outline"
          class="h-11 w-full sm:w-auto"
          data-testid="open-taste-sheet"
          @click="showTasteSheet = true"
        >
          <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
          {{ hasTastingRecord ? 'Edit tasting' : 'Add a tasting' }}
        </Button>
        <!--
          Editable on an archived batch too, on purpose. `archived` is terminal
          for the status machine -- nothing moves a batch out of it -- but that
          is not the same as the record being frozen. 28 of live's 34 batches
          are archived and 8 of the 10 with a tasting note are among them, so
          "I opened the last bottle of the 2021 IPA tonight" has to be
          writable years after the batch was put away.
        -->
      </CardContent>
    </Card>

    <!-- What it should have tasted of, folded: the results come first. -->
    <ExpectedFlavoursFold hint="From the recipe, next to what you tasted.">
      <BatchFlavourView :batch="batch" />
    </ExpectedFlavoursFold>

    <!-- Archiving --------------------------------------------------------- -->
    <!--
      Only on a batch that is actually complete. Viewing a phase is not being
      in it: the phase icons let any batch be looked at from any phase, so this
      card is reachable on an archived batch, where there is nothing left to
      do and an Archive button would be an invitation to press something that
      cannot work (design note point 5 of this task).
    -->
    <Card v-if="canArchive">
      <CardHeader>
        <CardTitle>Archive</CardTitle>
      </CardHeader>
      <CardContent class="space-y-3">
        <p class="text-sm text-muted-foreground">
          Archiving files the batch away. It stays readable, with its recipe,
          readings and this tasting record, but it leaves your active batches
          and cannot be moved back.
        </p>
        <Button
          variant="outline"
          class="h-11 w-full sm:w-auto"
          data-testid="open-archive-confirm"
          @click="showArchiveConfirm = true"
        >
          <Icon name="mdi:archive" class="mr-2 h-4 w-4" />
          Archive Batch
        </Button>
      </CardContent>
    </Card>

    <!--
      Already archived: say so, and say nothing that looks like a next step.
      This card used to offer "Archive Batch" on an archived batch, which
      routed through the status endpoint and came back 400 (`archived` is
      terminal and has no transitions at all).
    -->
    <Card v-else-if="isArchived">
      <CardHeader>
        <CardTitle>Archived</CardTitle>
      </CardHeader>
      <CardContent>
        <p class="text-sm text-muted-foreground" data-testid="archived-note">
          This batch is archived{{ archivedOn ? ` since ${archivedOn}` : '' }}.
          It is kept for the record and cannot be moved back.
        </p>
      </CardContent>
    </Card>

    <!-- The confirmation -------------------------------------------------- -->
    <!--
      A confirmation because this is terminal and because it had been wired up
      and used **zero times** in the app's life: the first person to press it
      will not know that it cannot be undone, and there is no way back through
      the UI once it is done.
    -->
    <AlertDialog
      :open="showArchiveConfirm"
      @update:open="onArchiveConfirmChange"
    >
      <AlertDialogContent
        class="w-full max-w-full h-auto rounded-none
               sm:max-w-md sm:rounded-lg"
      >
        <AlertDialogHeader>
          <AlertDialogTitle>Archive this batch?</AlertDialogTitle>
          <AlertDialogDescription data-testid="archive-dialog-text">
            <!--
              Names the batch, through the one helper the page header also
              uses. `batch_name` alone is not an identity: the Brewfather
              import called 31 of live's 34 batches "Batch", so this sentence
              used to read "Batch will be archived." -- which cannot tell one
              batch from another, in the one dialog whose whole reason to
              exist is making sure you archive the batch you meant.
            -->
            {{ identity || 'This batch' }} will be archived. It stays readable
            with everything you recorded, but it leaves your active batches and
            there is no way to bring it back.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter class="gap-2">
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="archive-cancel"
            @click="cancelArchive"
          >
            Keep it active
          </Button>
          <!--
            Destructive rather than primary. The footer stacks on a phone with
            the confirming button on top, so in the default blue it reads as
            "the thing to do" on the one action in this app that cannot be
            undone. Red says what it is.
          -->
          <Button
            type="button"
            variant="destructive"
            class="h-11 w-full sm:w-auto"
            :disabled="archiving"
            data-testid="archive-confirm"
            @click="confirmArchive"
          >
            {{ archiving ? 'Archiving...' : 'Archive batch' }}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>

    <BatchTasteSheet
      v-model:open="showTasteSheet"
      :batch="batch"
      @saved="$emit('taste-saved')"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The complete and archived phase card (T7d, design note sections 2.4 and 4.3).
 *
 * This was 37 lines: "Completed phase component - placeholder for now" above
 * an Archive button. So the end of a brew -- the tasting notes, the rating,
 * the final numbers, the whole reason for having tracked the batch -- was the
 * one thing the app never showed, on 30 of live's 34 batches, with ten of
 * the brewer's own tasting notes sitting unread in `brewfather_data` since April.
 *
 * What it deliberately does not do:
 *
 *  - **Derive anything itself.** The numbers come from `BatchMeasuredResults`,
 *    which T7b2 made the one owner of "what was recorded", and from
 *    `BatchAsBrewed`, which shows what the backend derived (`as_brewed`);
 *    this phase adds no second opinion about ABV or carbonation.
 *  - **Show a missing value as 0.** No rating means no rating panel, not a 0
 *    out of 100. No notes reads "not recorded".
 *  - **Invite work on a finished beer.** Archive appears only on a batch that
 *    is actually `complete`; an archived batch gets a sentence saying so.
 *  - **Archive on one tap.** It is terminal, and it had never been used.
 */
import { formatDate } from '@/lib/dates'
import { computed, defineAsyncComponent, ref } from 'vue'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import BatchAsBrewed from '@/components/batch/BatchAsBrewed.vue'
import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import ExpectedFlavoursFold from '@/components/flavour/ExpectedFlavoursFold.vue'
import FlavourChips from '@/components/flavour/FlavourChips.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { storedFlavourKeys } from '@/lib/flavours'
import { batchIdentity } from '@/composables/useBatchLabel'
import { phaseStartDate } from '@/composables/useBatchPhase'
import type { Batch, WorkflowHistoryEntry } from '@/composables/useBatches'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

// Fetched when the fold is opened.
const BatchFlavourView = defineAsyncComponent(() => import('@/components/batch/BatchFlavourView.vue'))

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun } = useBeverageNoun()

const props = withDefaults(
  defineProps<{
    batch: Batch
    /** The batch's status history, as the page already loads it. */
    history?: WorkflowHistoryEntry[]
    /** True while the parent's archive request is in flight. */
    archiving?: boolean
  }>(),
  { history: () => [], archiving: false }
)

const emit = defineEmits<{
  /** Confirmed: the parent performs the validated transition. */
  'archive-batch': []
  /** The tasting record was saved; the parent refetches the batch. */
  'taste-saved': []
  'update-batch': [data: Partial<Batch>]
}>()

const showTasteSheet = ref(false)
const showArchiveConfirm = ref(false)

const isArchived = computed(() => props.batch?.status === 'archived')
const canArchive = computed(() => props.batch?.status === 'complete')

/** How this batch is named in the confirmation. See `useBatchLabel`. */
const identity = computed(() => batchIdentity(props.batch))

const flavours = computed(() => storedFlavourKeys(props.batch?.taste_flavours))
/** A viewer reads the tasting; the API refuses their write anyway. */
const { readOnly } = useCurrentUser()

const hasTastingRecord = computed(
  () =>
    !!props.batch?.taste_notes ||
    props.batch?.taste_rating != null ||
    flavours.value.length > 0
)

/**
 * When this batch was archived, as a brewer reads it, or null.
 *
 * From `batch_workflow_history`, the only record of it -- there is no
 * `archived_at` column and this task deliberately does not add one: on live
 * there is no `-> archived` history row anywhere either, so all 28 archived
 * batches show the sentence without a date rather than a date nobody recorded.
 */
const archivedOn = computed<string | null>(() => {
  if (!isArchived.value) return null
  const started = phaseStartDate(props.batch, 'archived', props.history)
  if (!started) return null
  return formatDate(String(started).slice(0, 10), { empty: '' }) || null
})

/**
 * The card's one-line description.
 *
 * Past tense, and it says what is known rather than asserting a tasting that
 * may not exist. The packaged card's "is carbonating" was the same mistake in
 * the other direction: present tense on a batch archived in 2021.
 */
const headline = computed(() => {
  if (!hasTastingRecord.value) {
    return 'No tasting recorded yet. Write down what it tasted like while you remember.'
  }
  if (props.batch?.taste_rating != null && props.batch?.taste_notes) {
    return `What this ${noun.value} tasted like, and what you gave it.`
  }
  if (props.batch?.taste_rating != null) {
    return `What you gave this ${noun.value}.`
  }
  return `What this ${noun.value} tasted like.`
})

function onArchiveConfirmChange(value: boolean) {
  if (!value) cancelArchive()
}

/** Close the confirmation without writing anything. */
function cancelArchive() {
  showArchiveConfirm.value = false
}

/**
 * Confirmed.
 *
 * The dialog closes here rather than waiting for the parent, because the
 * parent's `handlePhaseChange` surfaces a refusal as a toast and refetches the
 * batch -- so a failed archive leaves the card as it was, with the batch still
 * `complete` and the button still there, which is the correct state to be in.
 */
function confirmArchive() {
  showArchiveConfirm.value = false
  emit('archive-batch')
}
</script>
