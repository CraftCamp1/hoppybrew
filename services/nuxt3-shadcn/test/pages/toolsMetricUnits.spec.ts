/**
 * The Tools page in litres, kilograms, grams and Celsius (T12, GitHub #401).
 *
 * Six of the ten tabs computed in the browser, and the copy they computed with
 * was the imperial one: the IBU tab asked for ounces and gallons and the
 * colour tab for pounds and gallons, while `composables/useCalculators.ts` sat
 * beside them already metric and already returning EBC. T12 deleted the page's
 * copies and pointed the tabs at the composable.
 *
 * #428 then removed the composable's formulas too: each tab asks its endpoint.
 * So these tests assert what the brewer reads off the page for an input he
 * would actually type -- a 20 L batch, a 67 C mash, 5 kg of grain -- through
 * the real page, with the backend's answers served from the shared calculator
 * contract (`services/backend/tests/fixtures/calculator_contract.json`),
 * which the backend's own tests replay against the real endpoints.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import Tools from '@/pages/tools.vue'
import Tabs from '@/components/ui/tabs/Tabs.vue'
import TabsList from '@/components/ui/tabs/TabsList.vue'
import {
  installCalculatorApi,
  PRIMING_DEFAULT,
} from '../utils/calculatorContract'

// The hop schedule optimizer is a heavy child with its own requests; it has
// its own test below.
vi.mock('~/components/tools/HopScheduleOptimizer.vue', () => ({
  default: { name: 'HopScheduleOptimizer', template: '<div />' },
}))

const mountOptions = {
  global: {
    stubs: {
      // Every tab's content has to render for its panel to be readable here;
      // driving the Radix tab widget is what the Playwright screenshots do.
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

/** The label text for an input, as the brewer reads it. */
function labelFor(wrapper: ReturnType<typeof mount>, id: string): string {
  const label = wrapper
    .findAll('label')
    .find((l) => l.attributes('for') === id)
  return label ? label.text() : ''
}

/** Past the debounce, and the contract's answer rendered. */
async function settle() {
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

async function mountSettled() {
  const wrapper = mount(Tools, mountOptions)
  await settle()
  return wrapper
}

let api: ReturnType<typeof installCalculatorApi>

describe('Tools page units', () => {
  // Since #428 every tab asks its endpoint; the contract answers exactly what
  // the backend does (test_calculator_contract.py holds it to that).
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

  it('asks for hop weight in grams and batch size in litres', () => {
    const wrapper = mount(Tools, mountOptions)

    expect(labelFor(wrapper, 'hopWeight')).toBe('Hop Weight (g)')
    expect(labelFor(wrapper, 'batchSize')).toBe('Batch Size (L)')
    // And it starts on a batch somebody in Europe would brew.
    expect(
      (wrapper.find('#batchSize').element as HTMLInputElement).value
    ).toBe('20')
    expect(
      (wrapper.find('#hopWeight').element as HTMLInputElement).value
    ).toBe('28')
  })

  it('asks for grain in kilograms and the colour batch in litres', () => {
    const wrapper = mount(Tools, mountOptions)

    expect(labelFor(wrapper, 'grainWeight')).toBe('Grain Weight (kg)')
    expect(labelFor(wrapper, 'batchSizeSRM')).toBe('Batch Size (L)')
  })

  it('has no ounce, pound, gallon or Fahrenheit label left on it', () => {
    const wrapper = mount(Tools, mountOptions)
    const labels = wrapper.findAll('label').map((l) => l.text())

    for (const label of labels) {
      expect(label).not.toMatch(/\(oz\)|\(lbs?\)|\(gal\)|\(°F\)/)
    }
  })

  it('computes IBU from grams and litres', async () => {
    // 28 g of 12 % hops, 60 min, 20 L at 1.050. Tinseth's utilization is
    // 0.23066, so 0.12 * 28 * 1000 * 0.23066 / 20 = 38.8 IBU.
    const wrapper = await mountSettled()

    expect(wrapper.text()).toContain('38.8 IBU')
    expect(api.to('/calculators/ibu').at(-1)?.body).toEqual({
      alpha_acid: 12,
      weight_g: 28,
      boil_time_min: 60,
      batch_size_l: 20,
      gravity: 1.05,
    })
  })

  it('leads the colour tab with EBC and keeps SRM beside it', async () => {
    // 4.5 kg of 6 EBC malt in 20 L. 6 EBC is 2.37 degL, Morey's input, so
    // 4.67 SRM, which is 9.20 EBC. EBC leads because malt is labelled in it.
    const wrapper = await mountSettled()

    expect(api.to('/calculators/srm').at(-1)?.body).toMatchObject({
      grain_color: 6,
      color_unit: 'ebc',
    })
    expect(wrapper.get('[data-testid="ebc"]').text()).toBe('9.2 EBC')
    expect(wrapper.get('[data-testid="srm"]').text()).toBe('4.7 SRM')
  })

  it('sends the colour scale the brewer picked, not a converted number', async () => {
    // 4.5 kg of 3 degL malt in 20 L: MCU 5.63, 4.88 SRM, 9.62 EBC (#427).
    const wrapper = await mountSettled()

    await wrapper.find('#grainColor').setValue(3)
    await wrapper.find('#grainColorUnit').setValue('lovibond')
    await settle()

    expect(api.to('/calculators/srm').at(-1)?.body).toMatchObject({
      grain_color: 3,
      color_unit: 'lovibond',
    })
    expect(wrapper.get('[data-testid="ebc"]').text()).toBe('9.6 EBC')
    expect(wrapper.get('[data-testid="srm"]').text()).toBe('4.9 SRM')
  })

  it('computes strike water in litres and Celsius', async () => {
    // 5 kg at 20 C, 67 C target, 3 L/kg: 15 L at 73.4 C. The backend used to
    // answer this question in Fahrenheit and overshoot it by 7.7 C.
    const wrapper = await mountSettled()

    expect(wrapper.get('[data-testid="strike-volume"]').text()).toContain('15.0')
    expect(
      wrapper.get('[data-testid="strike-temperature"]').text()
    ).toContain('73.4')
  })

  it('computes dilution in litres', async () => {
    // 20 L of 1.060 to 1.050 is 24 L total, so 4 L of water.
    const wrapper = await mountSettled()

    expect(wrapper.text()).toContain('Final Volume: 24.0 L')
  })

  it('computes the pitch rate from litres', async () => {
    // 20 L at 1.050 is 12.39 degP (the standard relation, #542), so
    // 0.75 * 20 * 12.39 = 185.8 billion cells.
    const wrapper = await mountSettled()

    expect(wrapper.get('[data-testid="yeast-billion"]').text()).toContain('186')
    expect(api.to('/calculators/yeast-starter').at(-1)?.body).toMatchObject({
      pitch_rate: 0.75,
    })
  })

  it('asks for the lager pitch rate when the brewer picks lager', async () => {
    const wrapper = await mountSettled()

    await wrapper.find('#yeastType').setValue('lager')
    await settle()

    expect(api.to('/calculators/yeast-starter').at(-1)?.body).toMatchObject({
      pitch_rate: 1.5,
    })
    expect(wrapper.get('[data-testid="yeast-billion"]').text()).toContain('372')
  })

  it('tracks a typed-in metric batch size through the IBU answer', async () => {
    const wrapper = await mountSettled()

    // Half the volume, double the bitterness.
    await wrapper.find('#batchSize').setValue(10)
    await settle()

    expect(wrapper.text()).toContain('77.5 IBU')
  })
})

describe('the tab strip (#401)', () => {
  // The page asks its endpoints on mount; answer them rather than let the
  // requests fall through to a network that is not there.
  beforeEach(() => {
    installCalculatorApi({
      '/calculators/priming-sugar': () => ({ status: 200, body: PRIMING_DEFAULT }),
    })
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lets the shared TabsList grow when its triggers wrap', () => {
    // The bug was a fixed h-10 on a list that wraps to three rows: the other
    // two rows were drawn over the card below it. jsdom does no layout, so
    // what is checkable here is that the height is no longer pinned -- the
    // picture of it is in the Playwright screenshots for this task.
    // TabsList needs a Tabs root above it for Radix's injected context.
    const wrapper = mount(
      {
        components: { Tabs, TabsList },
        template:
          '<Tabs default-value="a"><TabsList><button>ABV</button></TabsList></Tabs>',
      },
      {}
    )
    const classes = wrapper.find('div[class*="min-h-10"]').attributes('class')
      || ''

    expect(classes).toContain('min-h-10')
    expect(classes).toContain('flex-wrap')
    expect(classes.split(/\s+/)).not.toContain('h-10')
  })

  it('gives the Tools strip three columns on a phone and ten on a desktop', () => {
    const wrapper = mount(Tools, {
      global: {
        stubs: {
          ...mountOptions.global.stubs,
          // Keep the real list so its class is readable, but not the Radix
          // behaviour behind it.
          TabsList: { template: '<div :class="$attrs.class"><slot /></div>' },
        },
      },
    })
    const strip = wrapper.find('div[class*="grid-cols-3"]')

    expect(strip.exists()).toBe(true)
    const classes = strip.attributes('class') || ''
    expect(classes).toContain('grid-cols-3')
    expect(classes).toContain('sm:grid-cols-5')
    expect(classes).toContain('lg:grid-cols-10')
    expect(classes).toContain('h-auto')
    // The four-column grid is what put ten triggers into three clipped rows.
    expect(classes.split(/\s+/)).not.toContain('grid-cols-4')
  })

  it('still offers all ten calculators', () => {
    const wrapper = mount(Tools, mountOptions)
    const triggers = wrapper.findAll('button').map((b) => b.text())

    for (const name of [
      'ABV',
      'IBU',
      'Colour',
      'Priming',
      'Strike Water',
      'Dilution',
      'Yeast',
      'Water Adjust',
      'Hop Schedule',
      'Hop Decay',
    ]) {
      expect(triggers).toContain(name)
    }
  })
})
