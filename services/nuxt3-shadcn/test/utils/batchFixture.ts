import type { Batch } from '@/composables/useBatches'

/**
 * A partial batch, as the batch components' props take it (#239).
 *
 * The fixtures carry only the fields the component under test reads, and a
 * numeric id, which is what the API sends (`Batch.id` is still typed
 * `string`). Typing the props as `Batch` made each of them a type error, so
 * they go through here: one cast, with the reason, instead of one per spec.
 */
export const asBatch = (fields: Record<string, unknown>): Batch =>
  fields as unknown as Batch
