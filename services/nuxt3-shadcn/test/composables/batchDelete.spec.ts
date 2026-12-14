/**
 * The question asked before a batch is deleted from its own page (#497).
 */
import { describe, expect, it } from 'vitest'
import { batchDeleteConfirmation } from '@/composables/batchDelete'

describe('batchDeleteConfirmation', () => {
  it('names the batch the way the header does, not as the placeholder "Batch"', () => {
    const question = batchDeleteConfirmation({
      batch_name: 'Batch',
      batch_number: '32',
      status: 'conditioning',
      recipe: { name: 'Tripel Westmalle' } as any,
    })
    expect(question).toBe(
      'Are you sure you want to delete "Tripel Westmalle (batch #32)"? This action cannot be undone.'
    )
  })

  it('says a fermenting batch is fermenting, and names it twice', () => {
    const question = batchDeleteConfirmation({
      batch_name: 'First Light',
      batch_number: '23',
      status: 'fermenting',
    })
    expect(question).toContain('"First Light (batch #23)" is fermenting right now.')
    expect(question).toContain('Delete "First Light (batch #23)" anyway?')
    expect(question).toContain('cannot be undone')
  })

  it.each(['planning', 'brewing', 'conditioning', 'packaging', 'complete', 'archived'])(
    'asks the ordinary question for a %s batch',
    (status) => {
      expect(
        batchDeleteConfirmation({ batch_name: 'Mild', batch_number: '3', status: status as any })
      ).toMatch(/^Are you sure you want to delete "Mild \(batch #3\)"\?/)
    }
  )

  it('still makes sense with nothing to name the batch by', () => {
    expect(batchDeleteConfirmation({ status: 'fermenting' })).toMatch(
      /^This batch is fermenting right now\.\n\nDelete this batch anyway\?/
    )
    expect(batchDeleteConfirmation(null)).toBe(
      'Are you sure you want to delete this batch? This action cannot be undone.'
    )
  })
})
