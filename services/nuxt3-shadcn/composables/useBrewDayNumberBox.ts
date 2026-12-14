/**
 * A brew-day number box backed by its own text (#66).
 *
 * The box shows a string so partial entries like "5." stay typeable (binding
 * straight to the number reparsed "5." -> 5 and blocked the decimal). Each
 * keystroke keeps the text and hands the parsed number, or null for an empty
 * or unparsable box, to `apply`.
 *
 * Extracted from BrewDayWorkflow.vue, where the mash pH, the chill
 * temperature and the three whirlpool boxes each carried a copy of this.
 */
import { ref } from 'vue'
import { parseBrewDayNumber } from '@/composables/brewDay'

export function useBrewDayNumberBox(initial: number | null, apply: (value: number | null) => void) {
  const text = ref(initial != null ? String(initial) : '')
  function onInput(v: string) {
    text.value = v
    apply(parseBrewDayNumber(v))
  }
  return { text, onInput }
}
