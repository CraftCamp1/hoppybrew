/**
 * Every Tools tab asks its endpoint, and prints the endpoint's answer (#428).
 *
 * The tabs used to compute in the browser from a second copy of each formula.
 * Now they send a request; this spec mounts the real page in front of the
 * shared calculator contract (`services/backend/tests/fixtures/
 * calculator_contract.json`), which the backend's own tests replay against the
 * real endpoints. A request the page builds that is not in the contract gets a
 * 422, so "every default request matched a case" is the same as "the backend
 * accepts what this page sends and answers what this page shows".
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Tools from '@/pages/tools.vue'
import {
  contractCase,
  contractCases,
  installCalculatorApi,
  PRIMING_DEFAULT,
} from '../utils/calculatorContract'

vi.mock('~/components/tools/HopScheduleOptimizer.vue', () => ({
  default: { name: 'HopScheduleOptimizer', template: '<div />' },
}))

const mountOptions = {
  global: {
    stubs: {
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

async function settle() {
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

let api: ReturnType<typeof installCalculatorApi>

async function mountSettled() {
  const wrapper = mount(Tools, mountOptions)
  await settle()
  return wrapper
}

const text = (wrapper: ReturnType<typeof mount>, testid: string) =>
  wrapper.get(`[data-testid="${testid}"]`).text()

/** The cases the page sends with nothing typed in. */
const DEFAULT_CASES = [
  'abv-default',
  'ibu-default',
  'colour-default',
  'strike-default',
  'dilution-default',
  'yeast-ale',
  'hop-decay-default',
  'mash-ph-tools-default',
]

describe('Tools page against the calculator contract', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api = installCalculatorApi({
      '/calculators/priming-sugar': () => ({ status: 200, body: PRIMING_DEFAULT }),
    })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('sends exactly the contract requests on a fresh page', async () => {
    const wrapper = await mountSettled()

    for (const name of DEFAULT_CASES) {
      const c = contractCase(name)
      const sent = api.to(c.path).map((r) => r.body)
      expect(sent, name).toContainEqual(c.request)
    }
    // Nothing the page sent fell outside the contract: no error line anywhere.
    expect(wrapper.find('[data-testid$="-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('asks every calculator with a POST', async () => {
    const wrapper = await mountSettled()
    const calculatorCalls = api.recorded.filter((r) =>
      r.path.startsWith('/calculators/')
    )
    expect(calculatorCalls.length).toBeGreaterThanOrEqual(DEFAULT_CASES.length)
    for (const call of calculatorCalls) expect(call.method).toBe('POST')
    wrapper.unmount()
  })

  it('names a page in the contract for every tools case', () => {
    // The backend checks the named page really calls the path; this checks
    // the cases this spec leans on are the page's.
    for (const name of DEFAULT_CASES) {
      expect(contractCase(name).page).toBe('pages/tools.vue')
    }
    expect(contractCases.length).toBeGreaterThan(DEFAULT_CASES.length)
  })

  it('prints the answers the backend gives', async () => {
    const wrapper = await mountSettled()

    expect(text(wrapper, 'abv')).toContain('5.25')
    expect(text(wrapper, 'ibu')).toBe('38.8 IBU')
    expect(text(wrapper, 'ebc')).toBe('9.2 EBC')
    expect(text(wrapper, 'strike-temperature')).toContain('73.4')
    expect(text(wrapper, 'dilution-volume')).toContain('4.0')
    // 185.8: 188 before #542 moved the starter to the standard Plato relation.
    expect(text(wrapper, 'yeast-billion')).toContain('186')
    expect(text(wrapper, 'hop-current-alpha')).toContain('8.41')
    expect(text(wrapper, 'hop-remaining')).toContain('70')
    expect(text(wrapper, 'hop-dose')).toContain('40.0')
    expect(text(wrapper, 'mash-ph')).toContain('5.73')
    expect(text(wrapper, 'mash-ph')).toContain('± 0.15')
    wrapper.unmount()
  })

  it('follows a typed gravity to the strong-beer answer', async () => {
    const wrapper = await mountSettled()

    await wrapper.find('#og').setValue(1.08)
    await wrapper.find('#fg').setValue(1.012)
    await settle()

    expect(api.to('/calculators/abv').at(-1)?.body).toEqual(
      contractCase('abv-strong').request
    )
    expect(text(wrapper, 'abv')).toContain('8.93')
    wrapper.unmount()
  })

  it('leaves the hop dose out of the question when there is no dose', async () => {
    const wrapper = await mountSettled()

    await wrapper.find('#hop-recipe-wt').setValue(0)
    await settle()

    expect(api.to('/calculators/hop-decay').at(-1)?.body).toEqual(
      contractCase('hop-decay-no-dose').request
    )
    expect(wrapper.find('[data-testid="hop-dose"]').exists()).toBe(false)
    expect(text(wrapper, 'hop-current-alpha')).toContain('8.41')
    wrapper.unmount()
  })

  it("shows the server's reason when it refuses, and marks the kept figure", async () => {
    vi.unstubAllGlobals()
    api = installCalculatorApi({
      '/calculators/priming-sugar': () => ({ status: 200, body: PRIMING_DEFAULT }),
      '/calculators/abv': (body) =>
        body.final_gravity > body.original_gravity
          ? {
              status: 422,
              body: { detail: 'Final gravity cannot exceed original gravity.' },
            }
          : { status: 200, body: { abv: 5.25 } },
    })
    const wrapper = await mountSettled()
    expect(text(wrapper, 'abv')).toContain('5.25')

    await wrapper.find('#fg').setValue(1.06)
    await settle()

    const error = text(wrapper, 'abv-error')
    expect(error).toContain('Final gravity cannot exceed original gravity.')
    expect(error).toContain('from your previous entry')
    wrapper.unmount()
  })
})

describe('Tools -> Water tab mash pH (#429)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api = installCalculatorApi({
      '/calculators/priming-sugar': () => ({ status: 200, body: PRIMING_DEFAULT }),
    })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('sends the grain bill, its colour scale and the mash water', async () => {
    const wrapper = await mountSettled()
    const sent = api.to('/calculators/water-chemistry').at(-1)?.body

    expect(sent.grist).toEqual([
      { name: 'Pilsner malt', weight_kg: 5, color: 3.5 },
    ])
    expect(sent.color_unit).toBe('ebc')
    expect(sent.mash_water_l).toBe(20)
    expect(sent).not.toHaveProperty('grain_bill_kg')
    wrapper.unmount()
  })

  it('explains the estimate: grist pH, residual alkalinity, thickness', async () => {
    const wrapper = await mountSettled()
    const detail = text(wrapper, 'mash-ph-detail')

    expect(detail).toContain('5.75')
    expect(detail).toContain('-0.29')
    expect(detail).toContain('4.0 L/kg')
    expect(text(wrapper, 'mash-ph-verdict')).toBe('Outside 5.2-5.6')
    wrapper.unmount()
  })

  it('asks again with every malt when one is added', async () => {
    const wrapper = await mountSettled()
    const before = api.to('/calculators/water-chemistry').length

    await wrapper.get('[data-testid="mash-malt-add"]').trigger('click')
    await settle()

    const calls = api.to('/calculators/water-chemistry')
    expect(calls.length).toBe(before + 1)
    expect(calls.at(-1)?.body.grist).toHaveLength(2)
    expect(calls.at(-1)?.body.grist[1]).toEqual({ weight_kg: 0.5, color: 120 })
    wrapper.unmount()
  })
})
