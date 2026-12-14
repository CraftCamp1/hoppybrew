/**
 * `errorMessage` (#239): the typed stand-in for `catch (e: any) { e.message ||
 * 'fallback' }`, so the composables can catch `unknown` and say the same thing.
 */
import { describe, expect, it } from 'vitest'

import { errorMessage } from '@/lib/errors'

describe('errorMessage', () => {
  it("reads an Error's message", () => {
    expect(errorMessage(new Error('Stock item not found'), 'fallback')).toBe('Stock item not found')
    expect(errorMessage(new TypeError('Failed to fetch'), 'fallback')).toBe('Failed to fetch')
  })

  it('reads a plain object with a message, as e.message did', () => {
    expect(errorMessage({ message: 'from a test double' }, 'fallback')).toBe('from a test double')
  })

  it('falls back where e.message || fallback did', () => {
    // An Error whose message is empty, as e.message || fallback treated it.
    const blank = new Error('placeholder')
    blank.message = ''
    expect(errorMessage(blank, 'fallback')).toBe('fallback')
    expect(errorMessage({ message: 42 }, 'fallback')).toBe('fallback')
    expect(errorMessage('a string', 'fallback')).toBe('fallback')
    expect(errorMessage({}, 'fallback')).toBe('fallback')
  })

  it('survives null and undefined, where e.message threw inside the catch', () => {
    expect(errorMessage(null, 'fallback')).toBe('fallback')
    expect(errorMessage(undefined, 'fallback')).toBe('fallback')
  })
})
