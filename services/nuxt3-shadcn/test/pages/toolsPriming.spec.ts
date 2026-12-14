/**
 * Regression tests for the Tools "Priming" tab, GitHub #398.
 *
 * The tab used to compute priming sugar itself, in an inline `computed` in
 * `pages/tools.vue`. That copy fed a Celsius temperature into a polynomial
 * that takes Fahrenheit, so for 19 L at 2.4 volumes from beer at 20 C it
 * answered about 20 g where 111 g is right, and it answered 0 g for any
 * target below about 2.14 volumes -- which is most of them. Nothing caught
 * it because nothing tested the tab.
 *
 * These tests go through the real request path rather than mocking the page's
 * own layer: the real `createAuthFetch` from `lib/authFetch.ts` -- the exact
 * wrapper `plugins/auth.client.ts` installs -- sits in front of a stubbed
 * network boundary, the real page is mounted, and the real inputs are typed
 * into. So they assert three things that matter and that a unit test of a
 * pure function could not:
 *
 *   1. the request carries the new L/C field names (a gal/F body would 422),
 *   2. it goes out over `fetch` with the bearer token attached,
 *   3. the number on screen is the server's answer, not one computed here.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createAuthFetch } from '@/lib/authFetch'
import Tools from '@/pages/tools.vue'
import { apiPath, asResponse, contractReply } from '../utils/calculatorContract'
import { specGlobals } from '../utils/specGlobals'

// The hop schedule optimizer is a heavy child with its own requests and
// nothing to do with priming.
vi.mock('~/components/tools/HopScheduleOptimizer.vue', () => ({
  default: { name: 'HopScheduleOptimizer', template: '<div />' },
}))


interface Recorded {
  url: string
  method: string
  csrf: string | null
  body: Record<string, unknown> | null
}

/** The server's answer for 19 L / 2.4 volumes / 20 C with table sugar. */
const REFERENCE_ANSWER = {
  grams: 111.41,
  oz: 3.93,
  residual_co2_volumes: 0.8615,
  co2_volumes_to_add: 1.5385,
}

/**
 * Every other tab asks its own endpoint too since #428. Those requests get the
 * answer the backend gives (the shared calculator contract), so the scripted
 * replies below are spent on priming alone and the in-flight counts are
 * priming's.
 */
function otherCalculator(input: unknown, init: RequestInit = {}): Response | null {
  const url = typeof input === 'string' ? input : String(input)
  if (url.includes('/calculators/priming-sugar')) return null
  const body = init.body ? JSON.parse(init.body as string) : null
  return asResponse(contractReply(apiPath(url), body))
}

function installAuthFetch(
  responses: Array<{ status: number; body?: unknown }>
) {
  const recorded: Recorded[] = []
  let call = 0

  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const headers = new Headers(init.headers || {})
    recorded.push({
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      csrf: headers.get('X-HoppyBrew-CSRF'),
      body: init.body ? JSON.parse(init.body as string) : null,
    })
    const other = otherCalculator(input, init)
    if (other) return other
    const r = responses[Math.min(call++, responses.length - 1)]
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      statusText: r.status === 422 ? 'Unprocessable Entity' : 'OK',
      json: async () => r.body ?? {},
    } as unknown as Response
  })

  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized: vi.fn(),
    })
  )

  return recorded
}

/** Only the priming requests; the page has ten tabs. */
const primingCalls = (recorded: Recorded[]) =>
  recorded.filter((r) => r.url.includes('/calculators/priming-sugar'))

const mountOptions = {
  global: {
    stubs: {
      // Keep the inputs real so they can be typed into; the shadcn Tabs are
      // stubbed out so every tab's content renders and the priming panel is
      // reachable without driving a Radix tab widget.
      Tabs: { template: '<div><slot /></div>' },
      TabsList: { template: '<div><slot /></div>' },
      TabsTrigger: { template: '<button><slot /></button>' },
      TabsContent: { template: '<div><slot /></div>' },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
      NuxtLink: { template: '<a><slot /></a>' },
    },
  },
}

/** Mount the page and let the debounced first request go out. */
async function mountTools(wrapperRef: { current?: VueWrapper<any> }) {
  const wrapper = mount(Tools, mountOptions)
  wrapperRef.current = wrapper
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
  return wrapper
}

/** Type a value into the priming tab's numeric input. */
async function setInput(
  wrapper: VueWrapper<any>,
  id: string,
  value: string
) {
  const input = wrapper.find(`#${id}`)
  expect(input.exists()).toBe(true)
  await input.setValue(value)
}

describe('Tools -> Priming tab (GitHub #398)', () => {
  const held: { current?: VueWrapper<any> } = {}

  beforeEach(() => {
    vi.useFakeTimers()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) =>
        path.startsWith('/api') ? path.slice(4) : path,
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
  })

  afterEach(() => {
    held.current?.unmount()
    held.current = undefined
    vi.useRealTimers()
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('asks the backend in litres and Celsius, through the app\'s fetch', async () => {
    const recorded = installAuthFetch([
      { status: 200, body: REFERENCE_ANSWER },
    ])

    await mountTools(held)

    const calls = primingCalls(recorded)
    expect(calls.length).toBeGreaterThan(0)

    const call = calls[calls.length - 1]
    expect(call.method).toBe('POST')
    // The CSRF header is the wrapper's mark: the request went through it.
    expect(call.csrf).toBe('1')
    // The release-7 field names. The old gal/F body (volume_gal, no temp_c)
    // would be refused with a 422.
    expect(call.body).toEqual({
      volume_l: 19,
      carbonation_level: 2.4,
      temp_c: 20,
      sugar_type: 'table',
    })
    expect(call.body).not.toHaveProperty('volume_gal')
    expect(call.body).not.toHaveProperty('temp_f')
  })

  it("shows the server's answer, not a number of its own", async () => {
    installAuthFetch([{ status: 200, body: REFERENCE_ANSWER }])

    const wrapper = await mountTools(held)
    const panel = wrapper.find('[data-testid="priming-result"]')

    expect(panel.text()).toContain('111')
    expect(panel.text()).toContain('3.9')
    // The residual line, so the brewer can see where 111 came from.
    expect(wrapper.text()).toContain('0.86 volumes')
    expect(wrapper.text()).toContain('1.54')
  })

  it('renders whatever number the server returns', async () => {
    // Deliberately not a real answer: if the page still had its own formula
    // it would ignore this and show its own figure.
    installAuthFetch([
      {
        status: 200,
        body: { ...REFERENCE_ANSWER, grams: 42.0, oz: 1.48 },
      },
    ])

    const wrapper = await mountTools(held)

    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain(
      '42'
    )
  })

  it('debounces typing into one request', async () => {
    const recorded = installAuthFetch([
      { status: 200, body: REFERENCE_ANSWER },
    ])

    const wrapper = await mountTools(held)
    const before = primingCalls(recorded).length

    // "23" typed one digit at a time, inside the debounce window.
    await setInput(wrapper, 'batchVolume', '2')
    await vi.advanceTimersByTimeAsync(100)
    await setInput(wrapper, 'batchVolume', '23')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()

    const calls = primingCalls(recorded)
    expect(calls.length).toBe(before + 1)
    expect(calls[calls.length - 1].body).toMatchObject({ volume_l: 23 })
  })

  it('refetches when the sugar type changes', async () => {
    const recorded = installAuthFetch([
      { status: 200, body: REFERENCE_ANSWER },
    ])

    const wrapper = await mountTools(held)
    const before = primingCalls(recorded).length

    await wrapper.find('#sugarType').setValue('corn')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()

    const calls = primingCalls(recorded)
    expect(calls.length).toBe(before + 1)
    expect(calls[calls.length - 1].body).toMatchObject({ sugar_type: 'corn' })
  })

  it('shows a loading state while the request is in flight', async () => {
    // A response that does not arrive until this test says so, so there is a
    // real in-flight window to look at.
    let release: (() => void) | undefined
    const arrived = new Promise<void>((resolve) => {
      release = resolve
    })

    const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const other = otherCalculator(input, init)
      if (other) return other
      await arrived
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => REFERENCE_ANSWER,
      } as unknown as Response
    })
    vi.stubGlobal(
      'fetch',
      createAuthFetch({
        baseFetch: baseFetch as unknown as typeof fetch,
        apiBase: '/api',
        onUnauthorized: vi.fn(),
      })
    )

    const wrapper = mount(Tools, mountOptions)
    held.current = wrapper

    // Past the debounce; the request is out and unanswered.
    await vi.advanceTimersByTimeAsync(350)
    expect(wrapper.find('[data-testid="priming-loading"]').exists()).toBe(true)

    release?.()
    await flushPromises()
    await flushPromises()

    expect(wrapper.find('[data-testid="priming-loading"]').exists()).toBe(
      false
    )
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain(
      '111'
    )
  })

  it('explains a zero instead of just showing one', async () => {
    // Target below what the beer already holds: the server answers 0 g and
    // reports the residual that explains it.
    installAuthFetch([
      {
        status: 200,
        body: {
          grams: 0,
          oz: 0,
          residual_co2_volumes: 1.4834,
          co2_volumes_to_add: 0,
        },
      },
    ])

    const wrapper = await mountTools(held)
    const note = wrapper.find('[data-testid="priming-note"]')

    expect(note.exists()).toBe(true)
    expect(note.text()).toContain('1.48 volumes')
    expect(note.text()).toContain('No priming sugar is needed')
    // Never a negative mass.
    expect(wrapper.find('[data-testid="priming-result"]').text()).not.toContain(
      '-'
    )
  })

  /**
   * The stale-reply guard.
   *
   * The debounce thins the requests out but does not order the replies. Two
   * requests are put in flight here and answered out of order: the one for
   * 19 L replies *after* the one for 23 L. The panel has to keep 23 L's
   * answer, or it settles on the figure for a volume the brewer has moved on
   * from.
   */
  it('keeps the newest answer when replies arrive out of order', async () => {
    const releases: Array<() => void> = []
    const answers = [111.41, 134.9]
    let call = 0

    const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const other = otherCalculator(input, init)
      if (other) return other
      const index = call++
      await new Promise<void>((resolve) => releases.push(resolve))
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => ({ ...REFERENCE_ANSWER, grams: answers[index] }),
      } as unknown as Response
    })
    vi.stubGlobal(
      'fetch',
      createAuthFetch({
        baseFetch: baseFetch as unknown as typeof fetch,
        apiBase: '/api',
        onUnauthorized: vi.fn(),
      })
    )

    const wrapper = mount(Tools, mountOptions)
    held.current = wrapper

    // The first request (19 L, the default) is out and unanswered.
    await vi.advanceTimersByTimeAsync(350)
    expect(releases).toHaveLength(1)

    await setInput(wrapper, 'batchVolume', '23')
    await vi.advanceTimersByTimeAsync(350)
    expect(releases).toHaveLength(2)

    // Answer 23 L first, then 19 L.
    releases[1]()
    await flushPromises()
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain('135')

    releases[0]()
    await flushPromises()
    const panel = wrapper.find('[data-testid="priming-result"]').text()
    expect(panel).toContain('135')
    expect(panel).not.toContain('111')
  })

  it('does not let a reply refill the panel after the form went invalid', async () => {
    const releases: Array<() => void> = []

    const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const other = otherCalculator(input, init)
      if (other) return other
      await new Promise<void>((resolve) => releases.push(resolve))
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => REFERENCE_ANSWER,
      } as unknown as Response
    })
    vi.stubGlobal(
      'fetch',
      createAuthFetch({
        baseFetch: baseFetch as unknown as typeof fetch,
        apiBase: '/api',
        onUnauthorized: vi.fn(),
      })
    )

    const wrapper = mount(Tools, mountOptions)
    held.current = wrapper
    await vi.advanceTimersByTimeAsync(350)
    expect(releases).toHaveLength(1)

    // Clear the volume box while the request is out: v-model.number gives
    // NaN, the panel blanks, and no new request goes out.
    await setInput(wrapper, 'batchVolume', '')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain('-')

    // Now the old reply lands. It must not refill the panel.
    releases[0]()
    await flushPromises()
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain('-')
    expect(wrapper.find('[data-testid="priming-result"]').text()).not.toContain(
      '111'
    )
  })

  it("shows the server's error message, not [object Object]", async () => {
    // A FastAPI 422 puts `detail` in as an array of per-field objects.
    // Reading `.detail` straight out is what printed "[object Object]" at
    // the brewer before the device-form fix; `errorMessageFrom` in useApi unpacks it.
    installAuthFetch([
      {
        status: 422,
        body: {
          detail: [
            {
              loc: ['body', 'carbonation_level'],
              msg: 'Input should be greater than 0',
              type: 'greater_than',
            },
          ],
        },
      },
    ])

    const wrapper = await mountTools(held)
    const error = wrapper.find('[data-testid="priming-error"]')

    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('Input should be greater than 0')
    expect(error.text()).not.toContain('[object Object]')
    // And which box it is about (a review point): this panel has four
    // numeric inputs and Pydantic's message names none of them.
    expect(error.text()).toContain('Carbonation level')
  })

  /**
   * The error line says the kept figures are stale.
   *
   * A failed request leaves the last good answer on screen rather than
   * blanking the panel, and a comment in `fetchPrimingSugar` claimed the
   * error line marked it as stale. It did not -- it printed the server's
   * sentence and nothing else, so the 111 g above it read as current. Now the
   * line says so, and only when there is actually a figure being kept.
   */
  it('says the kept figures are stale when a request fails', async () => {
    const recorded = installAuthFetch([
      { status: 200, body: REFERENCE_ANSWER },
      { status: 422, body: { detail: 'Volume is out of range.' } },
    ])

    const wrapper = await mountTools(held)
    expect(primingCalls(recorded).length).toBeGreaterThan(0)
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain('111')

    await setInput(wrapper, 'batchVolume', '9999')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()

    const error = wrapper.find('[data-testid="priming-error"]')
    expect(error.text()).toContain('Volume is out of range.')
    expect(error.text()).toContain('from your previous entry')
    // The figure is still there, which is what makes the sentence necessary.
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain('111')
  })

  /**
   * Every input on the page, typed into once.
   *
   * The nine tabs this change does not touch have no tests of their own, and
   * mounting the page for the priming tests pulls all of them into the
   * coverage denominator -- 40-odd `v-model` setters that nothing calls.
   * Rather than lower the floor, this drives them: each input gets a value,
   * each select gets each of its options, and the page has to survive it
   * without throwing and still render every calculator.
   *
   * It is a smoke test, not a check of any one formula, and it is written
   * that way deliberately: it says "no input on this page explodes", which
   * is the claim the Tools page could not previously make at all.
   */
  it('accepts input on every calculator without throwing', async () => {
    installAuthFetch([{ status: 200, body: REFERENCE_ANSWER }])

    const wrapper = await mountTools(held)
    const errors: unknown[] = []
    wrapper.vm.$.appContext.config.errorHandler = (e: unknown) => errors.push(e)

    const inputs = wrapper.findAll('input')
    // Guard the guard: if the page is ever refactored down to a handful of
    // inputs, this test quietly stops covering anything.
    expect(inputs.length).toBeGreaterThan(20)

    for (const input of inputs) {
      const type = input.attributes('type')
      if (type === 'checkbox' || type === 'radio') {
        await input.setValue(true)
      } else if (type === 'number') {
        await input.setValue('2')
      } else {
        await input.setValue('x')
      }
    }

    for (const select of wrapper.findAll('select')) {
      for (const option of select.findAll('option')) {
        await select.setValue(option.element.value)
      }
    }

    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()

    expect(errors).toEqual([])
    // Still a working page: the tab strip and the priming panel are both up.
    expect(wrapper.findAll('[role="tab"], button').length).toBeGreaterThan(5)
    expect(wrapper.find('[data-testid="priming-result"]').exists()).toBe(true)
  })

  it('does not ask the server while an input is empty', async () => {
    const recorded = installAuthFetch([
      { status: 200, body: REFERENCE_ANSWER },
    ])

    const wrapper = await mountTools(held)
    const before = primingCalls(recorded).length

    // v-model.number on an emptied box gives NaN, not 0. Asking would only
    // earn a 422 at someone who is mid-edit.
    await setInput(wrapper, 'batchVolume', '')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()

    expect(primingCalls(recorded).length).toBe(before)
    expect(wrapper.find('[data-testid="priming-result"]').text()).toContain(
      '-'
    )
  })
})
