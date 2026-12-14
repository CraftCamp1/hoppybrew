/**
 * An empty number box is sent as null, not "" (#626).
 */
import { describe, expect, it } from 'vitest'

import { blankNumbersToNull } from '@/lib/blankNumbers'

interface Row {
  name: string
  notes: string
  tun_volume: number | string | null
  evap_rate?: number | string | null
  ph: number | string | null
}

describe('blankNumbersToNull', () => {
  it('turns an empty or spaces-only number box into null', () => {
    const row: Row = { name: 'Pot', notes: '', tun_volume: '', ph: '  ' }
    expect(blankNumbersToNull(row, ['tun_volume', 'ph'])).toEqual({
      name: 'Pot', notes: '', tun_volume: null, ph: null,
    })
  })

  it('leaves numbers, zero, null, a missing key and the keys not named alone', () => {
    const row: Row = { name: '', notes: '', tun_volume: 0, ph: null }
    const out = blankNumbersToNull(row, ['tun_volume', 'ph', 'evap_rate'])
    expect(out).toEqual({ name: '', notes: '', tun_volume: 0, ph: null })
    expect(out).not.toHaveProperty('evap_rate')
    // A number the server sent as text ("15.00" from a DECIMAL) is a number.
    expect(blankNumbersToNull({ ...row, tun_volume: '15.00' }, ['tun_volume']).tun_volume).toBe('15.00')
  })

  it('returns a copy and leaves the form as it was', () => {
    const row: Row = { name: 'Pot', notes: '', tun_volume: '', ph: 5.4 }
    const out = blankNumbersToNull(row, ['tun_volume'])
    expect(out).not.toBe(row)
    expect(row.tun_volume).toBe('')
  })

  it('is what makes the request body say null', () => {
    const body = JSON.stringify(blankNumbersToNull({ tun_volume: '' as number | string }, ['tun_volume']))
    expect(body).toBe('{"tun_volume":null}')
  })
})
