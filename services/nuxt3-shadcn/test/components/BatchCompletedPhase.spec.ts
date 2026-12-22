/**
 * The complete and archived phase card (T7d).
 *
 * The card was 37 lines: "Completed phase component - placeholder for now"
 * above an Archive button. So the end of a brew -- the tasting notes, the
 * rating, the final numbers -- was the one thing the app never showed, on 30
 * of live's 34 batches, with ten of the brewer's own tasting notes sitting unread
 * in `brewfather_data` since April.
 *
 * What these tests hold down:
 *
 *  1. The tasting record is **shown**, and a missing one reads "not recorded"
 *     rather than 0 out of 100.
 *  2. Archive is **behind a confirmation** that names the batch, and
 *     cancelling emits nothing.
 *  3. Archive is **absent**, not disabled, on a batch that is already
 *     archived -- which is also a batch the status endpoint would refuse,
 *     because `archived` is terminal.
 *  4. The record stays **editable on an archived batch**: 8 of live's 10
 *     tasting notes are on archived batches, and opening the last bottle of a
 *     2021 beer is exactly when one gets written.
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import BatchCompletedPhase from '@/components/batch/BatchCompletedPhase.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import type { WorkflowHistoryEntry } from '@/composables/useBatches'

const stubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  // Radix portals its content to document.body, where `wrapper.find` cannot
  // see it. These keep the confirmation's markup inline and findable.
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogContent: {
    template: '<div data-testid="archive-dialog"><slot /></div>',
  },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<h2><slot /></h2>' },
  AlertDialogDescription: { template: '<p><slot /></p>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  // The sheet has its own spec; it is not what these tests are about.
  BatchTasteSheet: true,
  // The results now include the wort card, whose volumes sheet is a dialog
  // too; it has its own spec.
  BatchBrewVolumesSheet: true,
  Icon: true,
}

const mountCard = (batch: any, history: WorkflowHistoryEntry[] = []) =>
  mount(BatchCompletedPhase, {
    props: { batch, history },
    global: { stubs },
  })

/** Live batch 2: `complete`, a tasting note and a rating of 100. */
const COMPLETE_WITH_TASTING = {
  id: 2,
  batch_name: 'Citra Pale Ale',
  status: 'complete',
  packaging_date: '2021-06-01',
  measured_abv: 5.6,
  carbonation_method: 'forced',
  taste_notes: 'People tend to say it is a bit bitter, but I like it.',
  taste_rating: 100,
}

/** A batch that finished with nothing written down about how it tasted. */
const COMPLETE_WITHOUT_TASTING = {
  id: 34,
  batch_name: 'Nameless Bitter',
  status: 'complete',
}

/** Live batch 13: archived, a note and no rating (`tasteRating: null`). */
const ARCHIVED_NOTE_ONLY = {
  id: 13,
  batch_name: 'Cloudy Wheat',
  status: 'archived',
  packaging_date: '2021-09-14',
  measured_abv: 4.8,
  carbonation_method: 'priming',
  taste_notes: 'Due to the excessive amount of yeast, the beer is cloudy.',
  taste_rating: null as number | null,
}

describe('BatchCompletedPhase (T7d)', () => {
  it('shows the record instead of a placeholder', () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    expect(wrapper.text()).not.toContain('placeholder')
    // The final numbers, through the one component that owns them.
    expect(wrapper.find('[data-testid="packaging-record"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('5.6%')
  })

  it('shows the flavours as chips, and nothing when there are none', () => {
    const wrapper = mountCard({ ...COMPLETE_WITHOUT_TASTING, taste_flavours: ['soapy', 'biscuit'] })
    const chips = wrapper.find('[data-testid="flavour-chips"]').findAll('li')
    expect(chips.map((chip) => chip.find('button').attributes('title'))).toEqual(['About Soap', 'About Biscuit'])
    // The fault says so in words, not only with an icon.
    expect(chips[0].text()).toContain('A fault')
    expect(wrapper.find('[data-testid="open-taste-sheet"]').text()).toContain('Edit tasting')
    expect(mountCard(COMPLETE_WITH_TASTING).find('[data-testid="flavour-chips"]').exists()).toBe(false)
  })

  it('lets a viewer read the tasting but not edit it', async () => {
    const { user } = useCurrentUser()
    const before = user.value
    user.value = { id: 9, username: 'guest', role: 'viewer' } as any
    const wrapper = mountCard({ ...COMPLETE_WITH_TASTING, taste_flavours: ['orange'] })
    expect(wrapper.find('[data-testid="flavour-chip-orange"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="open-taste-sheet"]').exists()).toBe(false)
    user.value = before
  })

  it('shows the tasting notes and the rating out of 100', () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    expect(wrapper.find('[data-testid="taste-notes-text"]').text()).toContain(
      'a bit bitter'
    )
    const rating = wrapper.find('[data-testid="taste-rating-panel"]')
    expect(rating.exists()).toBe(true)
    expect(rating.text()).toContain('100')
    expect(rating.text()).toContain('/ 100')
  })

  it('reads "not recorded" rather than 0 when nothing was written', () => {
    const wrapper = mountCard(COMPLETE_WITHOUT_TASTING)

    // No rating panel at all: a beer nobody has rated has not been rated 0.
    expect(wrapper.find('[data-testid="taste-rating-panel"]').exists()).toBe(
      false
    )
    expect(wrapper.find('[data-testid="taste-notes-text"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('not recorded')
    expect(wrapper.text()).not.toContain('0 / 100')
    // And the edit action invites the first one rather than offering to edit
    // nothing.
    expect(wrapper.find('[data-testid="open-taste-sheet"]').text()).toContain(
      'Add a tasting'
    )
  })

  it('shows a note with no rating without inventing one', () => {
    // 2 of live's 10 notes have no rating: ids 13 and 22.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)

    expect(wrapper.find('[data-testid="taste-notes-text"]').text()).toContain(
      'cloudy'
    )
    expect(wrapper.find('[data-testid="taste-rating-panel"]').exists()).toBe(
      false
    )
  })

  it('offers to edit an existing tasting record on an archived batch', () => {
    // `archived` is terminal for the status machine. That is not the same as
    // the record being frozen: 28 of live's 34 batches are archived and 8 of
    // the 10 tasting notes are on them.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)

    const button = wrapper.find('[data-testid="open-taste-sheet"]')
    expect(button.exists()).toBe(true)
    expect(button.text()).toContain('Edit tasting')
    expect(button.attributes('disabled')).toBeUndefined()
  })

  // ── the confirmation ──────────────────────────────────────────────────────

  it('does not archive on one tap', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')

    // The confirmation is up and nothing has been emitted yet.
    expect(wrapper.emitted('archive-batch')).toBeUndefined()
    expect(wrapper.find('[data-testid="archive-confirm"]').exists()).toBe(true)
  })

  it('names the batch in the confirmation', () => {
    // A confirmation that does not say what it is about is one nobody reads.
    const wrapper = mountCard(COMPLETE_WITH_TASTING)
    const dialog = wrapper.find('[data-testid="archive-dialog"]')

    expect(dialog.text()).toContain('Citra Pale Ale')
    expect(dialog.text()).toContain('no way to bring it back')
  })

  it('still names the batch when batch_name is the import placeholder', () => {
    // **31 of live's 34 batches are called "Batch"** -- that is what the
    // 2026-04-21 Brewfather import stored. So the first version of this
    // dialog read "Batch will be archived." on almost every beer in the app,
    // in the one dialog whose whole reason to exist is making sure you
    // archive the batch you meant (found in review).
    const wrapper = mountCard({
      id: 32,
      batch_name: 'Batch',
      batch_number: 32,
      recipe: { name: 'Tripel Westmalle' },
      status: 'complete',
    })

    const text = wrapper.find('[data-testid="archive-dialog-text"]').text()
    expect(text).toContain('Tripel Westmalle')
    expect(text).toContain('batch #32')
    expect(text).not.toMatch(/^Batch will be archived/)
  })

  it('falls back to its own wording when nothing identifies the batch', () => {
    const wrapper = mountCard({ id: 99, status: 'complete' })

    expect(wrapper.find('[data-testid="archive-dialog-text"]').text()).toContain(
      'This batch will be archived'
    )
  })

  it('archives once the confirmation is accepted', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')
    await wrapper.find('[data-testid="archive-confirm"]').trigger('click')

    expect(wrapper.emitted('archive-batch')).toHaveLength(1)
  })

  it('writes nothing when the confirmation is cancelled', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')
    await wrapper.find('[data-testid="archive-cancel"]').trigger('click')

    expect(wrapper.emitted('archive-batch')).toBeUndefined()
    // And the Archive button is still there, because nothing happened.
    expect(wrapper.find('[data-testid="open-archive-confirm"]').exists()).toBe(
      true
    )
  })

  // ── a finished batch is not asked to do anything ──────────────────────────

  it('offers no archive action on a batch that is already archived', () => {
    // It used to, and pressing it routed through the status endpoint and came
    // back 400: `archived` is terminal and has no transitions out of it at
    // all. T7d point 5.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)

    expect(wrapper.find('[data-testid="open-archive-confirm"]').exists()).toBe(
      false
    )
    expect(wrapper.find('[data-testid="archived-note"]').text()).toContain(
      'cannot be moved back'
    )
  })

  it('dates the archive from the workflow history when there is a row', () => {
    const history = [
      {
        id: '1',
        batch_id: '13',
        from_status: 'complete',
        to_status: 'archived',
        changed_at: '2026-10-21T09:15:00',
      },
    ] as WorkflowHistoryEntry[]

    const wrapper = mountCard(ARCHIVED_NOTE_ONLY, history)

    expect(wrapper.find('[data-testid="archived-note"]').text()).toContain(
      '21 Oct 2026'
    )
  })

  it('says it is archived without a date when there is no history row', () => {
    // Live's state for all 28 archived batches: there is no `-> archived` row
    // anywhere in the table, and this task deliberately adds no column for
    // one. Nothing shown beats a date nobody recorded.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)
    const note = wrapper.find('[data-testid="archived-note"]').text()

    expect(note).toContain('This batch is archived')
    expect(note).not.toContain('since')
  })

  it('describes the phase in the past tense', () => {
    // The packaged card's "is carbonating" on a 2021 batch was the same
    // mistake in the other direction.
    expect(
      mountCard(COMPLETE_WITH_TASTING).find('[data-testid="taste-headline"]').text()
    ).toBe('What this beer tasted like, and what you gave it.')
    expect(
      mountCard(COMPLETE_WITHOUT_TASTING)
        .find('[data-testid="taste-headline"]')
        .text()
    ).toContain('No tasting recorded yet')
  })
})
