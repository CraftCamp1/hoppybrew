/**
 * Empty number boxes in a form's request body (GitHub #626).
 *
 * `v-model.number` gives the number typed, but a box that was cleared gives
 * the empty string: Vue keeps the text when it does not read as a number. The
 * profile forms sent that `""` as it was, and the API refuses a string where
 * it takes a number, so clearing "Mash tun" or "Alkalinity" and saving was a
 * 422. An empty box means "not set", which the API spells `null`.
 */

/** True for what an empty number box holds: `""`, or only spaces. */
const isBlank = (value: unknown): boolean =>
  typeof value === 'string' && value.trim() === ''

/**
 * A copy of `row` in which each of `keys` that holds an empty box is `null`.
 *
 * Only the keys named are looked at, so a text field left empty (a name, a
 * note) is sent as the `""` it is. A number, a `null` and a key that is not
 * there are left as they are.
 */
export function blankNumbersToNull<T extends object>(
  row: T,
  keys: readonly (keyof T)[]
): T {
  const copy = { ...row }
  for (const key of keys) {
    if (isBlank(copy[key])) copy[key] = null as T[keyof T]
  }
  return copy
}
