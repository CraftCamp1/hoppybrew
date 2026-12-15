/**
 * How a batch is named on screen.
 *
 * `batches.batch_name` is not an identity. The 2026-04-21 Brewfather import
 * stored the literal string "Batch" as the name of **31 of live's 34
 * batches**, so anything built from it alone cannot tell one batch from
 * another -- which the archive confirmation demonstrated by reading "Batch
 * will be archived." in the one dialog whose whole reason to exist is making
 * sure you archive the batch you meant.
 *
 * One rule, in one file, used by the page header and the confirmation.
 */
import { describe, it, expect } from 'vitest'
import {
  batchNumberSuffix,
  batchDisplayName,
  batchIdentity,
  titleIsRecipeName,
} from '@/composables/useBatchLabel'

/** An imported batch: the generic name, a real recipe behind it. */
const IMPORTED = {
  batch_name: 'Batch',
  batch_number: 32,
  recipe: { name: 'Abbey Tripel' },
}

/** A batch whose name the brewer actually chose. */
const NAMED = {
  batch_name: 'First Light',
  batch_number: 23,
  recipe: { name: 'American IPA 50l' },
}

describe('batchIdentity', () => {
  it('names the recipe and number when the name is the import placeholder', () => {
    expect(batchIdentity(IMPORTED as any)).toBe('Abbey Tripel (batch #32)')
  })

  it('keeps a name the brewer chose', () => {
    expect(batchIdentity(NAMED as any)).toBe('First Light (batch #23)')
  })

  it('only steps over the bare word, not a name that contains it', () => {
    // "Batch 001" is somebody's name for a batch; "Batch" is what the importer
    // wrote when it had nothing.
    expect(
      batchIdentity({ batch_name: 'Batch 001', batch_number: 1 } as any)
    ).toBe('Batch 001 (batch #1)')
    expect(
      batchIdentity({ batch_name: '  batch  ', batch_number: 1, recipe: { name: 'Stout' } } as any)
    ).toBe('Stout (batch #1)')
  })

  it('falls back to the number alone, capitalised to start a sentence', () => {
    expect(batchIdentity({ batch_name: 'Batch', batch_number: 7 } as any)).toBe(
      'Batch #7'
    )
  })

  it('is null when nothing identifies the batch', () => {
    // Null rather than a placeholder, so each caller picks its own wording.
    expect(batchIdentity({} as any)).toBeNull()
    expect(batchIdentity(null)).toBeNull()
    expect(batchIdentity({ batch_name: '   ' } as any)).toBeNull()
  })

  it('handles a batch number of 0 rather than dropping it', () => {
    // `0` is falsy, and the obvious `if (number)` would have lost it.
    expect(batchIdentity({ batch_number: 0, recipe: { name: 'Mild' } } as any)).toBe(
      'Mild (batch #0)'
    )
  })
})

describe('batchDisplayName', () => {
  it('drops the number, because the header already shows it below', () => {
    expect(batchDisplayName(IMPORTED as any)).toBe('Abbey Tripel')
    expect(batchDisplayName(NAMED as any)).toBe('First Light')
  })

  it('stops the page being titled "Batch" for 31 of 34 live batches', () => {
    expect(batchDisplayName(IMPORTED as any)).not.toBe('Batch')
  })

  it('falls back to the number when there is no recipe either', () => {
    expect(batchDisplayName({ batch_name: 'Batch', batch_number: 7 } as any)).toBe(
      'Batch #7'
    )
    expect(batchDisplayName({} as any)).toBeNull()
  })
})

describe('titleIsRecipeName', () => {
  it('is true only when the title fell through to the recipe', () => {
    // The header uses this to avoid printing the recipe twice on one line.
    expect(titleIsRecipeName(IMPORTED as any)).toBe(true)
    expect(titleIsRecipeName(NAMED as any)).toBe(false)
    expect(titleIsRecipeName({ batch_name: 'Batch', batch_number: 7 } as any)).toBe(
      false
    )
  })
})

describe('batchNumberSuffix (2.1.1)', () => {
  it('adds the number after a name that does not end with it', () => {
    expect(batchNumberSuffix('Pale Ale', 3)).toBe(' #3')
    expect(batchNumberSuffix('Batch #1', 11)).toBe(' #11')
    expect(batchNumberSuffix('Pale Ale #11', 1)).toBe(' #1')
  })

  it('adds nothing when the name already ends with it', () => {
    expect(batchNumberSuffix('[Demo] German Pilsner #1', 1)).toBe('')
    expect(batchNumberSuffix('Stout # 7 ', '7')).toBe('')
    expect(batchNumberSuffix('Stout #07', 7)).toBe('')
  })

  it('adds nothing with no number', () => {
    expect(batchNumberSuffix('Pale Ale', null)).toBe('')
    expect(batchNumberSuffix('Pale Ale', undefined)).toBe('')
    expect(batchNumberSuffix('Pale Ale', '')).toBe('')
  })
})
