/**
 * The pure helpers behind Settings > External Devices (#66 split of
 * pages/settings.vue): the form, the request body, and the per-device labels.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  deviceBatchLabel,
  deviceFormFor,
  deviceForwardLabel,
  deviceLastSeenLabel,
  devicePayloadFrom,
  emptyDeviceForm,
  forwardClock,
} from '@/composables/deviceSettings'
import type { Device } from '@/composables/useDevices'

const device = (overrides: Partial<Device> = {}): Device => ({
  id: 3,
  name: 'Red iSpindel',
  device_type: 'ispindel',
  description: 'In the fermenter',
  batch_id: 34,
  has_token: true,
  has_brewfather_url: false,
  is_active: true,
  configuration: { gravity_unit: 'plato' },
  ...overrides,
})

afterEach(() => {
  vi.useRealTimers()
})

describe('the device form', () => {
  it('opens empty as an active iSpindel reporting SG into no batch', () => {
    expect(emptyDeviceForm()).toEqual({
      name: '',
      device_type: 'ispindel',
      description: '',
      batch_id: 'none',
      gravity_unit: 'sg',
      is_active: true,
      brewfather_url: '',
      brewfather_clear: false,
    })
  })

  it('is a new object every time, so a reset never shares the old one', () => {
    expect(emptyDeviceForm()).not.toBe(emptyDeviceForm())
  })

  it('opens an edit from the device, with the Brewfather URL left empty', () => {
    expect(deviceFormFor(device())).toEqual({
      name: 'Red iSpindel',
      device_type: 'ispindel',
      description: 'In the fermenter',
      batch_id: '34',
      gravity_unit: 'plato',
      is_active: true,
      brewfather_url: '',
      brewfather_clear: false,
    })
  })

  it('reads a missing batch, description and gravity unit as the defaults', () => {
    const form = deviceFormFor(
      device({ batch_id: null, description: undefined, configuration: undefined })
    )
    expect(form.batch_id).toBe('none')
    expect(form.description).toBe('')
    expect(form.gravity_unit).toBe('sg')
  })
})

describe('the request body', () => {
  it('turns "none" into a null batch and a string id into a number', () => {
    expect(devicePayloadFrom(emptyDeviceForm()).batch_id).toBeNull()
    expect(devicePayloadFrom({ ...emptyDeviceForm(), batch_id: '34' }).batch_id).toBe(34)
  })

  it('sends the gravity unit inside the configuration', () => {
    const body = devicePayloadFrom({ ...emptyDeviceForm(), gravity_unit: 'plato' })
    expect(body.configuration).toEqual({ gravity_unit: 'plato' })
  })

  it('leaves the Brewfather URL out when the box is empty', () => {
    const body = devicePayloadFrom({ ...emptyDeviceForm(), brewfather_url: '   ' })
    expect('brewfather_url' in body).toBe(false)
  })

  it('sends a typed Brewfather URL, trimmed', () => {
    const body = devicePayloadFrom({
      ...emptyDeviceForm(),
      brewfather_url: ' http://log.brewfather.net/ispindel?id=abc ',
    })
    expect(body.brewfather_url).toBe('http://log.brewfather.net/ispindel?id=abc')
  })

  it('sends null to stop forwarding, whatever is typed', () => {
    const body = devicePayloadFrom({
      ...emptyDeviceForm(),
      brewfather_url: 'http://log.brewfather.net/ispindel?id=abc',
      brewfather_clear: true,
    })
    expect(body.brewfather_url).toBeNull()
  })
})

describe('the device labels', () => {
  const batches = [{ id: 34, batch_name: 'Agent IPA' }]

  it('names the batch, says when there is none, and never shows a bare id', () => {
    expect(deviceBatchLabel(batches, 34)).toBe('Agent IPA')
    expect(deviceBatchLabel(batches, null)).toBe('Not assigned')
    expect(deviceBatchLabel(batches, undefined)).toBe('Not assigned')
    expect(deviceBatchLabel(batches, 99)).toBe('Batch 99')
  })

  it('says when a device last reported', () => {
    const now = Date.parse('2026-12-10T18:00:00Z')
    const at = (iso: string | null) =>
      deviceLastSeenLabel(device({ last_seen_at: iso }), now)
    expect(at(null)).toBe('Never')
    expect(at('not a date')).toBe('Never')
    expect(at('2026-12-10T17:59:50Z')).toBe('Just now')
    expect(at('2026-12-10T17:45:00Z')).toBe('15 min ago')
    expect(at('2026-12-10T15:00:00Z')).toMatch(/^3 h ago \(/)
    expect(at('2026-12-08T15:00:00Z')).toBe(new Date('2026-12-08T15:00:00Z').toLocaleString())
  })

  it('shows a forward from today as a clock and an older one as a date', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-10T18:00:00'))
    expect(forwardClock(null)).toBe('')
    expect(forwardClock('nonsense')).toBe('')
    expect(forwardClock('2026-12-10T17:30:00')).toBe(
      new Date('2026-12-10T17:30:00').toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      })
    )
    expect(forwardClock('2026-12-01T17:30:00')).toBe(
      new Date('2026-12-01T17:30:00').toLocaleString()
    )
  })

  it('says what happened to the last forward to Brewfather', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-10T18:00:00'))
    const when = '2026-12-10T17:30:00'
    const clock = forwardClock(when)
    const forward = (overrides: Partial<Device>) =>
      deviceForwardLabel(device({ has_brewfather_url: true, ...overrides }))

    expect(deviceForwardLabel(device())).toBe('Not set up')
    expect(forward({})).toBe('Nothing sent yet')
    expect(forward({ last_forwarded_at: when })).toBe(`Sending (${clock})`)
    expect(forward({ last_forward_status: 'sent' })).toBe('Sent')
    expect(forward({ last_forward_status: 'sent', last_forwarded_at: when })).toBe(
      `Sent ${clock}`
    )
    expect(forward({ last_forward_status: 'skipped' })).toBe('Skipped (too soon)')
    expect(
      forward({
        last_forward_status: 'skipped',
        last_forward_detail: 'within 15 min',
        last_forwarded_at: when,
      })
    ).toBe(`Skipped (within 15 min; last sent ${clock})`)
    expect(
      forward({ last_forward_status: 'failed', last_forward_detail: 'HTTP 503' })
    ).toBe('Failed: HTTP 503')
    expect(
      forward({
        last_forward_status: 'failed',
        last_forward_detail: 'HTTP 503',
        last_forwarded_at: when,
      })
    ).toBe(`Failed at ${clock}: HTTP 503`)
  })
})
