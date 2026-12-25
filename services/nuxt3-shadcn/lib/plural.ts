import { isTranslated, tx } from '@/lib/translate'

/**
 * A count and its noun: "1 item", "2 items", "0 items" (#600).
 *
 * The app said "1 items", "1 product(s)" and "1 weeks ago" in a dozen places.
 * Pass the plural when it is not the singular plus "s" ("batch", "batches").
 *
 * A catalogue has it under the plural, "{0} items", with that language's own
 * forms (lib/translate.ts).
 */
export function plural(count: number, one: string, many = `${one}s`): string {
  const key = `{0} ${many}`
  return isTranslated(key) ? tx(key, [count]) : `${count} ${count === 1 ? one : many}`
}
