/**
 * The two conversions every part of the fermentation series uses: a value the
 * API sent as a number (or not), and an ISO time as milliseconds.
 *
 * Internal to `composables/useFermentationSeries`, which is the public face of
 * these modules; this folder is not auto-imported by Nuxt (only the top level
 * of `composables/` is), so `num` and `ms` do not become app-wide globals.
 */

export const num = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null

export const ms = (iso: string | null | undefined): number | null => {
  if (!iso) return null
  const t = new Date(iso).getTime()
  return Number.isNaN(t) ? null : t
}
