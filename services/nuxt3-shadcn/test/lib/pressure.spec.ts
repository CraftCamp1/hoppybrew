/**
 * Pressure in psi and bar, everywhere (owner, 12 Dec 2026: "both pressure
 * types everywhere, psi and bar").
 *
 * Storage stays as it is -- a profile step and a keg in psi, a gauge reading
 * in bar -- and every place that shows or takes a pressure goes through
 * `lib/pressure`: one wording ("10 psi (0.69 bar)"), one conversion
 * (1 bar = 14.5038 psi), psi to at most 1 decimal, bar to 2.
 */
import { describe, expect, it } from 'vitest'

import {
  PSI_PER_BAR,
  barToPsi,
  formatBar,
  formatPressure,
  formatPressureFromBar,
  formatPsi,
  pressureInputText,
  psiToBar,
  storedPressure,
} from '@/lib/pressure'

describe('the conversion', () => {
  it('is 1 bar = 14.5038 psi, both ways', () => {
    expect(PSI_PER_BAR).toBe(14.5038)
    expect(barToPsi(1)).toBeCloseTo(14.5038, 6)
    expect(psiToBar(14.5038)).toBeCloseTo(1, 6)
    expect(psiToBar(barToPsi(0.83))).toBeCloseTo(0.83, 9)
  })

  it('keeps missing missing and never invents a zero', () => {
    expect(psiToBar(null)).toBeNull()
    expect(barToPsi(undefined)).toBeNull()
    expect(psiToBar(Number.NaN)).toBeNull()
  })
})

describe('formatPsi and formatBar', () => {
  it('shows psi with up to 1 decimal and no trailing .0', () => {
    expect(formatPsi(10)).toBe('10 psi')
    expect(formatPsi(10.8)).toBe('10.8 psi')
    expect(formatPsi(11.86)).toBe('11.9 psi')
    expect(formatPsi(14.96)).toBe('15 psi')
    expect(formatPsi(0)).toBe('0 psi')
  })

  it('shows bar with 2 decimals', () => {
    expect(formatBar(0.7)).toBe('0.70 bar')
    expect(formatBar(0.689476)).toBe('0.69 bar')
    expect(formatBar(2)).toBe('2.00 bar')
    expect(formatBar(0)).toBe('0.00 bar')
  })
})

describe('formatPressure (from psi)', () => {
  it('says psi first, then bar in brackets, by default', () => {
    expect(formatPressure(10)).toBe('10 psi (0.69 bar)')
    expect(formatPressure(12)).toBe('12 psi (0.83 bar)')
    expect(formatPressure(10.8)).toBe('10.8 psi (0.74 bar)')
  })

  it('says bar first when that is the preference', () => {
    expect(formatPressure(10, 'bar')).toBe('0.69 bar (10 psi)')
  })

  it('reads a numeric string, as a DECIMAL column arrives', () => {
    expect(formatPressure('15.00')).toBe('15 psi (1.03 bar)')
  })

  it('is null for no pressure, so the caller decides what an empty cell says', () => {
    expect(formatPressure(null)).toBeNull()
    expect(formatPressure(undefined)).toBeNull()
    expect(formatPressure('')).toBeNull()
    expect(formatPressure('abc')).toBeNull()
  })

  it('shows a real zero, which is a valve wide open, not "no pressure"', () => {
    expect(formatPressure(0)).toBe('0 psi (0.00 bar)')
  })
})

describe('formatPressureFromBar (a gauge reading)', () => {
  it('converts the bar reading and words it the same way', () => {
    expect(formatPressureFromBar(0.7)).toBe('10.2 psi (0.70 bar)')
    expect(formatPressureFromBar(0.7, 'bar')).toBe('0.70 bar (10.2 psi)')
    expect(formatPressureFromBar(null)).toBeNull()
  })
})

describe('the shared input: what the box shows', () => {
  it('shows the stored value when the box is in the stored unit', () => {
    expect(pressureInputText(10, 'psi', 'psi')).toBe('10')
    expect(pressureInputText(10.25, 'psi', 'psi')).toBe('10.25')
    expect(pressureInputText('15.00', 'psi', 'psi')).toBe('15')
    expect(pressureInputText(0.7, 'bar', 'bar')).toBe('0.7')
  })

  it('converts into the other unit, psi to 2 decimals and bar to 3 at most', () => {
    expect(pressureInputText(10, 'psi', 'bar')).toBe('0.689')
    expect(pressureInputText(0.7, 'bar', 'psi')).toBe('10.15')
    expect(pressureInputText(1, 'bar', 'psi')).toBe('14.5')
  })

  it('is an empty box for nothing stored', () => {
    expect(pressureInputText(null, 'psi', 'bar')).toBe('')
    expect(pressureInputText('', 'bar', 'psi')).toBe('')
    expect(pressureInputText(undefined, 'psi', 'psi')).toBe('')
  })
})

describe('the shared input: what is stored from what was typed', () => {
  it('stores a value typed in the stored unit unchanged', () => {
    expect(storedPressure('10', 'psi', 'psi')).toBe(10)
    expect(storedPressure('0.7', 'bar', 'bar')).toBe(0.7)
  })

  it('converts a value typed in the other unit, psi to 2 decimals, bar to 4', () => {
    // A profile step (psi column) typed in bar.
    expect(storedPressure('0.83', 'bar', 'psi')).toBe(12.04)
    // A gauge reading (bar column) typed in psi: 4 decimals, so 30 psi
    // comes back as 30 psi and not 29.99.
    expect(storedPressure('10', 'psi', 'bar')).toBe(0.6895)
    expect(storedPressure('30', 'psi', 'bar')).toBe(2.0684)
  })

  it('takes a decimal comma, as a Slovak or Danish keyboard types it', () => {
    expect(storedPressure('0,7', 'bar', 'bar')).toBe(0.7)
  })

  it('is null for an empty or unreadable box', () => {
    expect(storedPressure('', 'psi', 'psi')).toBeNull()
    expect(storedPressure('  ', 'bar', 'psi')).toBeNull()
    expect(storedPressure('abc', 'bar', 'psi')).toBeNull()
  })

  it('round-trips: what is stored shows again as what was typed', () => {
    for (const typed of ['0.5', '0.83', '1.2', '2.4']) {
      const psi = storedPressure(typed, 'bar', 'psi')
      expect(pressureInputText(psi, 'psi', 'bar')).toBe(typed)
    }
    for (const typed of ['5', '10.8', '15', '30']) {
      const bar = storedPressure(typed, 'psi', 'bar')
      expect(pressureInputText(bar, 'bar', 'psi')).toBe(typed)
    }
  })
})
