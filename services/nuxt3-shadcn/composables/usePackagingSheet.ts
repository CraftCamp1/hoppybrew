/**
 * The packaging sheet's state and its two calls (#66: split out of
 * `components/batch/BatchPackagingSheet.vue`, whose header has the why).
 *
 * Everything the sheet remembers lives here, in the sheet's own setup, so the
 * field groups under `components/batch/packaging/` hold no state of their own
 * and a carbonation branch can come and go without losing what was typed.
 *
 *  - pre-fill from the batch on every open (`packagingFormFromBatch`);
 *  - the ready-to-drink suggestion, which follows the packaging date and the
 *    method until the brewer edits the date himself;
 *  - the live CO2 line (`usePackagingCo2`), asked for on every open;
 *  - cancel and save (`POST /batches/{id}/package` through `useBatches`).
 */
import { computed, reactive, ref, watch } from 'vue'
// Imported rather than left to Nuxt's auto-import, matching `pages/tools.vue`:
// it keeps the sheet mountable in vitest, where there is no auto-import
// transform.
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import { usePackagingCo2 } from '@/composables/usePackagingCo2'
import type { BatchPackageResult } from '@/composables/useBatches'
import {
  packagingApplyPreset,
  emptyPackagingForm,
  emptyPackagingRaw,
  packagingFormFromBatch,
  packagingKegsTotal,
  packagingPayload,
  packagingReadyHint,
  packagingSuggestedReadyDate,
  packagingToday,
  packagingTotalFromKegs,
  type PackagingBatch,
  type PackagingKegRow,
  type PackagingPreset,
} from '@/composables/packagingSheet'
import { tx } from '@/lib/translate'

export interface PackagingSheetEmit {
  (e: 'update:open', value: boolean): void
  (e: 'packaged', result: BatchPackageResult): void
}

export function usePackagingSheet(
  props: {
    readonly open: boolean
    readonly batch: PackagingBatch
    /** "Kegs" or "Bottles" from the conditioning page's prompt. */
    readonly preset?: PackagingPreset | null
  },
  emit: PackagingSheetEmit
) {
  const { packageBatch, fetchPackageDefaults } = useBatches()
  const toast = useToast()

  const form = reactive(emptyPackagingForm())
  const raw = reactive(emptyPackagingRaw())
  // The kegs, one by one (`batch_kegs`): empty for a record that is one total.
  const kegs = reactive<PackagingKegRow[]>([])

  const saving = ref(false)
  const saveError = ref<string | null>(null)

  // ── Ready-to-drink suggestion ─────────────────────────────────────────────

  /**
   * Whether the brewer has edited the ready-to-drink date himself.
   *
   * Until he has, it follows the suggested offset as the packaging date and the
   * carbonation method change. Once he has touched it, it is his -- the
   * suggestion is a suggestion, and overwriting what he typed is the same class
   * of bug as the calendar inventing dates (design note 4.2).
   */
  const readyDateTouched = ref(false)

  /** The brewer typed or picked a ready-to-drink date himself. */
  function touchReadyDate() {
    readyDateTouched.value = true
  }

  const readyDays = ref<Record<string, number | null>>({})

  async function loadReadyDays() {
    const defaults = await fetchPackageDefaults()
    if (defaults?.ready_to_drink_days) {
      readyDays.value = defaults.ready_to_drink_days
      applyReadySuggestion()
    }
  }

  const suggestedReadyDate = computed(() =>
    packagingSuggestedReadyDate(readyDays.value, form)
  )

  function applyReadySuggestion() {
    if (readyDateTouched.value) return
    if (suggestedReadyDate.value) {
      form.ready_to_drink_date = suggestedReadyDate.value
    }
  }

  const readyDateHint = computed(() =>
    packagingReadyHint(readyDays.value, form.carbonation_method, readyDateTouched.value)
  )

  watch(
    () => [form.packaging_date, form.carbonation_method],
    () => applyReadySuggestion()
  )

  // ── The kegs' total ───────────────────────────────────────────────────────

  /**
   * A kegged batch that lists its kegs has no total of its own: the packaged
   * volume is their sum, shown in the (then read-only) volume box so the
   * priming and CO2 figures that read it keep working. Taking the last keg
   * away leaves the figure in the box, his to edit again.
   */
  watch(
    () => [form.package_type, kegs.map((keg) => keg.volume_l)],
    () => {
      if (!packagingTotalFromKegs(form.package_type, kegs)) return
      raw.packaged_volume_l = packagingKegsTotal(kegs) ?? ''
    },
    { deep: true }
  )

  // ── The live CO2-volumes line ─────────────────────────────────────────────

  const { co2Volumes, co2Error, co2Loading, resetCo2, stopCo2, requestCo2OnOpen } =
    usePackagingCo2(form, raw)

  // ── Pre-fill ──────────────────────────────────────────────────────────────

  function prefill() {
    const filled = packagingFormFromBatch(props.batch, packagingToday())
    Object.assign(form, filled.form)
    Object.assign(raw, filled.raw)
    kegs.splice(0, kegs.length, ...filled.kegs)
    packagingApplyPreset(form, props.preset)

    // A date already on the record is his, not a suggestion to be recomputed.
    readyDateTouched.value = !!props.batch?.ready_to_drink_date
    saveError.value = null
    resetCo2()
    applyReadySuggestion()
    requestCo2OnOpen()
  }

  // ── Open, cancel, save ────────────────────────────────────────────────────

  watch(
    () => props.open,
    (isOpen) => {
      if (isOpen) {
        prefill()
        if (!Object.keys(readyDays.value).length) loadReadyDays()
      } else {
        // Closed by the parent too, not only through Cancel -- as after a
        // save. Nothing asked for before the close may land afterwards (#587).
        stopCo2()
      }
    },
    { immediate: true }
  )

  function onOpenChange(value: boolean) {
    if (!value) cancel()
  }

  /** Close without writing anything: status and record both untouched. */
  function cancel() {
    stopCo2()
    emit('update:open', false)
  }

  async function save() {
    if (saving.value) return
    saving.value = true
    saveError.value = null

    const { data, error } = await packageBatch(
      String(props.batch?.id),
      packagingPayload(form, raw, kegs)
    )

    saving.value = false

    if (error.value) {
      // The sheet stays open with everything still typed in, and the server's
      // own sentence is shown -- already unwrapped from FastAPI's `detail`
      // array by `errorMessageFrom`, so a refused value reads as a sentence
      // rather than "[object Object]".
      saveError.value = error.value
      return
    }

    const result = data.value
    if (!result) return

    toast.success(tx('Packaging recorded. This batch is conditioning.'))
    // Soft warnings are the server telling the brewer something about the record
    // it just accepted -- a missing FG, a packaging date before the brew date.
    // They are not refusals and they are not noise; swallowing them would hide
    // the only notice he gets.
    for (const warning of result.warnings ?? []) {
      toast.warning(warning, { title: tx('Recorded, with a note') })
    }
    // Packaging takes the batch's hydrometers off it (the beer has left the
    // fermenter they measure); say which, so a device that is now reporting
    // nowhere is not a surprise.
    const unassigned = result.unassigned_devices ?? []
    if (unassigned.length) {
      toast.info(tx('No longer assigned to this batch: {0}.', [unassigned.join(', ')]), {
        title: tx('Devices unassigned'),
      })
    }

    emit('update:open', false)
    emit('packaged', result)
  }

  return {
    form,
    raw,
    kegs,
    saving,
    saveError,
    readyDateTouched,
    touchReadyDate,
    readyDateHint,
    co2Volumes,
    co2Error,
    co2Loading,
    onOpenChange,
    cancel,
    save,
  }
}
