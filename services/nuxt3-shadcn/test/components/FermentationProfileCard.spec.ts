import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import FermentationProfileCard from '@/components/batch/FermentationProfileCard.vue'

const fermentationProfiles = [
  { id: 1, name: 'Ale', is_pressurized: false },
  { id: 2, name: 'Pressure Lager', is_pressurized: true },
]
const fermentationSteps = [
  { stepOrder: 0, name: 'Primary', notes: 'Main ferment', temperature: 18, durationDays: 14, pressurePsi: null as number | null },
  { stepOrder: 1, name: 'Cold Crash', stepTypeLabel: 'Crash', temperature: 2, durationDays: 2, pressurePsi: 12 },
]

const base = {
  fermentationProfiles,
  fermentationSteps,
  fermentationChartSteps: [] as unknown[],
  isPressurized: false,
  totalDays: 16,
  loading: false,
  selectedProfileId: '1',
}

describe('BatchFermentationProfileCard (FermentationProfileCard.vue)', () => {
  it('renders steps and total days', () => {
    const text = mount(FermentationProfileCard, { props: base }).text()
    expect(text).toContain('Primary')
    expect(text).toContain('18°C')
    expect(text).toContain('16 days')
    expect(text).toContain('Cold Crash')
  })

  it('shows pressure targets (psi + bar) when pressurized', () => {
    const text = mount(FermentationProfileCard, {
      props: { ...base, isPressurized: true },
    }).text()
    expect(text).toContain('Pressure')
    expect(text).toContain('12 psi')
    expect(text).toContain('0.83 bar') // 12 * 0.0689476 ≈ 0.827 -> 0.83
  })

  it('words a step pressure as everywhere else, the preferred unit big', () => {
    const state = (globalThis as unknown as {
      useState: (k: string, i: () => object) => { value: object }
      clearNuxtState: () => void
    })
    state.clearNuxtState()
    let w = mount(FermentationProfileCard, { props: { ...base, isPressurized: true } })
    expect(w.get('[data-testid="step-pressure-main-1"]').text()).toBe('12 psi')
    expect(w.get('[data-testid="step-pressure-other-1"]').text()).toBe('0.83 bar')

    state.useState('user-preferences', () => ({})).value = { pressureUnit: 'bar' }
    w = mount(FermentationProfileCard, { props: { ...base, isPressurized: true } })
    expect(w.get('[data-testid="step-pressure-main-1"]').text()).toBe('0.83 bar')
    expect(w.get('[data-testid="step-pressure-other-1"]').text()).toBe('12 psi')
    state.clearNuxtState()
  })

  it('shows the empty-profiles state', () => {
    const text = mount(FermentationProfileCard, {
      props: { ...base, fermentationProfiles: [], fermentationSteps: [] },
    }).text()
    expect(text).toContain('No fermentation profiles yet')
  })

  it('emits refresh when the refresh button is clicked', async () => {
    const wrapper = mount(FermentationProfileCard, { props: base })
    const btn = wrapper
      .findAll('button')
      .find((b) => b.attributes('title') === 'Refresh fermentation profiles')
    await btn!.trigger('click')
    expect(wrapper.emitted('refresh')).toBeTruthy()
  })
})
