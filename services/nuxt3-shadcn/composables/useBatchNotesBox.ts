/**
 * The batch notes box: what is typed, what is stored, and when to write (#403).
 *
 * Extracted from `BatchPlanningPhase.vue` rather than left inline, for one
 * reason: the component is 4800 lines with a dozen fetches in `onMounted`, so
 * the rules below -- which are the whole of the #403 fix on the client side --
 * could not be tested without standing all of that up. Here they are 60 lines
 * and `test/composables/useBatchNotesBox.spec.ts` pins every one of them.
 *
 * The rules:
 *
 * 1. **The box follows the batch, but never eats an edit.** The parent
 *    refetches after every save, and the card lives inside a `<KeepAlive>`
 *    that survives both that and a move to another batch -- so the box has to
 *    track the prop rather than read it once at setup. It only does so while
 *    the box is clean: the box saves on blur, so unsaved text is live text.
 *    A different batch always wins, because its note is a different note.
 * 2. **Trimmed, and empty means null.** NULL is the one representation of "no
 *    note", the same rule `0070._as_notes` applies to the Brewfather import.
 *    Two representations would force the card to render an empty string as
 *    something, and the house rule is that a missing value is never shown as a
 *    value.
 * 3. **Unchanged text writes nothing.** Every blur used to fire a `PUT`
 *    whether anything had been typed or not -- harmless while `BatchUpdate`
 *    was dropping the key, a pointless write and a pointless refetch now that
 *    it lands.
 */

import { ref, watch, type Ref } from 'vue'

/** The part of a batch this needs. */
export interface NotesBoxBatch {
  id?: string | number
  notes?: string | null
}

export interface BatchNotesBox {
  /** Bound to the textarea with `v-model`. */
  text: Ref<string>
  /** What the server last told us is stored. Exposed for assertions. */
  saved: Ref<string>
  /** Call on blur. Writes through `onSave` only when something changed. */
  flush: () => void
}

export function useBatchNotesBox(
  batch: Ref<NotesBoxBatch | null | undefined>,
  onSave: (notes: string | null) => void
): BatchNotesBox {
  const saved = ref<string>(batch.value?.notes ?? '')
  const text = ref<string>(saved.value)

  watch(
    () => [batch.value?.id, batch.value?.notes ?? ''] as const,
    ([id, incoming], previous) => {
      const switchedBatch = previous !== undefined && id !== previous[0]
      const isDirty = text.value !== saved.value
      saved.value = incoming
      if (switchedBatch || !isDirty) text.value = incoming
    }
  )

  function flush() {
    const typed = text.value.trim()
    if (typed === saved.value.trim()) return
    text.value = typed
    saved.value = typed
    onSave(typed || null)
  }

  return { text, saved, flush }
}
