import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import WaterVolumesCard from '@/components/batch/planning/WaterVolumesCard.vue'

// The Water card shows where each loss figure came from (#457), so a default
// is never read as a description of the pot.
const base = {
  manuallyEdited: false,
  estimatedFinalVolume: '50.0',
  mashWater: 34.5,
  spargeWater: 36,
  totalWater: 70.5,
  mashThickness: 2.5,
  grainAbsorption: 1,
  evapRate: 10,
  trubLoss: 1,
}

describe('WaterVolumesCard: the source beside each loss figure', () => {
  it('shows measured, profile and default sources', () => {
    const wrapper = mount(WaterVolumesCard, {
      props: {
        ...base,
        sources: {
          grainAbsorption: { label: 'measured over 1 brew' },
          evapRate: { label: 'default' },
          trubLoss: { label: 'from profile' },
        },
      },
    })

    expect(wrapper.find('[data-testid="loss-source-grain-absorption"]').text()).toBe(
      'measured over 1 brew'
    )
    expect(wrapper.find('[data-testid="loss-source-evap-rate"]').text()).toBe('default')
    expect(wrapper.find('[data-testid="loss-source-trub-loss"]').text()).toBe('from profile')
  })

  it('shows no source line when none is given', () => {
    const wrapper = mount(WaterVolumesCard, { props: base })

    expect(wrapper.find('[data-testid="loss-source-evap-rate"]').exists()).toBe(false)
  })
})
