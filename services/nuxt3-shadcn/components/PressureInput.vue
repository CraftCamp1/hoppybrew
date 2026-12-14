<script setup lang="ts">
/**
 * One box for a pressure, typed in psi or bar (owner, 12 Dec 2026: "both
 * pressure types everywhere, psi and bar").
 *
 * `v-model` is the value in the column's own unit (`storedUnit`: psi for a
 * profile step or a keg, bar for a gauge reading), as a number or null. The
 * box starts in the preferred unit (`usePressureUnit`); the psi/bar buttons
 * switch what is typed without storing anything, and the other unit is shown
 * under the box. `id`, listeners such as `@blur` and other attributes go to
 * the box itself, so a `<Label for>` and a save-on-blur work as on `<Input>`.
 */
import { computed, ref, watch } from 'vue'
import { Input } from '@/components/ui/input'
import {
  barToPsi,
  formatBar,
  formatPsi,
  pressureInputText,
  psiToBar,
  storedPressure,
  type PressureUnit,
} from '@/lib/pressure'
import { usePressureUnit } from '@/composables/usePressureUnit'

defineOptions({ inheritAttrs: false })

const props = withDefaults(
  defineProps<{
    modelValue?: number | string | null
    storedUnit: PressureUnit
    /** An example value, in the stored unit; shown in the unit shown. */
    placeholder?: number | null
  }>(),
  { modelValue: null, placeholder: null }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: number | null): void
}>()

const preferred = usePressureUnit()
const shownUnit = ref<PressureUnit>(preferred.value)
const UNITS: PressureUnit[] = ['psi', 'bar']

const text = ref(pressureInputText(props.modelValue, props.storedUnit, shownUnit.value))
// What this box last sent up, so the parent echoing it back does not rewrite
// what is being typed ("0.8" would become "0.8" anyway, but "0." would not).
let lastEmitted: number | null | undefined

const asNumber = (value: number | string | null | undefined) => {
  if (value === null || value === undefined || String(value).trim() === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

watch(
  () => props.modelValue,
  (value) => {
    if (lastEmitted !== undefined && asNumber(value) === lastEmitted) return
    lastEmitted = undefined
    text.value = pressureInputText(value, props.storedUnit, shownUnit.value)
  }
)

const onInput = (value: string | number) => {
  text.value = String(value)
  const stored = storedPressure(text.value, shownUnit.value, props.storedUnit)
  lastEmitted = stored
  emit('update:modelValue', stored)
}

const choose = (unit: PressureUnit) => {
  if (unit === shownUnit.value) return
  shownUnit.value = unit
  text.value = pressureInputText(props.modelValue, props.storedUnit, unit)
}

/** A stored value in `unit`, unrounded. */
const inUnit = (stored: number, unit: PressureUnit): number =>
  unit === props.storedUnit
    ? stored
    : (unit === 'bar' ? psiToBar(stored) : barToPsi(stored)) ?? stored

/** "= 0.69 bar" under the box: the stored value in the unit not shown. */
const other = computed(() => {
  const n = asNumber(props.modelValue)
  if (n === null) return null
  return shownUnit.value === 'psi'
    ? `= ${formatBar(inUnit(n, 'bar'))}`
    : `= ${formatPsi(inUnit(n, 'psi'))}`
})

/** The example in the unit shown: psi to 1 decimal, bar to 2. */
const placeholderText = computed(() => {
  if (props.placeholder === null) return undefined
  const value = inUnit(props.placeholder, shownUnit.value)
  return shownUnit.value === 'psi' ? formatPsi(value).replace(' psi', '') : value.toFixed(2)
})
</script>

<template>
  <div class="space-y-1">
    <div class="flex items-stretch gap-1">
      <Input
        v-bind="$attrs"
        :model-value="text"
        type="text"
        inputmode="decimal"
        autocomplete="off"
        :placeholder="placeholderText"
        class="min-w-0 flex-1"
        @update:model-value="onInput"
      />
      <div
        class="inline-flex shrink-0 overflow-hidden rounded-md border border-input"
        role="group"
        aria-label="Pressure unit"
      >
        <button
          v-for="unit in UNITS"
          :key="unit"
          type="button"
          class="min-w-11 px-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :class="unit === shownUnit ? 'bg-primary text-primary-foreground' : 'bg-background text-muted-foreground hover:bg-accent'"
          :aria-pressed="unit === shownUnit"
          :data-testid="`pressure-unit-${unit}`"
          @click="choose(unit)"
        >
          {{ unit }}
        </button>
      </div>
    </div>
    <p v-if="other" class="text-xs text-muted-foreground" data-testid="pressure-other">{{ other }}</p>
  </div>
</template>
