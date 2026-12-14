/**
 * "Show the number, or a dash when nothing was recorded" (#422).
 *
 * The three cases are told apart explicitly, never through truthiness:
 *
 *   - `null` / `undefined`  -> the dash: nobody recorded a value
 *   - `0`                   -> "0": a value was recorded, and it is zero
 *   - anything else         -> the number, formatted
 *
 * The recipe page used two idioms that disagreed about a stored 0.
 * `value?.toFixed(1) || '--'` kept it (the string "0.0" is truthy) while
 * `value || '--'` on the card beside it turned it into "not recorded". A
 * batch size of 0 and a batch size nobody entered are different claims, so
 * both cards and the recipe list now go through here.
 *
 * Without `decimals` the number is shown as stored (a 20.5 L batch reads
 * "20.5", a 20 L one "20"). Something that is not a number at all -- NaN, an
 * empty string -- also reads as the dash rather than as "NaN".
 */
export function numberOrDash(
  value: number | string | null | undefined,
  decimals?: number,
  dash: string = '--'
): string {
  if (value === null || value === undefined || value === '') return dash
  const n = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(n)) return dash
  return decimals === undefined ? String(n) : n.toFixed(decimals)
}
