/**
 * The fermentation profile forms (#626): a cleared number box is sent as
 * null, not the "" that `v-model.number` leaves and the API refuses; a
 * cleared ramp is no ramp, 0; and a refused step save or delete on the edit
 * page says the server's reason and stays on the page.
 *
 * The real composable runs over a stubbed `fetch`, so the bodies checked are
 * the ones the pages send.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import EditProfilePage from '@/pages/profiles/fermentation/[id].vue'
import NewProfilePage from '@/pages/profiles/fermentation/new.vue'
import { useApi } from '@/composables/useApi'
import {
  fermentationStepBody,
  useFermentationProfiles,
} from '@/composables/useFermentationProfiles'

const router = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ params: { id: '7' } }),
}))

interface Sent { method: string; url: string; body: Record<string, unknown> | null }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>

const PROFILE = {
  id: 7,
  name: 'Ale',
  description: '',
  is_pressurized: false,
  is_template: false,
  steps: [
    { id: 3, fermentation_profile_id: 7, step_order: 1, name: 'Primary', step_type: 'primary', temperature: '18.00', duration_days: 7, ramp_days: null as number | null, pressure_psi: null as number | null },
  ],
}

beforeEach(() => {
  sent = []
  replies = []
  router.push.mockReset()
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
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const i = replies.findIndex((r) => r.method === method && url === r.path)
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: {} }
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: 'Nope',
      json: async () => reply.body ?? {},
    }
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const global = { stubs: { Icon: true, NuxtLink: true } }
/** Radix opens and closes a dialog on timers. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}
const writes = () => sent.filter((s) => s.method !== 'GET')

describe('fermentationStepBody', () => {
  it('sends a cleared box as null and a cleared ramp as 0', () => {
    // What `v-model.number` leaves in a box that was cleared.
    const cleared = { step_order: 1, step_type: 'primary', name: '', temperature: '', duration_days: ' ', ramp_days: '', pressure_psi: null } as unknown as Parameters<typeof fermentationStepBody>[0]
    expect(fermentationStepBody(cleared)).toEqual({
      step_order: 1, step_type: 'primary', name: '', temperature: null, duration_days: null, ramp_days: 0, pressure_psi: null,
    })
  })

  it('leaves numbers, a fetched "18.00" and a fetched null ramp alone', () => {
    const step = { step_order: 1, step_type: 'primary', temperature: '18.00', duration_days: 0, ramp_days: null } as unknown as Parameters<typeof fermentationStepBody>[0]
    expect(fermentationStepBody(step)).toEqual(step)
  })
})

describe('the requests', () => {
  it('create, add-step and update-step all send cleared boxes as null', async () => {
    const api = useFermentationProfiles()
    const blank = { step_order: 1, step_type: 'primary', temperature: '', duration_days: '', ramp_days: '' } as never
    await api.createProfile({ name: 'Ale', is_pressurized: false, is_template: false, steps: [blank] })
    await api.addStep(7, blank)
    await api.updateStep(3, { ...(blank as object), id: 3 } as never)
    expect(writes().map((s) => `${s.method} ${s.url}`)).toEqual([
      'POST /api/fermentation-profiles',
      'POST /api/fermentation-profiles/7/steps',
      'PUT /api/fermentation-steps/3',
    ])
    const step = { temperature: null as number | null, duration_days: null as number | null, ramp_days: 0 }
    expect((writes()[0].body!.steps as unknown[])[0]).toMatchObject(step)
    expect(writes()[1].body).toMatchObject(step)
    expect(writes()[2].body).toMatchObject(step)
    expect(writes()[2].body).not.toHaveProperty('id')
  })
})

describe('the new-profile page', () => {
  it('creates with a cleared temperature as null', async () => {
    replies.push({ method: 'POST', path: '/api/fermentation-profiles', status: 200, body: { id: 9 } })
    const w = mount(NewProfilePage, { global, attachTo: document.body })
    await w.get('#name').setValue('Ale')
    await w.findAll('button').find((b) => b.text() === 'Add Step')!.trigger('click')
    await w.get('#step-temp-0').setValue('')
    await w.findAll('button').filter((b) => /Create|Save/.test(b.text())).at(-1)!.trigger('click')
    await flushPromises()
    const post = writes()[0]
    expect(post.url).toBe('/api/fermentation-profiles')
    expect((post.body!.steps as Array<Record<string, unknown>>)[0]).toMatchObject({ temperature: null, duration_days: 7, ramp_days: 0 })
    expect(router.push).toHaveBeenCalledWith('/profiles/fermentation')
    w.unmount()
  })
})

describe('the edit page', () => {
  const mounted = async () => {
    replies.push({ method: 'GET', path: '/api/fermentation-profiles/7', status: 200, body: structuredClone(PROFILE) })
    const w = mount(EditProfilePage, { global })
    await flushPromises()
    return w
  }

  it('saves a cleared box on blur as null', async () => {
    const w = await mounted()
    const temp = w.get('#step-temp-0')
    await temp.setValue('')
    await temp.trigger('blur')
    await flushPromises()
    expect(writes()).toHaveLength(1)
    expect(writes()[0]).toMatchObject({ method: 'PUT', url: '/api/fermentation-steps/3' })
    expect(writes()[0].body).toMatchObject({ temperature: null, duration_days: 7, ramp_days: null })
  })

  it('says why a step save was refused, and stays on the page', async () => {
    const w = await mounted()
    replies.push({ method: 'PUT', path: '/api/fermentation-steps/3', status: 422, body: { detail: 'Temperature is out of range' } })
    await w.findAll('button').filter((b) => /Save/.test(b.text())).at(-1)!.trigger('click')
    await flushPromises()
    expect(writes().map((s) => s.method)).toEqual(['PUT', 'PUT'])
    expect(w.text()).toContain('Temperature is out of range')
    expect(router.push).not.toHaveBeenCalled()
  })

  it('keeps a step whose delete was refused, and says why', async () => {
    const w = await mounted()
    replies.push({ method: 'DELETE', path: '/api/fermentation-steps/3', status: 409, body: { detail: 'Step is in use' } })
    await w.get('button[title="Remove step"]').trigger('click')
    await settle()
    // Asked in the app's own dialog (#709).
    const asked = document.body.querySelector<HTMLElement>('[role="alertdialog"]')!
    ;[...asked.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Delete')!.click()
    await settle()
    expect(w.text()).toContain('Step is in use')
    expect(w.find('#step-temp-0').exists()).toBe(true)
  })
})
