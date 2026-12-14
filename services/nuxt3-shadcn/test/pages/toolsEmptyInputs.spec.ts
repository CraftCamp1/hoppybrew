/**
 * An emptied number box on the Tools page is not a number (#431).
 *
 * Every box is `v-model.number`, and clearing one leaves `''` behind, not 0.
 * The tabs that compute in the browser passed that straight into the formula:
 * the IBU and colour tabs printed "Infinity" (reported as "NaN" from a real
 * browser), and the strike-water and water tabs concatenated strings and then
 * crashed the render on `toFixed`. The Priming tab already waited for a
 * complete form before asking the server; these are the same rule for the
 * tabs that never had a request to protect.
 *
 * Each test empties one real box on the real page and reads what the brewer
 * would: a dash where the number was, and a line naming the box to fill.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import Tools from '@/pages/tools.vue'
import { formatResult, missingInput } from '@/composables/useCalculators'
import {
  installCalculatorApi,
  PRIMING_DEFAULT,
} from '../utils/calculatorContract'

vi.mock('~/components/tools/HopScheduleOptimizer.vue', () => ({
  default: { name: 'HopScheduleOptimizer', template: '<div />' },
}))

const mountOptions = {
  global: {
    stubs: {
      // Every tab's content has to render for its panel to be readable.
      Tabs: { template: '<div><slot /></div>' },
      TabsList: { template: '<div><slot /></div>' },
      TabsTrigger: { template: '<button><slot /></button>' },
      TabsContent: { template: '<div><slot /></div>' },
      Button: { template: '<button><slot /></button>' },
      NuxtLink: { template: '<a><slot /></a>' },
    },
  },
}

const text = (wrapper: ReturnType<typeof mount>, testid: string) =>
  wrapper.get(`[data-testid="${testid}"]`).text()

/** Past the debounce, and the contract's answer rendered (#428). */
async function settle() {
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

describe('missingInput', () => {
  it('names the first box that holds no number, in the order given', () => {
    expect(missingInput({ A: 1, B: '', C: Number.NaN })).toBe('B')
    expect(missingInput({ A: Number.NaN, B: '' })).toBe('A')
    expect(missingInput({ A: undefined })).toBe('A')
    expect(missingInput({ A: null })).toBe('A')
    expect(missingInput({ A: Infinity })).toBe('A')
  })

  it('accepts zero and negatives: they are numbers the brewer typed', () => {
    expect(missingInput({ A: 0, B: -2.5, C: 1.05 })).toBeNull()
  })
})

describe('formatResult', () => {
  it('prints a number and dashes anything that is not one', () => {
    expect(formatResult(38.756, 1)).toBe('38.8')
    expect(formatResult(0, 2)).toBe('0.00')
    expect(formatResult(Number.NaN, 1)).toBe('-')
    expect(formatResult(Infinity, 1)).toBe('-')
    expect(formatResult(null, 1)).toBe('-')
    expect(formatResult(undefined, 1)).toBe('-')
  })
})

describe('Tools page with an emptied box', () => {
  // The tabs ask the backend since #428; the contract answers as it would.
  beforeEach(() => {
    vi.useFakeTimers()
    // Priming is not in the contract; it has its own spec.
    installCalculatorApi({
      '/calculators/priming-sugar': () => ({ status: 200, body: PRIMING_DEFAULT }),
    })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  /** [box id, the result testids that must read a dash, the missing-line testid, the label named] */
  const cases: Array<[string, string[], string, string]> = [
    ['og', ['abv'], 'abv-missing', 'Original Gravity'],
    ['batchSize', ['ibu'], 'ibu-missing', 'Batch Size'],
    ['alpha', ['ibu'], 'ibu-missing', 'Alpha Acid'],
    ['grainWeight', ['ebc', 'srm'], 'colour-missing', 'Grain Weight'],
    [
      'waterToGrainRatio',
      ['strike-volume', 'strike-temperature'],
      'strike-missing',
      'Water to Grain Ratio',
    ],
    [
      'targetTemp',
      ['strike-volume', 'strike-temperature'],
      'strike-missing',
      'Target Mash Temperature',
    ],
    ['currentVolume', ['dilution-volume'], 'dilution-missing', 'Current Volume'],
    [
      'batchVolumeYeast',
      ['yeast-billion', 'yeast-packages'],
      'yeast-missing',
      'Batch Volume',
    ],
    [
      'hop-days',
      ['hop-current-alpha', 'hop-remaining'],
      'hop-missing',
      'Days Stored',
    ],
  ]

  it.each(cases)(
    'emptying #%s shows a dash and names the box',
    async (id, results, missing, label) => {
      const wrapper = mount(Tools, mountOptions)
      // Nothing is missing on a fresh page.
      expect(wrapper.find(`[data-testid="${missing}"]`).exists()).toBe(false)

      await wrapper.find(`#${id}`).setValue('')

      for (const testid of results) {
        expect(text(wrapper, testid)).toMatch(/^-( ?(%|IBU|EBC|SRM))?$/)
      }
      expect(text(wrapper, missing)).toBe(`Enter ${label} to get a result.`)
      wrapper.unmount()
    }
  )

  it('never prints NaN or Infinity, whichever box is emptied', async () => {
    // One page, every box in turn: emptied, read, and put back. All forty-odd
    // boxes, not a hand-picked few.
    const wrapper = mount(Tools, mountOptions)
    const boxes = wrapper
      .findAll('input[type="number"]')
      .filter((input) => !!input.attributes('id'))
    expect(boxes.length).toBeGreaterThan(35)

    for (const box of boxes) {
      const original = (box.element as HTMLInputElement).value
      await box.setValue('')
      expect(
        wrapper.text(),
        `after emptying #${box.attributes('id')}`
      ).not.toMatch(/NaN|Infinity/)
      await box.setValue(original)
    }
    // And the page is back where it started, with nothing reported missing.
    expect(wrapper.text()).not.toContain('to get a result.')
    wrapper.unmount()
  })

  it('holds the water results back until every box has a number', async () => {
    const wrapper = mount(Tools, mountOptions)
    expect(wrapper.find('[data-testid="water-results"]').exists()).toBe(true)

    await wrapper.find('#srcCa').setValue('')

    expect(wrapper.find('[data-testid="water-results"]').exists()).toBe(false)
    expect(text(wrapper, 'water-missing')).toBe(
      'Enter Source Calcium to get a result.'
    )

    await wrapper.find('#srcCa').setValue(50)
    expect(wrapper.find('[data-testid="water-results"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="water-missing"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('comes back to the answer when the box is filled in again', async () => {
    const wrapper = mount(Tools, mountOptions)
    await wrapper.find('#batchSize').setValue('')
    expect(text(wrapper, 'ibu')).toBe('- IBU')

    await wrapper.find('#batchSize').setValue(20)
    await settle()
    expect(text(wrapper, 'ibu')).toBe('38.8 IBU')
    expect(wrapper.find('[data-testid="ibu-missing"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('dashes a division by zero instead of printing Infinity', async () => {
    // A target of 1.000 has no gravity points to dilute down to.
    const wrapper = mount(Tools, mountOptions)
    await wrapper.find('#targetGravityDilute').setValue(1)
    expect(text(wrapper, 'dilution-volume')).toBe('-')
    expect(wrapper.text()).toContain('Final Volume: - L')
    wrapper.unmount()
  })

  it('keeps a typed zero as a zero', async () => {
    // 0 is an answer the brewer gave; only an empty box is "missing".
    const wrapper = mount(Tools, mountOptions)
    await wrapper.find('#hopWeight').setValue(0)
    await settle()
    expect(text(wrapper, 'ibu')).toBe('0.0 IBU')
    expect(wrapper.find('[data-testid="ibu-missing"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
