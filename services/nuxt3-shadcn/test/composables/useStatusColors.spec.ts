import { describe, it, expect } from 'vitest'
import useStatusColors, { getBatchStatusColor } from '@/composables/useStatusColors'
import { labelContrast } from '../theme/classColours'

const FILLS = {
  planning: 'bg-stage-planning',
  brewing: 'bg-stage-brewing',
  fermenting: 'bg-stage-fermenting',
  conditioning: 'bg-stage-conditioning',
  packaging: 'bg-stage-packaging',
  complete: 'bg-stage-complete',
  archived: 'bg-neutral',
}

describe('getBatchStatusColor', () => {
  it.each(Object.entries(FILLS))('gives %s its stage colour, %s', (status, fill) => {
    expect(getBatchStatusColor(status).split(' ')).toContain(fill)
  })

  // #180, #719: the label reaches WCAG AA in both themes.
  it.each(Object.keys(FILLS))('the %s label reads at 4.5:1 on its fill', (status) => {
    expect(labelContrast(getBatchStatusColor(status), 'light')).toBeGreaterThanOrEqual(4.5)
    expect(labelContrast(getBatchStatusColor(status), 'dark')).toBeGreaterThanOrEqual(4.5)
  })

  it('falls back to neutral for unknown or empty statuses', () => {
    expect(getBatchStatusColor('not-a-status')).toBe(getBatchStatusColor('archived'))
    expect(getBatchStatusColor('')).toBe(getBatchStatusColor('archived'))
  })
})

describe('useStatusColors', () => {
  it('exposes getBatchStatusColor', () => {
    const { getBatchStatusColor: fn } = useStatusColors()
    expect(fn('brewing')).toBe(getBatchStatusColor('brewing'))
  })
})
