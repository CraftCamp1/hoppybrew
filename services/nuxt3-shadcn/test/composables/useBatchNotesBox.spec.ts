/**
 * The batch notes box (#403, T8).
 *
 * The box on the planning card saved into nothing: `BatchUpdate` had no
 * `notes` field, pydantic drops what it does not declare, so the request
 * returned 200 and the next load showed an empty box. `0069`/`0070` give it a
 * column; these are the client-side rules that make it behave once it has one.
 *
 * Tested through `useBatchNotesBox` rather than by mounting
 * `BatchPlanningPhase.vue` -- 4800 lines with a dozen fetches in `onMounted`,
 * which is exactly why the rules were extracted. What is asserted is the
 * payload that actually reaches `emit('update-batch', ...)` and the text that
 * actually ends up in the box.
 */

import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import {
  useBatchNotesBox,
  type NotesBoxBatch,
} from '@/composables/useBatchNotesBox'

function box(initial: NotesBoxBatch | null = { id: 7, notes: null }) {
  const batch = ref<NotesBoxBatch | null>(initial)
  const onSave = vi.fn()
  return { batch, onSave, ...useBatchNotesBox(batch, onSave) }
}

describe('the notes box loads what was saved', () => {
  it('starts empty when the batch has no note', () => {
    const { text, saved } = box()

    expect(text.value).toBe('')
    expect(saved.value).toBe('')
  })

  it('starts with the stored note', () => {
    // The half of #403 that was visible: this was always empty, because
    // `notes` never came back from the API.
    const { text } = box({ id: 7, notes: 'Forgot the Irish moss.' })

    expect(text.value).toBe('Forgot the Irish moss.')
  })

  it('follows the batch when a refetch brings a new note', async () => {
    const { batch, text } = box()

    batch.value = { id: 7, notes: 'Arrived from the server.' }
    await nextTick()

    expect(text.value).toBe('Arrived from the server.')
  })
})

describe('the notes box does not eat an unsaved edit', () => {
  it('keeps live text when the same batch is refetched', async () => {
    // The parent refetches after every save, and the box only saves on blur --
    // so text that has been typed and not blurred is live text.
    const { batch, text } = box({ id: 7, notes: 'Stored.' })
    text.value = 'Half-typed and not blurred yet'

    batch.value = { id: 7, notes: 'Stored.' }
    await nextTick()

    expect(text.value).toBe('Half-typed and not blurred yet')
  })

  it('replaces live text when the batch itself changes', async () => {
    // A different batch's note is a different note; showing batch 7's
    // half-typed text on batch 8 would be worse than losing the draft.
    const { batch, text } = box({ id: 7, notes: 'Seven.' })
    text.value = 'Draft on seven'

    batch.value = { id: 8, notes: 'Eight.' }
    await nextTick()

    expect(text.value).toBe('Eight.')
  })
})

describe('what the box writes', () => {
  it('sends the trimmed note', () => {
    const { text, flush, onSave } = box()
    text.value = '  pH 5.35 at mash in.  '

    flush()

    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onSave).toHaveBeenCalledWith('pH 5.35 at mash in.')
    // And the box shows what was stored, not what was typed.
    expect(text.value).toBe('pH 5.35 at mash in.')
  })

  it('sends null when the box is emptied, not an empty string', () => {
    // NULL is the one representation of "no note", the same rule
    // `0070._as_notes` applies to the import. An empty string would render as
    // a note that says nothing.
    const { text, flush, onSave } = box({ id: 7, notes: 'Delete me.' })
    text.value = ''

    flush()

    expect(onSave).toHaveBeenCalledWith(null)
  })

  it('sends null when the box holds only whitespace', () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'Delete me.' })
    text.value = '   \n  '

    flush()

    expect(onSave).toHaveBeenCalledWith(null)
    expect(text.value).toBe('')
  })

  it('writes nothing when nothing changed', () => {
    // Every blur used to fire a PUT. Harmless while the key was being
    // dropped; a pointless write and a pointless refetch now that it lands.
    const { flush, onSave } = box({ id: 7, notes: 'Unchanged.' })

    flush()
    flush()

    expect(onSave).not.toHaveBeenCalled()
  })

  it('writes nothing when only surrounding whitespace changed', () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'Unchanged.' })
    text.value = '  Unchanged.  '

    flush()

    expect(onSave).not.toHaveBeenCalled()
  })

  it('writes again after the note really changes', () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'First.' })

    text.value = 'Second.'
    flush()
    flush()
    text.value = 'Third.'
    flush()

    expect(onSave.mock.calls).toEqual([['Second.'], ['Third.']])
  })

  it('does not send an empty note for a batch that never had one', () => {
    // Opening the card and clicking away must not write anything at all --
    // least of all an empty string onto a column whose NULL means "no note".
    const { flush, onSave } = box()

    flush()

    expect(onSave).not.toHaveBeenCalled()
  })
})

describe('a missing batch', () => {
  it('starts empty rather than throwing', () => {
    const { text, saved } = box(null)

    expect(text.value).toBe('')
    expect(saved.value).toBe('')
  })
})
