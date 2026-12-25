/**
 * One definition of how a batch is named on screen (found in review).
 *
 * `batches.batch_name` is not an identity. The 2026-04-21 Brewfather import
 * stored the literal string **"Batch"** as the name of **31 of live's 34
 * batches**, so a sentence built from it alone -- "Batch will be archived." --
 * cannot tell one batch from another. That is a problem anywhere, and a real
 * one in a confirmation for a terminal action, where identifying the batch is
 * the entire reason the confirmation exists.
 *
 * What a brewer actually reads a batch by is what the page header already
 * shows underneath the name: the recipe and the batch number. So that is what
 * this returns, and `BatchHeader.vue` and the archive confirmation both call
 * it rather than each formatting their own -- the two cannot drift apart if
 * there is only one.
 *
 * Examples:
 *
 *   { batch_name: 'Batch', recipe: { name: 'Abbey Tripel' }, batch_number: 32 }
 *     -> 'Abbey Tripel (batch #32)'
 *   { batch_name: 'First Light', recipe: { name: 'American IPA 50l' }, batch_number: 23 }
 *     -> 'First Light (batch #23)'
 *   { batch_name: 'Batch', batch_number: 7 }     -> 'Batch #7'
 *   { }                                           -> null
 *
 * The number is parenthesised rather than set off by a comma, so the result
 * drops into a sentence without one. "Abbey Tripel, batch #32 will be
 * archived." wants a closing comma that "First Light will be archived."
 * must not have, and a rule that has to know whether it is in the middle of a
 * clause is a rule that will be got wrong somewhere.
 */
import type { Batch } from '@/composables/useBatches'
import { tx } from '@/lib/translate'

/**
 * The name the Brewfather import gave 31 of 34 live batches.
 *
 * Matched as the bare word, case-insensitively, after trimming -- so a name
 * somebody chose, like "Batch 001" or "Batch of doom", is still their name and
 * is kept. Only the generic placeholder is stepped over.
 */
const GENERIC_BATCH_NAME = 'batch'

/** A `batch_name` worth showing, or null when it is blank or the placeholder. */
function chosenName(batch: Partial<Batch> | null | undefined): string | null {
  const name = String(batch?.batch_name ?? '').trim()
  if (!name) return null
  if (name.toLowerCase() === GENERIC_BATCH_NAME) return null
  return name
}

/**
 * How this batch should be named in a sentence, or null when nothing is known.
 *
 * Null rather than a placeholder string, so each caller decides its own
 * fallback wording in its own voice -- the confirmation says "This batch", the
 * header says nothing at all.
 */
export function batchIdentity(
  batch: Partial<Batch> | null | undefined
): string | null {
  if (!batch) return null

  // The brewer's own name for it, else the recipe it was brewed from. Both
  // are better than "Batch", and the recipe is what the header's subtitle
  // leads with.
  const name = chosenName(batch) || batch.recipe?.name?.trim() || null

  const number = batch.batch_number
  const numbered =
    number === null || number === undefined || String(number).trim() === ''
      ? null
      : tx('batch #{0}', [number])

  if (name && numbered) return `${name} (${numbered})`
  if (name) return name
  // Capitalised, because with no name it starts the sentence.
  if (numbered) return tx('Batch #{0}', [number])
  return null
}

/**
 * The batch's title, for a place that has room for a subtitle underneath.
 *
 * The same rule as `batchIdentity` about what counts as a real name, without
 * the batch number -- `BatchHeader` already has the number, the recipe and the
 * volume on the line below, and repeating it in the title says nothing twice.
 *
 * It exists so the page stops titling 31 of live's 34 batches "Batch": the
 * header falls back to the recipe, which is what a brewer calls that beer.
 */
export function batchDisplayName(
  batch: Partial<Batch> | null | undefined
): string | null {
  if (!batch) return null
  const name = chosenName(batch) || batch.recipe?.name?.trim() || null
  if (name) return name
  const number = batch.batch_number
  if (number === null || number === undefined || String(number).trim() === '') {
    return null
  }
  return tx('Batch #{0}', [number])
}

/** Whether `batchDisplayName` fell back to the recipe rather than a real name. */
export function titleIsRecipeName(
  batch: Partial<Batch> | null | undefined
): boolean {
  if (!batch?.recipe?.name) return false
  return !chosenName(batch)
}

/**
 * The " #7" a list writes after a batch's name, or '' when the name already
 * ends with that number: the demo batches are called "[Demo] German Pilsner
 * #1", and the dashboard showed "[Demo] German Pilsner #1 #1" (2.1.1).
 */
export function batchNumberSuffix(
  name: string | null | undefined,
  number: number | string | null | undefined
): string {
  if (number === null || number === undefined || String(number).trim() === '') return ''
  const n = String(number).trim()
  const escaped = n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  if (new RegExp(`#\\s*0*${escaped}\\s*$`).test(String(name ?? ''))) return ''
  return ` #${n}`
}

export const useBatchLabel = () => ({
  batchIdentity,
  batchDisplayName,
  titleIsRecipeName,
})
