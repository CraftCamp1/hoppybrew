/**
 * A refused step delete on the fermentation profile edit page (#685, item 4).
 *
 * The delete raised a toast and put the reason only above the form, far from
 * the step. Like a refused step save (#676), it is said on the step itself
 * now, once: no toast, and not above the form.
 *
 * The real composable runs over a stubbed `fetch`.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import EditProfilePage from '@/pages/profiles/fermentation/[id].vue'
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ params: { id: '7' } }),
}))

const REFUSED = 'Fermentation step not found'

/** What each DELETE of step 3 is answered with, in turn; then 204. */
let deleteReplies: number[]
let deletes: string[]

const PROFILE = {
  id: 7,
  name: 'Ale',
  description: '',
  is_pressurized: false,
  is_template: false,
  steps: [
    { id: 3, fermentation_profile_id: 7, step_order: 1, name: 'Primary', step_type: 'primary', temperature: '18.00', duration_days: 7, ramp_days: 0, pressure_psi: null },
    { id: 4, fermentation_profile_id: 7, step_order: 2, name: 'Crash', step_type: 'cold_crash', temperature: '2.00', duration_days: 2, ramp_days: 1, pressure_psi: null },
  ],
}

beforeEach(() => {
  deleteReplies = []
  deletes = []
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
    if (method === 'DELETE') {
      deletes.push(url)
      status = deleteReplies.shift() ?? 204
      body = status < 400 ? null : { detail: REFUSED }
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

const stepCard = (w: Page, index: number) =>
  w.findAll('.border').find((c) => c.find(`#step-temp-${index}`).exists() && c.findAll('[id^="step-temp-"]').length === 1)!

/** Radix opens and closes the dialog on timers. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

// Remove, then Delete in the app's own "Delete this step?" (#709).
const removeStep = async (w: Page, index: number) => {
  await stepCard(w, index).get('button[title="Remove step"]').trigger('click')
  await settle()
  const asked = document.body.querySelector<HTMLElement>('[role="alertdialog"]')
  if (!asked) throw new Error('the delete was not asked about')
  ;[...asked.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Delete')!.click()
  await settle()
}

/** The red box above the form. */
const pageError = (w: Page) => w.find('.bg-destructive\\/10')

describe('a refused step delete (#685)', () => {
  it('raises no toast', async () => {
    deleteReplies = [404]
    const w = await mounted()
    await removeStep(w, 0)
    expect(deletes).toEqual(['/api/fermentation-steps/3'])
    expect(useToast().toasts.value).toEqual([])
    w.unmount()
  })

  it('says why on the step, which stays, and not above the form', async () => {
    deleteReplies = [404]
    const w = await mounted()
    await removeStep(w, 0)
    const message = stepCard(w, 0).find('[role="alert"]')
    expect(message.exists()).toBe(true)
    expect(message.text()).toBe(`Not deleted: ${REFUSED}`)
    expect(stepCard(w, 1).find('[role="alert"]').exists()).toBe(false)
    expect(pageError(w).exists()).toBe(false)
    expect(w.findAll('[id^="step-temp-"]')).toHaveLength(2)
    w.unmount()
  })

  it('a delete that then goes through takes the step and its message away', async () => {
    deleteReplies = [404, 204]
    const w = await mounted()
    await removeStep(w, 0)
    await removeStep(w, 0)
    expect(w.findAll('[id^="step-temp-"]')).toHaveLength(1)
    expect(w.find('[role="alert"]').exists()).toBe(false)
    expect(w.text()).not.toContain(REFUSED)
    w.unmount()
  })
})
