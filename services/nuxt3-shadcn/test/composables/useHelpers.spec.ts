import { describe, it, expect } from 'vitest'
import { useFormatters } from '@/composables/useHelpers'

const { generateBatchName, formatDate, formatNumber } = useFormatters()

describe('useFormatters.formatNumber', () => {
  it('formats to one decimal by default', () => {
    expect(formatNumber(10)).toBe('10.0')
    expect(formatNumber(5.249)).toBe('5.2')
  })

  it('honours an explicit decimal count', () => {
    expect(formatNumber(3.14159, 2)).toBe('3.14')
    expect(formatNumber(5, 0)).toBe('5')
  })

  it('returns N/A for null/undefined (but formats 0)', () => {
    expect(formatNumber(undefined)).toBe('N/A')
    expect(formatNumber(null)).toBe('N/A')
    expect(formatNumber(0)).toBe('0.0')
  })
})

describe('useFormatters.formatDate', () => {
  it('returns N/A when no date is given', () => {
    expect(formatDate(undefined)).toBe('N/A')
    expect(formatDate('')).toBe('N/A')
  })

  it('formats an ISO date with the month as a word, in the locale asked for (2.1.1)', () => {
    // Use midday UTC so the local-timezone conversion can't shift the day.
    expect(formatDate('2024-03-15T12:00:00Z', 'en-GB')).toBe('15 Mar 2024')
    expect(formatDate('2024-03-15T12:00:00Z', 'en-US')).toBe('Mar 15, 2024')
    expect(formatDate('2024-03-15T12:00:00Z')).toContain('2024')
  })
})

describe('useFormatters.generateBatchName', () => {
  it('combines the recipe name with a date', () => {
    const name = generateBatchName('American IPA')
    expect(name.startsWith('American IPA - ')).toBe(true)
    expect(name).toMatch(/\d{2}\/\d{2}\/\d{4}$/)
  })
})
