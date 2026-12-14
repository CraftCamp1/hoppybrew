/**
 * The equipment card's suggestions (#457): a measured figure that differs
 * from the typed one is offered, never written without a second "Set it".
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import EquipmentProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const KETTLE: EquipmentProfileRow = {
  id: 7, name: 'Kettle 70', version: 2,
  max_volume: 70, tun_volume: 40, trub_chiller_loss: 2, lauter_deadspace: 2,
  top_up_water: 0, top_up_kettle: 0, hop_utilization: 100, calc_boil_volume: true,
  tun_weight: 5, tun_specific_heat: 0.38, evap_rate: 0, brewhouse_efficiency: 75,
  measured_from_brews: {
    evaporation_pct_per_h: { mean: 10.6, brews: 4 },
    evaporation_l_per_h: { mean: 3.1, brews: 4 },
    trub_chiller_loss_l: { mean: 2, brews: 3 },
  },
}

const card = (item: EquipmentProfileRow = KETTLE) =>
  mount(EquipmentProfileCard, { props: { equipmentItem: item }, global: { stubs: { Icon: true } } })

describe('EquipmentProfileCard: measured figures offered', () => {
  it('offers the evaporation the brews measured, beside what the profile says', () => {
    const wrapper = card()
    const offer = wrapper.find('[data-testid="equipment-suggestion-evap_rate"]')
    expect(offer.text()).toContain('10.6 %/h (3.1 L/h)')
    expect(offer.text()).toContain('over 4 brews')
    expect(offer.text()).toContain('Profile says 0.0 %/h.')
    // Already matching: not offered.
    expect(wrapper.find('[data-testid="equipment-suggestion-trub_chiller_loss"]').exists()).toBe(false)
  })

  it('asks once more, and only then sends it', async () => {
    const wrapper = card()
    await wrapper.find('[data-testid="equipment-suggestion-use-evap_rate"]').trigger('click')
    expect(wrapper.emitted('apply-measured')).toBeUndefined()
    expect(wrapper.text()).toContain('Set evaporation to 10.6 %/h (3.1 L/h) on this profile?')

    await wrapper.find('[data-testid="equipment-suggestion-confirm-evap_rate"]').trigger('click')
    const [[item, suggestion]] = wrapper.emitted('apply-measured') as [EquipmentProfileRow, { field: string; value: number }][]
    expect(item.id).toBe(7)
    expect(suggestion).toMatchObject({ field: 'evap_rate', value: 10.6 })
  })

  it('offers nothing without measured brews', () => {
    const wrapper = card({ ...KETTLE, measured_from_brews: {} })
    expect(wrapper.find('[data-testid="equipment-suggestions"]').exists()).toBe(false)
  })
})
