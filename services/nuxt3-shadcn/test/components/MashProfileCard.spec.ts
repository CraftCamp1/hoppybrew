import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MashProfileCard from '@/components/batch/MashProfileCard.vue'

const mashProfiles = [
  { id: 1, name: 'Single Infusion' },
  { id: 2, name: 'Step Mash' },
]
const mashSteps = [
  { name: 'Saccharification', description: 'Convert starches', temperature: 67, time: 60 },
  { name: 'Mash Out', temperature: 76, time: 10 },
]

const base = {
  mashProfiles,
  mashSteps,
  totalMashTime: 70,
  loading: false,
  mashChartSteps: [] as unknown[],
  selectedProfileId: 1,
}

describe('BatchMashProfileCard (MashProfileCard.vue)', () => {
  it('renders steps and total mash time', () => {
    const text = mount(MashProfileCard, { props: base }).text()
    expect(text).toContain('Saccharification')
    expect(text).toContain('67°C')
    expect(text).toContain('70 min')
    expect(text).toContain('Mash Out')
  })

  it('shows the loading state', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, loading: true, mashProfiles: [], mashSteps: [] },
    }).text()
    expect(text).toContain('Loading mash profiles')
  })

  it('shows the empty-profiles state', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, mashProfiles: [], mashSteps: [] },
    }).text()
    expect(text).toContain('No mash profiles yet')
  })

  it('shows the no-selection state when there are no steps', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, mashSteps: [] },
    }).text()
    expect(text).toContain('No mash profile selected')
  })

  it('emits refresh when the refresh button is clicked', async () => {
    const wrapper = mount(MashProfileCard, { props: base })
    const refreshBtn = wrapper
      .findAll('button')
      .find((b) => b.attributes('title') === 'Refresh mash profiles')
    await refreshBtn!.trigger('click')
    expect(wrapper.emitted('refresh')).toBeTruthy()
  })
})
