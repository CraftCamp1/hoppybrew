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
import { tx } from '@/lib/translate'

export function batchDeleteConfirmation(
  batch: Partial<Batch> | null | undefined
): string {
  const name = batchIdentity(batch)
  const quoted = name ? `"${name}"` : tx('this batch')

  if (batch?.status === 'fermenting') {
    return (
      (name ? tx('{0} is fermenting right now.', [quoted]) : tx('This batch is fermenting right now.')) +
      '\n\n' +
      tx(
        'Delete {0} anyway? Its fermentation readings, notes and tasks are deleted with it, and this cannot be undone.',
        [quoted]
      )
    )
  }
  return tx('Are you sure you want to delete {0}? This action cannot be undone.', [quoted])
}
