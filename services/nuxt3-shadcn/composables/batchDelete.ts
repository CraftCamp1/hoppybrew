/**
 * The question asked before a batch is deleted from its own page (#497).
 *
 * The batch list asks with the browser's `confirm()`; the batch page reuses
 * that dialog style and the same `useBatches().remove` call, so the two places
 * cannot delete differently.
 *
 * The batch is named the way the archive confirmation names it
 * (`batchIdentity`): 31 of live's 34 batches are called "Batch", and
 * `Delete "Batch"?` does not say which one is about to go.
 *
 * A batch that is fermenting right now gets a louder question. It is the one
 * state where the beer is in a vessel collecting readings, so a delete is far
 * more likely to be a slip in the menu than a tidy-up.
 */
import { batchIdentity } from '@/composables/useBatchLabel'
import type { Batch } from '@/composables/useBatches'

export function batchDeleteConfirmation(
  batch: Partial<Batch> | null | undefined
): string {
  const name = batchIdentity(batch)
  const quoted = name ? `"${name}"` : 'this batch'

  if (batch?.status === 'fermenting') {
    return (
      `${name ? quoted : 'This batch'} is fermenting right now.\n\n` +
      `Delete ${quoted} anyway? Its fermentation readings, notes and tasks ` +
      'are deleted with it, and this cannot be undone.'
    )
  }
  return `Are you sure you want to delete ${quoted}? This action cannot be undone.`
}
