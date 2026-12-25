/**
 * The stock count's steps (#66): count → review → done. Review checks the
 * count first, save sends it in one request, and done shows what the ledger
 * did with it.
 *
 * Extracted from pages/inventory/count.vue with the request and its error
 * handling unchanged. The count itself is `useStockCount`.
 */
import { computed, ref, type Ref } from 'vue'
import type { StockCountResult, useInventoryLedger } from '~/composables/useInventoryLedger'
import { buildStockCountPayload, localDateInput } from '@/composables/stockCount'
import type { StockCountState } from '@/composables/useStockCount'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export interface StockCountStepsOptions {
  ledger: ReturnType<typeof useInventoryLedger>
  count: StockCountState
  readOnly: Ref<boolean>
  scrollToRow: (id: number, focus?: boolean) => Promise<void>
  toTop: () => void
  confirm: (message: string) => boolean
}

export function useStockCountSteps(o: StockCountStepsOptions) {
  const { count } = o

  const step = ref<'count' | 'review' | 'done'>('count')
  const countDate = ref('')
  const saving = ref(false)
  const saveError = ref<string | null>(null)
  const result = ref<StockCountResult | null>(null)
  const notCounted = ref(0)

  const adjustedLines = computed(() => (result.value?.items ?? []).filter((line) => line.transaction_id !== null))

  const showFirstInvalid = () => {
    const row = count.firstInvalid.value
    if (!row) return
    count.resetFilters()
    o.scrollToRow(row.id, true)
  }

  const startOver = () => {
    if (!o.confirm(tx('Discard this count? Nothing has been saved yet, and what you typed will be lost.'))) return
    count.clearCount()
    step.value = 'count'
  }

  const review = () => {
    if (count.firstInvalid.value) {
      showFirstInvalid()
      return
    }
    if (count.progress.value.counted === 0) return
    // The day the count was started, which after a break is not always today.
    countDate.value = localDateInput(count.startedAt.value) || localDateInput(new Date())
    saveError.value = null
    step.value = 'review'
    o.toTop()
  }

  const backToCounting = () => {
    step.value = 'count'
    o.toTop()
  }

  const save = async () => {
    if (saving.value || o.readOnly.value) return
    saving.value = true
    saveError.value = null
    try {
      const saved = await o.ledger.recordStockCount(
        buildStockCountPayload(count.rows.value, { countDate: countDate.value, note: count.note.value })
      )
      notCounted.value = count.progress.value.uncounted
      result.value = saved
      count.forgetSavedCount()
      step.value = 'done'
      o.toTop()
      count.refreshItems()
    } catch (e) {
      saveError.value = errorMessage(e, tx('The count could not be saved. Nothing was changed.'))
    } finally {
      saving.value = false
    }
  }

  const refreshAfterError = async () => {
    saveError.value = null
    await count.refreshItems()
    backToCounting()
  }

  const countAgain = () => {
    result.value = null
    count.resetFilters()
    step.value = 'count'
    o.toTop()
  }

  return {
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
  }
}
