/**
 * Settings → device card → Calibration (batch 34, 7 Dec 2026).
 *
 * Two iSpindels floated in 1.060 wort and read 1.078/1.080. The brewer's fix:
 * type 1.060, leave the tilt empty ("use the latest reading"), save, then
 * recalculate the batch's stored readings.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import DeviceCalibration from '@/components/settings/DeviceCalibration.vue'
import type { CalibrationState } from '@/composables/useDevices'
import { specGlobals } from '../utils/specGlobals'

const DEVICE_POLY = '-0.00031*tilt^2+0.557*tilt-14.054'

const uncalibrated = {
  device_id: 1,
  device_polynomial: DEVICE_POLY,
  device_polynomial_unit: 'plato',
  fit: null as CalibrationState['fit'],
}

const offsetFit = {
  ...uncalibrated,
  fit: {
    method: 'offset',
    unit: 'plato',
    coefficients: [-18.5907, 0.557, -0.00031, 0],
    formula: 'Plato = -0.00031*tilt^2 + 0.557*tilt - 18.5907',
    base_polynomial: DEVICE_POLY,
    fitted_at: '2026-12-07T18:00:00+00:00',
    points: [
      {
        angle: 61.97405,
        gravity_sg: 1.06,
        source: 'latest_reading',
        reading_id: 28,
        note: null as string | null,
        taken_at: '2026-12-07T17:47:45+00:00',
        predicted_sg: 1.06,
        residual_sg: 0,
      },
    ],
  },
}

const json = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })

/** A delete's answer since #233: 204, and no body to read. */
const noContent = () =>
  Promise.resolve({
    ok: true,
    status: 204,
    json: () => Promise.reject(new SyntaxError('Unexpected end of JSON input')),
  })

let fetchMock: ReturnType<typeof vi.fn>
/** What a GET of the calibration answers; a write may change it. */
let current: unknown

const mountWith = async (
  initial: unknown,
  respond: (url: string, init?: RequestInit) => Promise<unknown> = () => json(initial)
) => {
  current = initial
  fetchMock = vi.fn((url: string, init?: RequestInit) =>
    !init?.method || init.method === 'GET' ? json(current) : respond(String(url), init)
  )
  specGlobals.fetch = fetchMock
  const wrapper = mount(DeviceCalibration, { props: { deviceId: 1, batchId: 34 } })
  await flushPromises()
  return wrapper
}

const calls = (method: string) =>
  fetchMock.mock.calls.filter(([, init]) => (init as RequestInit | undefined)?.method === method)

const bodyOf = (call: unknown[]) => JSON.parse(String((call[1] as RequestInit).body))

describe('DeviceCalibration', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('says when there is no calibration and shows the device polynomial', async () => {
    const wrapper = await mountWith(uncalibrated)
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/devices/1/calibration')
    expect(wrapper.find('[data-testid="calibration-summary"]').text()).toContain('Off')
    expect(wrapper.text()).toContain(DEVICE_POLY)
    expect(wrapper.find('[data-testid="calibration-clear"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="calibration-apply"]').text()).toContain('Restore')
  })

  it('an empty tilt means "use the latest reading"', async () => {
    const wrapper = await mountWith(uncalibrated, () => json(offsetFit))
    await wrapper.find('[data-testid="calibration-gravity"]').setValue('1,060')
    await wrapper.find('[data-testid="calibration-add"]').trigger('click')
    await flushPromises()

    const [put] = calls('PUT')
    expect(put[0]).toBe('http://localhost:8000/devices/1/calibration')
    expect(bodyOf(put)).toEqual({ points: [{ gravity_sg: 1.06, from_latest_reading: true }] })
    expect(wrapper.find('[data-testid="calibration-summary"]').text()).toContain('On')
    expect(wrapper.find('[data-testid="calibration-formula"]').text()).toContain('Plato =')
    expect(wrapper.findAll('[data-testid="calibration-point"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="calibration-message"]').text()).toContain('Saved')
  })

  it('a second point is sent with the saved one, keeping its provenance', async () => {
    const wrapper = await mountWith(offsetFit, () => json(offsetFit))
    await wrapper.find('[data-testid="calibration-gravity"]').setValue('1.000')
    await wrapper.find('[data-testid="calibration-tilt"]').setValue('25.3')
    await wrapper.find('[data-testid="calibration-add"]').trigger('click')
    await flushPromises()

    expect(bodyOf(calls('PUT')[0]).points).toEqual([
      {
        angle: 61.97405,
        gravity_sg: 1.06,
        note: null,
        taken_at: '2026-12-07T17:47:45+00:00',
        source: 'latest_reading',
        reading_id: 28,
      },
      { gravity_sg: 1.0, angle: 25.3 },
    ])
  })

  it('shows the server refusal', async () => {
    const wrapper = await mountWith(uncalibrated, () =>
      json({ detail: 'The newest reading has a tilt of 89.3 degrees: the device was lying flat.' }, 422)
    )
    await wrapper.find('[data-testid="calibration-gravity"]').setValue('1.060')
    await wrapper.find('[data-testid="calibration-add"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="calibration-error"]').text()).toContain('lying flat')
    expect(wrapper.find('[data-testid="calibration-summary"]').text()).toContain('Off')
  })

  it('refuses a gravity that is not a number without calling the server', async () => {
    const wrapper = await mountWith(uncalibrated)
    await wrapper.find('[data-testid="calibration-gravity"]').setValue('abc')
    await wrapper.find('[data-testid="calibration-add"]').trigger('click')
    await flushPromises()
    expect(calls('PUT')).toHaveLength(0)
    expect(wrapper.find('[data-testid="calibration-error"]').exists()).toBe(true)
  })

  it("recalculates this batch's readings", async () => {
    const wrapper = await mountWith(offsetFit, () => json({ updated: 3, skipped: 0, calibrated: true }))
    const apply = wrapper.find('[data-testid="calibration-apply"]')
    expect(apply.text()).toBe("Recalculate this batch's readings")
    await apply.trigger('click')
    await flushPromises()
    const [post] = calls('POST')
    expect(post[0]).toBe('http://localhost:8000/devices/1/calibration/apply')
    expect(bodyOf(post)).toEqual({ batch_id: 34 })
    expect(wrapper.find('[data-testid="calibration-message"]').text()).toBe('Recalculated 3 readings.')
  })

  // The server deletes the fit and answers 204; the card then reads back what
  // is left (the device's own polynomial) and shows it.
  const deleteTheFit = () => {
    current = uncalibrated
    return noContent()
  }

  it('removing the calibration deletes the fit', async () => {
    const wrapper = await mountWith(offsetFit, deleteTheFit)
    await wrapper.find('[data-testid="calibration-clear"]').trigger('click')
    await flushPromises()
    expect(calls('DELETE')).toHaveLength(1)
    expect(wrapper.find('[data-testid="calibration-summary"]').text()).toContain('Off')
    expect(wrapper.text()).toContain(DEVICE_POLY)
    expect(wrapper.find('[data-testid="calibration-message"]').text()).toContain(
      'Calibration removed.'
    )
    expect(wrapper.find('[data-testid="calibration-error"]').exists()).toBe(false)
  })

  it('removing the only point removes the calibration', async () => {
    const wrapper = await mountWith(offsetFit, deleteTheFit)
    await wrapper.find('[data-testid="calibration-point"] button').trigger('click')
    await flushPromises()
    expect(calls('PUT')).toHaveLength(0)
    expect(calls('DELETE')).toHaveLength(1)
  })
})
