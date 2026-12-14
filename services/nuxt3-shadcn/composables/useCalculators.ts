/**
 * What the calculator panels share in the browser: reading the boxes and
 * printing the answer. No brewing formula lives here (#428).
 *
 * Until #428 this file was "all brewing formulas, centralised": ABV, Tinseth,
 * Morey, strike water, dilution, pitch rate, efficiency, attenuation and two
 * Plato conversions, every one of them a second copy of a function in
 * `services/backend/modules/brewing_calculations.py` (and the pitch rate a
 * third: `components/recipe/YeastPitchCalculator.vue` had its own). The copies
 * agreed only where somebody had compared them by hand. They are gone; a panel
 * that needs a number asks `POST /api/calculators/...` through
 * `useCalculatorRequest`, and `tests/fixtures/calculator_contract.json` in the
 * backend holds both sides to the same requests and the same answers.
 *
 * `services/backend/tests/test_endpoints/test_calculator_contract.py` fails if
 * a formula constant reappears in the frontend.
 */

/**
 * The label of the first input that does not hold a number, or null when
 * every one does (#431).
 *
 * A number box bound with `v-model.number` does not hand back 0 when it is
 * emptied: it hands back `''` (or `NaN`, depending on the browser and on how
 * the box got empty). Neither is a number, and neither is worth sending to the
 * server, which would only answer 422 at someone who is mid-edit. Asking first
 * lets a calculator show a dash and name the box that is waiting.
 *
 * `fields` maps the label the brewer reads to the value in the box, in the
 * order the boxes appear, so the first gap on screen is the one that is named.
 */
export function missingInput(fields: Record<string, unknown>): string | null {
  for (const [label, value] of Object.entries(fields)) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return label
  }
  return null
}

/**
 * A result for the page: fixed decimals, or a dash when there is no number to
 * show (an input is missing, or no answer has arrived yet).
 */
export function formatResult(
  value: number | null | undefined,
  decimals: number
): string {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toFixed(decimals)
    : '-'
}
