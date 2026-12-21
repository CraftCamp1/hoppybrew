/**
 * The carbonation guide card: regulator pressure and keg temperature for a
 * batch carbonating in kegs.
 *
 * Through the real `useApi`, with the network stubbed: what is checked is
 * the question put to `POST /calculators/carbonation`, the sentence the
 * brewer reads, and the body `PUT /batches/{id}` saves.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import { specGlobals } from '../utils/specGlobals'

interface Call {
  url: string
  method: string
  body: any
}

let calls: Call[] = []

const respond = (body: unknown, status = 200) =>
  Promise.resolve({
    ok: status < 400,
    status,
    statusText: status < 400 ? 'OK' : 'Error',
    json: () => Promise.resolve(body),
  })

/** psi for a body, from the same three reference points the backend pins. */
const PSI: Record<string, number> = {
  '2.5@3': 10.9395,
  '2.4@4': 10.7918,
  '2.5@2': 10.0245,
}

function installFetch({ refuseSave = false } = {}) {
  calls = []
  specGlobals.fetch = vi.fn((url: string, init: RequestInit = {}) => {
    const call = {
      url: String(url),
      method: (init.method || 'GET').toUpperCase(),
      body: init.body ? JSON.parse(String(init.body)) : null,
    }
    calls.push(call)
    if (call.url.includes('/calculators/carbonation')) {
      const psi = PSI[`${call.body.co2_volumes}@${call.body.temp_c}`] ?? 12
      return respond({ psi, bar: psi * 0.0689476 })
    }
    if (call.method === 'PUT') {
      if (refuseSave) return respond({ detail: 'Input should be less than or equal to 6' }, 422)
      return respond({ id: 41, status: 'conditioning', ...call.body })
    }
    return respond({})
  })
}

const asUser = (role: 'brewer' | 'viewer') => {
  specGlobals.useState('current-user', () => null).value = { id: 1, role, username: role }
  specGlobals.useState('current-user-loaded', () => false).value = true
}

const mountGuide = async (batch: Record<string, unknown>) => {
  const wrapper = mount(BatchCarbonationGuide, {
    props: { batch: { id: 41, status: 'conditioning', ...batch } as any },
    global: { stubs: { Icon: true } },
  })
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
  return wrapper
}

const answer = (w: any) => w.get('[data-testid="guide-answer"]').text()
const carbonationCalls = () => calls.filter((c) => c.url.includes('/calculators/carbonation'))

describe('BatchCarbonationGuide', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) => (path.startsWith('/api') ? path.slice(4) : path),
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
    asUser('brewer')
    installFetch()
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    localStorage.clear()
  })

  it('starts from the style and 3 °C when the batch says nothing', async () => {
    const w = await mountGuide({ recipe: { style_name: 'American IPA' } })
    expect(carbonationCalls().at(-1)?.body).toEqual({ co2_volumes: 2.5, temp_c: 3 })
    expect(answer(w)).toBe(
      'Set the regulator to 10.9 psi (0.75 bar) and keep the kegs at 3 °C; at that setting it takes about 7–10 days to carbonate.'
    )
    expect(w.get('[data-testid="guide-volumes-hint"]').text()).toBe(
      'Usual for American ales and IPAs: 2.3–2.7.'
    )
  })

  it('starts from what the batch records', async () => {
    const w = await mountGuide({ target_co2_volumes: 2.4, carb_temp_c: 4 })
    expect(carbonationCalls().at(-1)?.body).toEqual({ co2_volumes: 2.4, temp_c: 4 })
    expect(answer(w)).toContain('10.8 psi (0.74 bar)')
    expect(answer(w)).toContain('4 °C')
  })

  it('uses the conditioning temperature when there is no keg one', async () => {
    const w = await mountGuide({ target_co2_volumes: 2.5, conditioning_temp_c: 2 })
    expect(answer(w)).toContain('10 psi (0.69 bar)')
    expect(w.get('[data-testid="guide-temp-hint"]').text()).toContain('conditioning temperature')
  })

  it('works the pressure out again when a box changes', async () => {
    const w = await mountGuide({})
    await w.get('[data-testid="guide-volumes"]').setValue('2.5')
    await w.get('[data-testid="guide-temp"]').setValue('2')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()
    expect(answer(w)).toContain('10 psi (0.69 bar)')
  })

  it('saves the target and the keg temperature (the conditioning one) onto the batch', async () => {
    const w = await mountGuide({ recipe: { style_name: 'American IPA' } })
    await w.get('[data-testid="guide-save"]').trigger('click')
    await flushPromises()
    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toContain('/batches/41')
    // One temperature for a kegged beer (2.3.0): the conditioning temperature,
    // with the packaging record's `carb_temp_c` kept in step.
    expect(put?.body).toEqual({ target_co2_volumes: 2.5, conditioning_temp_c: 3, carb_temp_c: 3 })
    expect(w.find('[data-testid="guide-saved"]').exists()).toBe(true)
  })

  it('shows the server\'s sentence when the save is refused', async () => {
    installFetch({ refuseSave: true })
    const w = await mountGuide({})
    await w.get('[data-testid="guide-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="guide-save-error"]').text()).toContain('less than or equal to 6')
  })

  it('has nothing to save when the boxes hold what the batch has', async () => {
    const w = await mountGuide({ target_co2_volumes: 2.5, conditioning_temp_c: 3, carb_temp_c: 3 })
    expect(w.get('[data-testid="guide-save"]').attributes('disabled')).toBeDefined()
  })

  it('pre-fills the keg temperature from the conditioning temperature', async () => {
    const w = await mountGuide({ conditioning_temp_c: 2, carb_temp_c: 4 })
    expect((w.get('[data-testid="guide-temp"]').element as HTMLInputElement).value).toBe('2')
    // The packaging record's copy differs, so there is something to save.
    expect(w.get('[data-testid="guide-save"]').attributes('disabled')).toBeUndefined()
  })

  it('lets a viewer read the guide but not change or save it', async () => {
    asUser('viewer')
    const w = await mountGuide({ recipe: { style_name: 'American IPA' } })
    expect(answer(w)).toContain('10.9 psi (0.75 bar)')
    expect(w.find('[data-testid="guide-save"]').exists()).toBe(false)
    expect(w.get('[data-testid="guide-volumes"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="guide-temp"]').attributes('disabled')).toBeDefined()
  })

  it('carries the notes about the gauges', async () => {
    const w = await mountGuide({})
    const notes = w.get('[data-testid="guide-notes"]').text()
    expect(notes).toContain('gauge pressure')
    expect(notes).toContain('35–40 bar near 3 °C')
    expect(notes).toContain('check the output pressure again')
  })
})
