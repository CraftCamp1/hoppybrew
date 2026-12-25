/**
 * The recipe page's pitch-rate dialog asks the backend (#428).
 *
 * It used to carry the pitch-rate formula a third time, with its own
 * gravity-to-Plato conversion, and said 185 billion cells for 20 L at 1.050
 * where the Tools tab and the API said 188. Now it sends the same request the
 * Tools tab does and shows the answer, Plato included, from the shared
 * calculator contract the backend replays against the real endpoint. (Since
 * #542 the API's Plato is the standard relation, so the shared figure is 186.)
 *
 * Since the #542 follow-up the packs and the "1 pack + starter" are the API's
 * too: the dialog sends the pack size it offers (100 or 200 billion) as
 * cells_per_package_billions instead of working the starter out itself.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLanguage } from '@/lib/translate'
import { flushPromises, mount } from '@vue/test-utils'
import YeastPitchCalculator from '@/components/recipe/YeastPitchCalculator.vue'
import {
  contractCase,
  installCalculatorApi,
} from '../utils/calculatorContract'

const stubs = {
  // The dialog's content is rendered always; opening it is what the
  // component's v-model:open hears, so the stub offers a button for that.
  Dialog: {
    props: ['open'],
    emits: ['update:open'],
    template:
      '<div><button data-testid="open" @click="$emit(\'update:open\', true)">open</button><slot /></div>',
  },
  DialogTrigger: { template: '<div><slot /></div>' },
  DialogContent: { template: '<div><slot /></div>' },
  DialogHeader: { template: '<div><slot /></div>' },
  DialogTitle: { template: '<div><slot /></div>' },
  DialogDescription: { template: '<div><slot /></div>' },
  DialogFooter: { template: '<div><slot /></div>' },
  // A native select in place of the Radix one, so a choice can be made.
  Select: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><slot /></select>',
  },
  SelectTrigger: { template: '<template />' },
  SelectValue: { template: '<template />' },
  SelectContent: { template: '<slot />' },
  SelectItem: {
    props: ['value'],
    template: '<option :value="value"><slot /></option>',
  },
  Calculator: true,
}

async function settle() {
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

let api: ReturnType<typeof installCalculatorApi>

describe('YeastPitchCalculator', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api = installCalculatorApi()
  })
  afterEach(() => {
    setLanguage('en')
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('groups millilitres in the selected language', () => {
    setLanguage('cs')
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    expect(wrapper.text()).toContain(`${(20000).toLocaleString('cs')} mL`)
    wrapper.unmount()
  })

  it('asks nothing while the dialog is closed', async () => {
    // It sits on every recipe page; a request per page view would be waste.
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    await settle()

    expect(api.to('/calculators/yeast-starter')).toHaveLength(0)
    expect(wrapper.get('[data-testid="pitch-cells"]').text()).toBe('- billion')
    wrapper.unmount()
  })

  it("shows the backend's cells and Plato once opened", async () => {
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    await wrapper.get('[data-testid="open"]').trigger('click')
    await settle()

    expect(api.to('/calculators/yeast-starter').at(-1)?.body).toEqual(
      contractCase('yeast-recipe-dialog').request
    )
    // 185.8 billion: the same figure as the Tools tab. 1.050 is 12.39 degP by
    // the standard relation the backend uses since #542 (12.5 by points / 4).
    expect(wrapper.get('[data-testid="pitch-cells"]').text()).toBe('186 billion')
    expect(wrapper.get('[data-testid="pitch-plato"]').text()).toBe('12.4°P')
    // Whole packs to pitch straight, and the starter for one, as the API
    // says: 85.8 billion short of a 100 billion pack is the 1 L minimum.
    expect(wrapper.get('[data-testid="pitch-packs"]').text()).toBe('2')
    expect(wrapper.get('[data-testid="pitch-starter"]').text()).toBe(
      '1.0 L starter recommended'
    )
    wrapper.unmount()
  })

  it("asks for a 200 billion pack and shows the backend's packs and starter", async () => {
    // The dialog used to work this out itself: 1.9 packs and a 1.0 L starter
    // from its own loop. The API grows the 171.6 billion one pack is short
    // at 1 L per 100 billion: 1716 mL.
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    await wrapper.get('[data-testid="open"]').trigger('click')
    const [pitchRate, yeastType] = wrapper.findAll('select')
    await pitchRate.setValue('1.5')
    await yeastType.setValue('liquid_xl')
    await settle()

    const sent = api.to('/calculators/yeast-starter').at(-1)?.body
    expect(sent).toEqual(contractCase('yeast-recipe-dialog-200b').request)
    expect(sent.cells_per_package_billions).toBe(200)
    expect(wrapper.get('[data-testid="pitch-cells"]').text()).toBe('372 billion')
    expect(wrapper.get('[data-testid="pitch-packs"]').text()).toBe('2')
    expect(wrapper.get('[data-testid="pitch-starter"]').text()).toBe(
      '1.7 L starter recommended'
    )
    wrapper.unmount()
  })

  it('shows no starter when one pack of the size chosen is enough', async () => {
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    await wrapper.get('[data-testid="open"]').trigger('click')
    await wrapper.findAll('select')[1].setValue('dry')
    await settle()

    expect(api.to('/calculators/yeast-starter').at(-1)?.body).toEqual(
      contractCase('yeast-recipe-dialog-200b-one-pack').request
    )
    expect(wrapper.get('[data-testid="pitch-packs"]').text()).toBe('1')
    expect(wrapper.find('[data-testid="pitch-starter"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('sends the pitch rate the brewer picks', async () => {
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 23, initialOG: 1.048 },
      global: { stubs },
    })
    await wrapper.get('[data-testid="open"]').trigger('click')
    await wrapper.findAll('select')[0].setValue('1.0')
    await settle()

    expect(api.to('/calculators/yeast-starter').at(-1)?.body).toEqual(
      contractCase('yeast-recipe-dialog-lager').request
    )
    expect(wrapper.get('[data-testid="pitch-cells"]').text()).toBe('274 billion')
    expect(wrapper.get('[data-testid="pitch-plato"]').text()).toBe('11.9°P')
    // The dialog's own loop said 1.5 L here; the API says 1740 mL.
    expect(wrapper.get('[data-testid="pitch-packs"]').text()).toBe('3')
    expect(wrapper.get('[data-testid="pitch-starter"]').text()).toBe(
      '1.7 L starter recommended'
    )
    wrapper.unmount()
  })

  it('names the empty box instead of asking', async () => {
    const wrapper = mount(YeastPitchCalculator, {
      props: { initialBatchSize: 20, initialOG: 1.05 },
      global: { stubs },
    })
    await wrapper.get('[data-testid="open"]').trigger('click')
    await wrapper.get('#batch-size').setValue('')
    await settle()

    expect(api.to('/calculators/yeast-starter')).toHaveLength(0)
    expect(wrapper.get('[data-testid="pitch-missing"]').text()).toBe(
      'Enter Batch Size to get a result.'
    )
    wrapper.unmount()
  })
})
