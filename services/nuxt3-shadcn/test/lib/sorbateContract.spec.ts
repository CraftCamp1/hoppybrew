/**
 * What a sorbate is, by the name of an additive: the backend's rule
 * (docs/beverage-types.md).
 *
 * `services/backend/tests/fixtures/sorbate_contract.json` holds the pattern
 * and names that are and are not a sorbate. The backend's
 * `tests/test_modules/test_sorbate_contract.py` holds `modules/must.py` to
 * that file; this holds `lib/finishing.ts` to the same file. The server
 * decides whether a cider counts as stabilised (`finishing.sorbate`); the
 * Stabilise step uses the pattern only to stop offering sorbate to a batch
 * that has it, and the two must not disagree.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { SORBATE_PATTERN, STABILISERS, isSorbate } from '@/lib/finishing'

const CONTRACT = JSON.parse(
  readFileSync(resolve(__dirname, '../../../backend/tests/fixtures/sorbate_contract.json'), 'utf-8')
) as { pattern: string; sorbate: string[]; not_sorbate: string[] }

describe('the sorbate rule', () => {
  it("is the contract's pattern", () => {
    expect(SORBATE_PATTERN).toBe(CONTRACT.pattern)
  })

  it.each(CONTRACT.sorbate)('recognises %j', (name) => {
    expect(isSorbate(name)).toBe(true)
  })

  it.each(CONTRACT.not_sorbate)('does not take %j for one', (name) => {
    expect(isSorbate(name)).toBe(false)
  })

  it('takes no name for none', () => {
    expect(isSorbate(null)).toBe(false)
    expect(isSorbate(undefined)).toBe(false)
  })

  it('is what the Stabilise step matches its sorbate by', () => {
    const sorbate = STABILISERS.find((treatment) => treatment.key === 'sorbate')!
    expect(sorbate.match.source).toBe(CONTRACT.pattern)
    expect(sorbate.match.flags).toBe('i')
    // What the step offers is itself recognised, so it is offered once.
    expect(isSorbate(sorbate.name)).toBe(true)
    expect(STABILISERS.filter((treatment) => isSorbate(treatment.name))).toHaveLength(1)
  })
})
