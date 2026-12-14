/**
 * The fermentation profile edit page after a refused step save (#676, item 2).
 *
 *  - Each refused step save raised its own toast on top of the page's
 *    message, so a blur and then Save Changes stacked two or three identical
 *    toasts. The reason is shown on the page only now: on the step itself,
 *    next to the box, and above the form after Save Changes.
 *  - The temperature chart drew what was typed, so a refused 5000 °C stayed
 *    on it until the page was reloaded. It draws the steps as saved.
 *
 * The real composable runs over a stubbed `fetch`.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import EditProfilePage from '@/pages/profiles/fermentation/[id].vue'
import ProfileTemperatureChart from '@/components/batch/ProfileTemperatureChart.vue'
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'

const router = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ params: { id: '7' } }),
}))

const REFUSED = 'Temperature: Input should be less than or equal to 999.99'

let puts: Array<Record<string, unknown>>
/** What each PUT of the step is answered with, in turn; then 200. */
let putReplies: number[]

const PROFILE = {
  id: 7,
  name: 'Ale',
  description: '',
  is_pressurized: false,
  is_template: false,
  steps: [
    { id: 3, fermentation_profile_id: 7, step_order: 1, name: 'Primary', step_type: 'primary', temperature: '18.00', duration_days: 7, ramp_days: 0, pressure_psi: null as number | null },
    { id: 4, fermentation_profile_id: 7, step_order: 2, name: 'Crash', step_type: 'cold_crash', temperature: '2.00', duration_days: 2, ramp_days: 1, pressure_psi: null },
  ],
}

beforeEach(() => {
  puts = []
  putReplies = []
  router.push.mockReset()
  useToast().clear()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => `/api${p}`,
  }))
  vi.stubGlobal('useApi', useApi)
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    let status = 200
    let body: unknown = {}
    if (method === 'GET') body = structuredClone(PROFILE)
    if (method === 'PUT' && url === '/api/fermentation-steps/3') {
      const sent = JSON.parse(String(init.body))
      puts.push(sent)
      status = putReplies.shift() ?? 200
      body = status < 400 ? { ...PROFILE.steps[0], ...sent } : { detail: REFUSED }
    }
    return { ok: status < 400, status, statusText: 'Nope', json: async () => body }
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  useToast().clear()
})

const mounted = async () => {
  const w = mount(EditProfilePage, {
    global: { stubs: { Icon: true, NuxtLink: true, ProfileTemperatureChart: true } },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

type Page = Awaited<ReturnType<typeof mounted>>

const typeTemperature = async (w: Page, value: string) => {
  const box = w.get('#step-temp-0')
  await box.setValue(value)
  await box.trigger('blur')
  await flushPromises()
}

const saveChanges = async (w: Page) => {
  await w.findAll('button').filter((b) => /Save/.test(b.text())).at(-1)!.trigger('click')
  await flushPromises()
}

const plotted = (w: Page) =>
  (w.getComponent(ProfileTemperatureChart).props('steps') as Array<{ temperature: number }>).map((s) => s.temperature)

/** The step's own card: the one holding its temperature box and no other. */
const stepCard = (w: Page, index: number) =>
  w.findAll('.border').find((c) => c.find(`#step-temp-${index}`).exists() && c.findAll('[id^="step-temp-"]').length === 1)!

describe('a refused step save (#676)', () => {
  it('a blur and then Save Changes raise no toast', async () => {
    putReplies = [422, 422]
    const w = await mounted()
    await typeTemperature(w, '5000')
    await saveChanges(w)
    expect(puts).toHaveLength(2)
    expect(router.push).not.toHaveBeenCalled()
    expect(useToast().toasts.value).toEqual([])
    w.unmount()
  })

  it('says the reason on the step, next to its boxes', async () => {
    putReplies = [422]
    const w = await mounted()
    await typeTemperature(w, '5000')
    const message = stepCard(w, 0).find('[role="alert"]')
    expect(message.exists()).toBe(true)
    expect(message.text()).toContain(REFUSED)
    expect(stepCard(w, 1).find('[role="alert"]').exists()).toBe(false)
    w.unmount()
  })

  it('still says it above the form after Save Changes', async () => {
    putReplies = [422]
    const w = await mounted()
    await saveChanges(w)
    expect(w.text()).toContain(REFUSED)
    w.unmount()
  })

  it('a save that goes through takes the message away', async () => {
    putReplies = [422, 200]
    const w = await mounted()
    await typeTemperature(w, '5000')
    await typeTemperature(w, '20')
    expect(w.find('[role="alert"]').exists()).toBe(false)
    expect(w.text()).not.toContain(REFUSED)
    w.unmount()
  })

  it('the chart keeps the saved temperature, and moves once a new one is saved', async () => {
    putReplies = [422, 200]
    const w = await mounted()
    expect(plotted(w)).toEqual([18, 2])
    await typeTemperature(w, '5000')
    expect(plotted(w)).toEqual([18, 2])
    await typeTemperature(w, '20')
    expect(plotted(w)).toEqual([20, 2])
    w.unmount()
  })
})
