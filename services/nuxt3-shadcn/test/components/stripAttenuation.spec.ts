/**
 * Apparent attenuation on the fermentation strip (owner, 12 Dec 2026: "one
 * for each fermenter as small number and then the sum").
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import FermentationStatusStrip from '@/components/batch/FermentationStatusStrip.vue'
import { combinedAttenuation, type SourceLatest } from '@/composables/fermentationSeries/sources'

const src = (key: string, name: string, gravity: number | null, attenuation: number | null): SourceLatest => ({
  key, name, gravity, temperature: 19.5, ph: null, abv: null, attenuation, time: 0,
})

const A = src('device-1', 'iSpindel 1 · FermZilla A', 1.0186, 69.0)
const B = src('device-2', 'iSpindel 2 · FermZilla B', 1.0156, 74.3)
const MANUAL = src('manual', 'Manual', 1.017, 71.7)

describe('combinedAttenuation', () => {
  it('is the mean of the fermenters', () => {
    expect(combinedAttenuation([A, B])).toBeCloseTo(71.65, 5)
  })

  it('leaves a hand-taken reading out when devices have one', () => {
    expect(combinedAttenuation([A, B, MANUAL])).toBeCloseTo(71.65, 5)
  })

  it('falls back to hand-taken readings when no device has a figure', () => {
    expect(combinedAttenuation([src('device-1', 'A', null, null), MANUAL])).toBeCloseTo(71.7, 5)
  })

  it('skips fermenters without a figure and is null with none', () => {
    expect(combinedAttenuation([A, src('device-2', 'B', null, null)])).toBeCloseTo(69.0, 5)
    expect(combinedAttenuation([])).toBeNull()
  })
})

describe('the fermentation strip', () => {
  const mountStrip = (sources: SourceLatest[]) =>
    mount(FermentationStatusStrip, {
      props: { plan: null, sources, colors: {}, asBrewed: null },
      global: { stubs: { Icon: true } },
    })

  // #719: each figure says what it is in words a phone can show ("Att."),
  // not only in a hover title; the batch's figure says it is the batch's.
  it('shows each fermenter its own attenuation, small and labelled, and then the batch', () => {
    const wrapper = mountStrip([A, B])
    const a = wrapper.get('[data-testid="strip-attenuation-device-1"]')
    expect(a.text()).toBe('Att. 69%')
    expect(a.classes()).toContain('text-xs')
    expect(a.classes()).toContain('whitespace-nowrap')
    expect(wrapper.get('[data-testid="strip-attenuation-device-2"]').text()).toBe('Att. 74%')
    expect(wrapper.get('[data-testid="strip-attenuation-batch"]').text()).toBe('Batch att. 72%')
  })

  it('has no batch figure with only one fermenter', () => {
    const wrapper = mountStrip([A])
    expect(wrapper.get('[data-testid="strip-attenuation-device-1"]').text()).toBe('Att. 69%')
    expect(wrapper.find('[data-testid="strip-attenuation-batch"]').exists()).toBe(false)
  })

  // #719: at 390 px the batch figure took a line of its own, because it was
  // a flex item by itself after the fermenters. It now flows in one group
  // with the as-brewed figures, which wrap word by word.
  it('puts the batch figure in the same wrapping group as the as-brewed figures', () => {
    const wrapper = mount(FermentationStatusStrip, {
      props: {
        plan: null,
        sources: [A, B],
        colors: {},
        asBrewed: {
          basis: 'fermenter',
          figures: [{ key: 'og', label: 'OG', unit: '', value: 1.052, planned: 1.05, status: 'measured', note: null }],
        },
      },
      global: { stubs: { Icon: true } },
    })
    const group = wrapper.get('[data-testid="strip-as-brewed"]')
    expect(group.classes()).toContain('flex-wrap')
    expect(group.find('[data-testid="strip-attenuation-batch"]').exists()).toBe(true)
  })

  it('still shows the batch figure when there are no as-brewed figures', () => {
    const wrapper = mountStrip([A, B])
    expect(wrapper.get('[data-testid="strip-as-brewed"] [data-testid="strip-attenuation-batch"]').text())
      .toBe('Batch att. 72%')
  })

  it('shows nothing for a fermenter without a figure yet', () => {
    const wrapper = mountStrip([src('device-1', 'A', null, null), src('device-2', 'B', null, null)])
    expect(wrapper.find('[data-testid="strip-attenuation-device-1"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="strip-attenuation-batch"]').exists()).toBe(false)
  })
})
