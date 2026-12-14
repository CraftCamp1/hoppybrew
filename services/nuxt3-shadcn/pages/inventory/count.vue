<script setup lang="ts">
/**
 * Stock count (stock-take).
 *
 * Made for a phone held in one hand at the shelves: go down the list, type
 * what is really there, review what will change, save the lot in one request.
 *
 *   - A row that was not touched is not changed.
 *   - The count in progress is kept in localStorage after every keystroke, so
 *     a reload, a locked phone or a closed tab loses nothing; on return the
 *     page offers to continue or discard it.
 *   - The count is in each item's own unit. There is no unit conversion.
 *
 * The rules (what counts as a number, what a row would change, the draft, the
 * request body) are in `composables/stockCount.ts`. Split up for #66: the
 * count and its draft are `useStockCount`, the review and save
 * `useStockCountSteps`, Add an item `useStockCountAddItem`, moving between
 * boxes `useStockCountFocus`; the pieces of the screen are in
 * components/inventory/count/.
 */
import type { ComponentPublicInstance } from 'vue'
import { useStockCount } from '@/composables/useStockCount'
import { useStockCountSteps } from '@/composables/useStockCountSteps'
import { useStockCountAddItem } from '@/composables/useStockCountAddItem'
import { useStockCountFocus } from '@/composables/useStockCountFocus'
import { stockCountDraftWhen } from '@/composables/stockCountView'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import StockCountResumeCard from '@/components/inventory/count/StockCountResumeCard.vue'
import StockCountNotices from '@/components/inventory/count/StockCountNotices.vue'
import StockCountFilterBar from '@/components/inventory/count/StockCountFilterBar.vue'
import StockCountEmpty from '@/components/inventory/count/StockCountEmpty.vue'
import StockCountRow from '@/components/inventory/count/StockCountRow.vue'
import StockCountSaveBar from '@/components/inventory/count/StockCountSaveBar.vue'
import StockCountReview from '@/components/inventory/count/StockCountReview.vue'
import StockCountDone from '@/components/inventory/count/StockCountDone.vue'
import StockCountAddItemDialog from '@/components/inventory/count/StockCountAddItemDialog.vue'

definePageMeta({
  layout: 'default',
})

type ToastApi = {
  success: (message: string) => void
  error: (message: string) => void
}
const toast = useNuxtApp().$toast as ToastApi | undefined
const ledger = useInventoryLedger()
const { user, load: loadUser } = useCurrentUser()

// A viewer can read the list but the API refuses the save (403). Said up
// front rather than after fifty items have been counted.
const readOnly = computed(() => user.value?.role === 'viewer')

const count = useStockCount(ledger)
const {
  items,
  loading,
  loadError,
  note,
  pendingDraft,
  droppedFromDraft,
  draftStored,
  hasEntries,
  pendingDraftCount,
  continueDraft,
  discardDraft,
  search,
  category,
  onlyUncounted,
  progress,
  progressLabel,
  progressPercent,
  categoryOptions,
  visibleRows,
  groups,
  changedRows,
  firstInvalid,
  setCount,
  noneLeft,
  sameAsApp,
  clearRow,
} = count

const pendingDraftWhen = computed(() => stockCountDraftWhen(pendingDraft.value?.updatedAt))

// The sticky bars' elements, so a focused count box can be kept clear of them.
const filterBar = ref<ComponentPublicInstance | null>(null)
const saveBar = ref<ComponentPublicInstance | null>(null)
const { focusNextCount, keepClearOfBars, scrollToRow, toTop } = useStockCountFocus(
  computed(() => (filterBar.value?.$el as HTMLElement | undefined) ?? null),
  computed(() => (saveBar.value?.$el as HTMLElement | undefined) ?? null)
)

const {
  step,
  countDate,
  saving,
  saveError,
  result,
  notCounted,
  adjustedLines,
  showFirstInvalid,
  startOver,
  review,
  backToCounting,
  save,
  refreshAfterError,
  countAgain,
} = useStockCountSteps({ ledger, count, readOnly, scrollToRow, toTop, confirm: (message) => confirm(message) })

const { showAddItem, addingItem, addItemError, newItem, unitChosen, openAddItem, addItem } = useStockCountAddItem({
  ledger,
  count,
  toast,
  scrollToRow,
})

onMounted(async () => {
  loadUser()
  await count.start()
})
</script>

<template>
  <div class="mx-auto w-full max-w-3xl pb-6" data-testid="stock-count-page">
    <!-- Header -->
    <header class="space-y-2 py-2">
      <NuxtLink to="/inventory/manage" class="-ml-2 inline-flex min-h-11 items-center gap-2 rounded-md px-2 text-sm text-muted-foreground hover:text-foreground" data-testid="count-back">
        <Icon name="lucide:arrow-left" class="h-4 w-4" />
        Inventory
      </NuxtLink>
      <h1 class="flex items-center gap-2 text-2xl font-bold tracking-tight">
        <Icon name="lucide:clipboard-check" class="h-7 w-7 shrink-0 text-primary" />
        Count stock
      </h1>
      <p v-if="step === 'count'" class="text-sm text-muted-foreground">Type what is really on the shelf. Items you do not touch stay as they are.</p>
    </header>

    <!-- Loading -->
    <div v-if="loading" class="flex items-center justify-center py-12" data-testid="count-loading">
      <Icon name="lucide:loader-circle" class="h-8 w-8 animate-spin text-primary" />
    </div>

    <!-- Could not load -->
    <Alert v-else-if="loadError && items.length === 0" variant="destructive">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" />
      <AlertTitle>The stock list could not be loaded</AlertTitle>
      <AlertDescription>{{ loadError }}</AlertDescription>
    </Alert>

    <!-- A count was left unfinished -->
    <StockCountResumeCard v-else-if="pendingDraft" :count="pendingDraftCount" :when="pendingDraftWhen" @continue="continueDraft" @discard="discardDraft" />

    <!-- Step 1: count -->
    <template v-else-if="step === 'count'">
      <StockCountNotices :read-only="readOnly" :dropped="droppedFromDraft" :draft-stored="draftStored" />

      <!-- Progress, search and filters: stays on screen while the list scrolls -->
      <StockCountFilterBar
        ref="filterBar"
        v-model:search="search"
        v-model:category="category"
        v-model:only-uncounted="onlyUncounted"
        :progress="progress"
        :progress-label="progressLabel"
        :progress-percent="progressPercent"
        :category-options="categoryOptions" />

      <div class="mt-3">
        <Button variant="outline" class="h-11 w-full sm:w-auto" data-testid="count-add-item" @click="openAddItem()">
          <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
          Add an item that is not in the list
        </Button>
      </div>

      <!-- Nothing to show -->
      <StockCountEmpty
        v-if="visibleRows.length === 0"
        :no-items="items.length === 0"
        :all-counted="onlyUncounted && progress.uncounted === 0"
        :search="search"
        @add="openAddItem" />

      <!-- The list -->
      <section v-for="group in groups" :key="group.category" class="mt-5" :data-testid="`count-group-${group.category}`">
        <h2 class="mb-2 flex items-baseline justify-between gap-2 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
          <span>{{ group.label }}</span>
          <span class="tabular-nums normal-case tracking-normal">{{ group.rows.length }}</span>
        </h2>
        <ul class="space-y-2">
          <StockCountRow
            v-for="row in group.rows"
            :key="row.id"
            :row="row"
            @set="(text) => setCount(row.id, text)"
            @none-left="noneLeft(row)"
            @same="sameAsApp(row)"
            @clear="clearRow(row)"
            @focus-box="keepClearOfBars"
            @next="focusNextCount" />
        </ul>
      </section>

      <div v-if="items.length > 0" class="mt-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <Button v-if="visibleRows.length > 0" variant="outline" class="h-11" @click="openAddItem()">
          <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
          Add an item that is not in the list
        </Button>
        <Button v-if="hasEntries" variant="ghost" class="h-11 text-muted-foreground" data-testid="count-start-over" @click="startOver">Discard this count</Button>
      </div>

      <!-- Save bar: always within reach of the thumb -->
      <StockCountSaveBar ref="saveBar" :progress="progress" :has-invalid="!!firstInvalid" @fix="showFirstInvalid" @review="review" />
    </template>

    <!-- Step 2: review -->
    <StockCountReview
      v-else-if="step === 'review'"
      v-model:count-date="countDate"
      v-model:note="note"
      :changed-rows="changedRows"
      :progress="progress"
      :read-only="readOnly"
      :saving="saving"
      :save-error="saveError"
      @refresh="refreshAfterError"
      @back="backToCounting"
      @save="save" />

    <!-- Step 3: done -->
    <StockCountDone v-else :result="result" :not-counted="notCounted" :adjusted-lines="adjustedLines" @again="countAgain" />

    <!-- Add an item -->
    <StockCountAddItemDialog
      v-model:open="showAddItem"
      v-model:form="newItem"
      :adding="addingItem"
      :error="addItemError"
      @save="addItem"
      @unit-chosen="unitChosen = true" />
  </div>
</template>
