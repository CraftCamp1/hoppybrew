<script setup lang="ts">
/**
 * Back-sweeten (optional): what went into the finished cider to sweeten it,
 * the gravity before and after, and the volume it went into.
 *
 * What went in is the batch's own ingredient rows with the stage
 * "Back-sweeten" (`sweetenerRowBody` in lib/finishing.ts), added and removed
 * here; the starting must never counts them. The step's record holds the two
 * gravities and the volume before. From those the server works out the ABV
 * the fermentation made and the ABV in the glass, thinned by the litres
 * added, and whether a sweetener can ferment again (`batch.finishing`,
 * `modules/must.py`): this card shows them and repeats none of it.
 *
 * The helper is asked before anything is recorded: how much juice brings the
 * cider to a gravity or an ABV. It asks `POST /api/calculators/back-sweeten`
 * as the brewer types, like every calculator (#428): the formulas are the
 * server's, and so is the sentence when no amount of juice gets there.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import MustStepDone from '@/components/batch/must/MustStepDone.vue'
import { failureReason } from '@/composables/useBatchIngredientRows'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { useInventory } from '@/composables/useInventory'
import { useToast } from '@/composables/useToast'
import { formatCountdown, formatStepMoment, type BatchStepRecord } from '@/lib/batchSteps'
import {
  DEFAULT_JUICE_SG,
  SWEETENER_KINDS,
  backSweetenPlanRequest,
  parseGravity,
  parsePositive,
  sweetenerRowBody,
  type BackSweetenPlan,
  type BatchFinishing,
  type SweetenerKind,
} from '@/lib/finishing'
import { isLitres, isNonFermentableSweetener, mustAmount, type BatchMustRow } from '@/lib/must'

/** What the record's button sends: the measurements around the sweetening. */
export interface BackSweetenMeasurements {
  volume_before_l: number | null
  gravity_before: number | null
  gravity_after: number | null
}

const props = defineProps<{
  batchId?: number | string | null
  /** The batch's back-sweetening rows (`backSweetenRows`). */
  rows: readonly BatchMustRow[]
  /** The batch's `finishing`, for the ABVs and the warning; null until it is read. */
  finishing: BatchFinishing | null
  record: BatchStepRecord | null
  /** The litres of cider the sweetener goes into, for the box's first value. */
  litres: number | null
  /** The batch's measured OG and FG, for the helper and the first gravity. */
  measuredOg?: number | null
  measuredFg?: number | null
  /** What is left of the stabiliser's wait, in milliseconds; 0 when over or none. */
  stabiliseRemainingMs: number
  busy?: boolean
  error?: string | null
  readOnly?: boolean
}>()

const emit = defineEmits<{
  /** Record the step, or change its record, with these measurements. */
  record: [measurements: BackSweetenMeasurements]
  undo: []
  /** A sweetener was added or removed: read the batch again. */
  refetch: []
}>()

const { addBatchFermentable, removeBatchFermentable } = useInventory()
const toast = useToast()

const text = (value: number | null | undefined) => (value == null ? '' : String(value))
/** A gravity as it is written: 1.000, not 1. One with more decimals keeps them. */
const gravityText = (value: number | null | undefined) => {
  if (value == null) return ''
  const written = value.toFixed(3)
  return Number(written) === value ? written : String(value)
}

// ── The measurements ────────────────────────────────────────────────────────
const volumeText = ref(text(props.record?.volume_before_l ?? props.litres))
const beforeText = ref(gravityText(props.record?.gravity_before ?? props.measuredFg))
const afterText = ref(gravityText(props.record?.gravity_after))
// A saved record is what the boxes show; until then they keep what was typed.
watch(
  () => props.record,
  (record) => {
    if (!record) return
    volumeText.value = text(record.volume_before_l ?? props.litres)
    beforeText.value = gravityText(record.gravity_before)
    afterText.value = gravityText(record.gravity_after)
  }
)
const volume = computed(() => parsePositive(volumeText.value))
const before = computed(() => parseGravity(beforeText.value))
const after = computed(() => parseGravity(afterText.value))
const filled = (raw: string) => raw.trim() !== ''
const volumeBad = computed(() => filled(volumeText.value) && volume.value == null)
const beforeBad = computed(() => filled(beforeText.value) && before.value == null)
const afterBad = computed(() => filled(afterText.value) && after.value == null)
const measurementsBad = computed(() => volumeBad.value || beforeBad.value || afterBad.value)
const measurementsChanged = computed(
  () =>
    !props.record ||
    volume.value !== (props.record.volume_before_l ?? null) ||
    before.value !== (props.record.gravity_before ?? null) ||
    after.value !== (props.record.gravity_after ?? null)
)
function submit() {
  if (measurementsBad.value) return
  emit('record', {
    volume_before_l: volume.value,
    gravity_before: before.value,
    gravity_after: after.value,
  })
}

// ── Adding a sweetener ──────────────────────────────────────────────────────
const kind = ref<SweetenerKind>('juice')
const kindOption = computed(() => SWEETENER_KINDS.find((option) => option.key === kind.value)!)
const nameText = ref(kindOption.value.defaultName)
const amountText = ref('')
const juiceSgText = ref(String(DEFAULT_JUICE_SG))
const notFermentable = ref(false)
function pickKind(next: SweetenerKind) {
  const previous = kindOption.value
  kind.value = next
  // The name follows the kind until it is the brewer's own.
  if (nameText.value.trim() === '' || nameText.value === previous.defaultName) {
    nameText.value = kindOption.value.defaultName
  }
  notFermentable.value = next === 'sweetener'
}
// A name that reads as xylitol, lactose or the like ticks the box; it stays the brewer's to untick.
watch(nameText, (name) => {
  if (kind.value !== 'juice' && isNonFermentableSweetener(name)) notFermentable.value = true
})
const amount = computed(() => parsePositive(amountText.value))
const juiceSg = computed(() => parseGravity(juiceSgText.value))
const canAdd = computed(
  () =>
    nameText.value.trim() !== '' &&
    amount.value != null &&
    (kind.value !== 'juice' || juiceSg.value != null)
)
const adding = ref(false)
// A refused add says why and keeps what was typed, like the planning card's (#667).
async function add() {
  if (!canAdd.value || !props.batchId || adding.value) return
  adding.value = true
  const written: SweetenerKind =
    kind.value === 'juice' ? 'juice' : notFermentable.value ? 'sweetener' : 'sugar'
  try {
    await addBatchFermentable(
      sweetenerRowBody(
        { kind: written, name: nameText.value, amount: amount.value!, juiceSg: juiceSg.value },
        props.batchId
      )
    )
  } catch (error) {
    toast.error(`${nameText.value.trim()} was not added to the batch${failureReason(error)}`)
    return
  } finally {
    adding.value = false
  }
  amountText.value = ''
  emit('refetch')
}
const removing = ref<number | string | null>(null)
async function remove(row: BatchMustRow) {
  if (row.id == null || removing.value != null) return
  removing.value = row.id
  try {
    await removeBatchFermentable(row.id)
  } catch (error) {
    toast.error(`${row.name || 'The sweetener'} was not removed${failureReason(error)}`)
    return
  } finally {
    removing.value = null
  }
  emit('refetch')
}

// ── The helper: how much juice for a target ─────────────────────────────────
const helperOpen = ref(false)
const targetMode = ref<'gravity' | 'abv'>('gravity')
const targetText = ref('')
const target = computed(() =>
  targetMode.value === 'gravity' ? parseGravity(targetText.value) : parsePositive(targetText.value)
)
/** The request, or the box it still needs; null while the helper is shut or nothing is asked. */
const helperAsk = computed(() =>
  helperOpen.value && filled(targetText.value)
    ? backSweetenPlanRequest({
        mode: targetMode.value,
        volume: volume.value,
        gravity: before.value,
        juiceGravity: juiceSg.value,
        originalGravity: parseGravity(props.measuredOg),
        target: target.value,
      })
    : null
)
const {
  result: helperResult,
  loading: helperLoading,
  error: helperError,
} = useCalculatorRequest<BackSweetenPlan>('/api/calculators/back-sweeten', () =>
  helperAsk.value && 'body' in helperAsk.value ? { ...helperAsk.value.body } : null
)
// A refused target leaves the last good answer in `helperResult`: it is about
// boxes the brewer has since changed, so it is not shown as this one's.
const helperPlan = computed(() => (helperError.value ? null : helperResult.value))
/** Why there is no answer, as a sentence: a box to fill in, or what the server said. */
const helperProblem = computed(() => {
  if (!helperAsk.value) return null
  if ('problem' in helperAsk.value) return helperAsk.value.problem
  return helperError.value
})
function useHelperAmount() {
  if (!helperPlan.value || helperLoading.value) return
  pickKind('juice')
  amountText.value = String(helperPlan.value.juice_l)
}

const fixed = (value: number | null | undefined, digits: number) =>
  value == null ? null : value.toFixed(digits)
const stabiliseCountdown = computed(() => formatCountdown(props.stabiliseRemainingMs))
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Sweeten the finished cider to taste. Add what went in, and note the gravity before and after:
    the alcohol was made before the sweetener went in, so the ABV is counted to the gravity
    before, and juice thins it a little.
  </p>

  <p
    v-if="stabiliseCountdown"
    class="mb-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
    data-testid="back-sweeten-wait"
  >
    The stabiliser wait still runs: {{ stabiliseCountdown }} left. Sweeten once it is over.
  </p>

  <!-- A fermentable sweetener and no stabilise step, or one without sorbate: the yeast can start again -->
  <p
    v-if="finishing?.warning"
    class="mb-3 flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
    role="alert"
    data-testid="back-sweeten-warning"
  >
    <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
    <span>{{ finishing.warning }}</span>
  </p>

  <!-- What went in: the batch's own back-sweetening rows -->
  <div class="mb-3" data-testid="back-sweeten-rows">
    <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
      What went in
    </p>
    <ul class="space-y-1 text-sm">
      <li
        v-for="(row, index) in rows"
        :key="row.id ?? index"
        class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1"
        :data-testid="`back-sweeten-row-${row.id ?? index}`"
      >
        <span class="min-w-0">
          {{ row.name || 'Unnamed' }}
          <span class="ml-1 text-xs text-muted-foreground">
            {{
              row.not_fermentable
                ? 'the yeast leaves it alone'
                : isLitres(row) && row.potential
                  ? `fermentable, ${Number(row.potential).toFixed(3)}`
                  : 'fermentable'
            }}
          </span>
        </span>
        <span class="flex items-center gap-1">
          <span class="font-medium tabular-nums">{{ mustAmount(row) }}</span>
          <Button
            v-if="!readOnly"
            type="button"
            variant="ghost"
            class="h-11 w-11 p-0 text-muted-foreground"
            :disabled="removing !== null"
            :aria-label="`Remove ${row.name || 'the sweetener'}`"
            :data-testid="`back-sweeten-remove-${row.id ?? index}`"
            @click="remove(row)"
          >
            <Icon name="mdi:close" class="h-4 w-4" />
          </Button>
        </span>
      </li>
      <li v-if="!rows.length" class="text-xs text-muted-foreground">
        Nothing added yet.
      </li>
    </ul>
  </div>

  <template v-if="!readOnly">
    <!-- Add a sweetener to the batch -->
    <div class="mb-3 rounded-lg border bg-muted/30 p-3" data-testid="back-sweeten-add">
      <p class="text-sm font-medium">Add a sweetener</p>
      <div class="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="What kind of sweetener">
        <Button
          v-for="option in SWEETENER_KINDS"
          :key="option.key"
          type="button"
          size="sm"
          :variant="kind === option.key ? 'default' : 'outline'"
          class="min-h-11 !px-3 sm:min-h-9"
          :aria-pressed="kind === option.key"
          :data-testid="`back-sweeten-kind-${option.key}`"
          @click="pickKind(option.key)"
        >
          {{ option.label }}
        </Button>
      </div>
      <p class="mt-2 text-xs text-muted-foreground">{{ kindOption.hint }}</p>
      <div class="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-[minmax(0,1fr)_8rem_8rem_auto] sm:items-end">
        <div class="col-span-2 space-y-1 sm:col-span-1">
          <Label for="back-sweeten-name" class="text-xs text-muted-foreground">Name</Label>
          <Input
            id="back-sweeten-name"
            v-model="nameText"
            type="text"
            autocomplete="off"
            class="h-11 text-base"
            data-testid="back-sweeten-name"
          />
        </div>
        <div class="space-y-1">
          <Label for="back-sweeten-amount" class="text-xs text-muted-foreground">Amount</Label>
          <div class="relative">
            <Input
              id="back-sweeten-amount"
              v-model="amountText"
              type="text"
              inputmode="decimal"
              enterkeyhint="done"
              autocomplete="off"
              class="h-11 pr-9 text-base"
              data-testid="back-sweeten-amount"
              @keydown.enter.prevent="add"
            />
            <span class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">{{ kindOption.unit }}</span>
          </div>
        </div>
        <div v-if="kind === 'juice'" class="space-y-1">
          <Label for="back-sweeten-juice-sg" class="text-xs text-muted-foreground">Gravity of the juice</Label>
          <Input
            id="back-sweeten-juice-sg"
            v-model="juiceSgText"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            class="h-11 text-base"
            :aria-invalid="juiceSg == null"
            data-testid="back-sweeten-juice-sg"
          />
        </div>
        <Checkbox
          v-else
          :checked="notFermentable"
          class="min-h-11 font-normal"
          data-testid="back-sweeten-not-fermentable"
          @update:checked="(value) => (notFermentable = !!value)"
        >
          Yeast does not ferment it
        </Checkbox>
        <Button
          type="button"
          variant="outline"
          class="col-span-2 h-11 px-4 sm:col-span-1"
          :disabled="!canAdd || adding"
          data-testid="back-sweeten-add-button"
          @click="add"
        >
          {{ adding ? 'Adding...' : 'Add to batch' }}
        </Button>
      </div>

      <!-- The helper: how much juice for a target -->
      <div class="mt-3 border-t pt-2">
        <button
          type="button"
          class="flex min-h-11 w-full items-center justify-between gap-2 text-left text-sm font-medium"
          :aria-expanded="helperOpen"
          data-testid="back-sweeten-helper-toggle"
          @click="helperOpen = !helperOpen"
        >
          <span class="flex items-center gap-2">
            <Icon name="mdi:calculator-variant-outline" class="h-4 w-4 text-muted-foreground" />
            How much juice for a target?
          </span>
          <Icon
            name="lucide:chevron-down"
            class="h-4 w-4 text-muted-foreground transition-transform"
            :class="helperOpen ? 'rotate-180' : ''"
          />
        </button>
        <div v-if="helperOpen" class="space-y-2 pb-1" data-testid="back-sweeten-helper">
          <p class="text-xs text-muted-foreground">
            From the volume and the gravity before, below, and the gravity of the juice above.
          </p>
          <div class="flex flex-wrap items-end gap-2">
            <div class="flex gap-1.5" role="group" aria-label="What to aim for">
              <Button
                type="button"
                size="sm"
                :variant="targetMode === 'gravity' ? 'default' : 'outline'"
                class="min-h-11 !px-3"
                :aria-pressed="targetMode === 'gravity'"
                data-testid="back-sweeten-target-gravity"
                @click="targetMode = 'gravity'; targetText = ''"
              >
                A gravity
              </Button>
              <Button
                type="button"
                size="sm"
                :variant="targetMode === 'abv' ? 'default' : 'outline'"
                class="min-h-11 !px-3"
                :aria-pressed="targetMode === 'abv'"
                data-testid="back-sweeten-target-abv"
                @click="targetMode = 'abv'; targetText = ''"
              >
                An ABV
              </Button>
            </div>
            <div class="space-y-1">
              <Label for="back-sweeten-target" class="text-xs text-muted-foreground">
                {{ targetMode === 'gravity' ? 'Target gravity' : 'Target ABV' }}
              </Label>
              <div class="relative w-32">
                <Input
                  id="back-sweeten-target"
                  v-model="targetText"
                  type="text"
                  inputmode="decimal"
                  autocomplete="off"
                  class="h-11 text-base"
                  :class="targetMode === 'abv' ? 'pr-8' : ''"
                  :placeholder="targetMode === 'gravity' ? '1.006' : '5.5'"
                  data-testid="back-sweeten-target"
                />
                <span
                  v-if="targetMode === 'abv'"
                  class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground"
                >%</span>
              </div>
            </div>
          </div>
          <div
            v-if="helperPlan"
            class="flex flex-wrap items-center justify-between gap-2 rounded-md border border-green-300 bg-green-50 p-3 text-sm dark:border-green-800 dark:bg-green-950/30"
            :class="helperLoading ? 'opacity-60' : ''"
            :aria-busy="helperLoading"
            data-testid="back-sweeten-helper-result"
          >
            <p>
              <span class="font-semibold tabular-nums">{{ helperPlan.juice_l }} L</span> of juice<template
                v-if="helperPlan.gravity_after != null"
              >: the gravity lands at
                <span class="font-medium tabular-nums">{{ fixed(helperPlan.gravity_after, 3) }}</span></template><template
                v-if="helperPlan.abv_after != null"
              >, the ABV at
                <span class="font-medium tabular-nums">{{ fixed(helperPlan.abv_after, 1) }} %</span></template>.
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              class="min-h-11 !px-3"
              :disabled="helperLoading"
              data-testid="back-sweeten-helper-use"
              @click="useHelperAmount"
            >
              Use this amount
            </Button>
          </div>
          <p
            v-else-if="helperProblem"
            class="text-xs text-muted-foreground"
            data-testid="back-sweeten-helper-problem"
          >
            {{ helperProblem }}
          </p>
        </div>
      </div>
    </div>

    <!-- The measurements around it -->
    <div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
      <div class="space-y-1">
        <Label for="back-sweeten-volume" class="text-xs text-muted-foreground">Volume before</Label>
        <div class="relative">
          <Input
            id="back-sweeten-volume"
            v-model="volumeText"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            class="h-11 pr-8 text-base"
            :aria-invalid="volumeBad"
            data-testid="back-sweeten-volume"
          />
          <span class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">L</span>
        </div>
      </div>
      <div class="space-y-1">
        <Label for="back-sweeten-before" class="text-xs text-muted-foreground">Gravity before</Label>
        <Input
          id="back-sweeten-before"
          v-model="beforeText"
          type="text"
          inputmode="decimal"
          autocomplete="off"
          class="h-11 text-base"
          placeholder="1.000"
          :aria-invalid="beforeBad"
          data-testid="back-sweeten-before"
        />
      </div>
      <div class="space-y-1">
        <Label for="back-sweeten-after" class="text-xs text-muted-foreground">Gravity after</Label>
        <Input
          id="back-sweeten-after"
          v-model="afterText"
          type="text"
          inputmode="decimal"
          autocomplete="off"
          class="h-11 text-base"
          placeholder="1.006"
          :aria-invalid="afterBad"
          data-testid="back-sweeten-after"
          @keydown.enter.prevent="submit"
        />
      </div>
    </div>
    <p v-if="measurementsBad" class="mt-1 text-xs text-destructive" role="alert">
      A gravity is a number like 1.004; the volume is in litres.
    </p>
  </template>

  <!-- A viewer reads the measurements -->
  <p
    v-else-if="record"
    class="mb-3 text-sm text-muted-foreground"
    data-testid="back-sweeten-measurements"
  >
    Volume before {{ record.volume_before_l ?? '--' }} L, gravity before
    {{ fixed(record.gravity_before, 3) ?? '--' }}, after {{ fixed(record.gravity_after, 3) ?? '--' }}.
  </p>

  <!-- The ABV it leaves, from the server -->
  <p
    v-if="finishing?.back_sweetened && finishing.fermented_abv != null"
    class="mt-3 text-sm"
    data-testid="back-sweeten-abv"
  >
    Fermented ABV
    <span class="font-semibold tabular-nums">{{ fixed(finishing.fermented_abv, 1) }} %</span>,
    final ABV
    <span class="font-semibold tabular-nums">{{ fixed(finishing.final_abv, 1) }} %</span>
    <span class="text-muted-foreground">
      ({{ finishing.volume_added_l > 0
        ? `thinned by the ${finishing.volume_added_l} L added`
        : 'nothing added in litres, so nothing thins it' }})
    </span>
  </p>
  <p
    v-else-if="record"
    class="mt-3 text-xs text-muted-foreground"
    data-testid="back-sweeten-abv-missing"
  >
    The fermented and the final ABV need the batch's measured OG and the gravity before.
  </p>

  <!-- Recorded, or the button -->
  <div class="mt-3">
    <template v-if="record">
      <MustStepDone
        label="Back-sweetened"
        :when="formatStepMoment(record.done_at)"
        :busy="busy"
        :read-only="readOnly"
        test-id="back-sweeten"
        @undo="$emit('undo')"
      />
      <Button
        v-if="!readOnly && measurementsChanged"
        type="button"
        variant="outline"
        class="mt-2 min-h-11"
        :disabled="busy || measurementsBad"
        data-testid="back-sweeten-save"
        @click="submit"
      >
        {{ busy ? 'Saving...' : 'Save the measurements' }}
      </Button>
    </template>
    <Button
      v-else-if="!readOnly"
      type="button"
      class="min-h-11"
      :disabled="busy || measurementsBad"
      data-testid="back-sweeten-record"
      @click="submit"
    >
      <Icon name="mdi:spoon-sugar" class="mr-2 h-4 w-4" />
      {{ busy ? 'Saving...' : 'Back-sweetened' }}
    </Button>
    <p v-else class="text-sm text-muted-foreground">The cider was not back-sweetened.</p>
  </div>
  <p v-if="error" class="mt-1 text-sm text-destructive" role="alert" data-testid="back-sweeten-error">
    {{ error }}
  </p>
</template>
