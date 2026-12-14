import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquipmentProfileCard from '@/components/batch/EquipmentProfileCard.vue'

// `max_volume` rather than `batch_size` (#451): the card's "Max Capacity"
// row was reading a batch size all along, which is not a capacity -- it was
// whatever volume the recipe this profile was copied from happened to use.
const equipment = {
  name: 'BrewZilla 35L',
  max_volume: 35,
  brewhouse_efficiency: 72,
  evap_rate: 8,
  trub_chiller_loss: 1.5,
}

describe('BatchEquipmentProfileCard (EquipmentProfileCard.vue)', () => {
  it('renders the equipment figures when set', () => {
    const text = mount(EquipmentProfileCard, { props: { equipment } }).text()
    expect(text).toContain('BrewZilla 35L')
    expect(text).toContain('35 L')
    expect(text).toContain('72%')
    expect(text).toContain('8%/hr')
    expect(text).toContain('1.5L')
  })

  it('says so when the capacity is unknown, rather than showing 0', () => {
    // An imported profile has no capacity until somebody types one -- the
    // name is the only place a Brewfather export states it, and not every
    // name does (a plain "Brew pot", say).
    const text = mount(EquipmentProfileCard, {
      props: { equipment: { ...equipment, max_volume: null } },
    }).text()
    expect(text).toContain('Not set')
    expect(text).not.toContain('0 L')
  })

  it('says where each figure came from: typed in the profile', () => {
    const wrapper = mount(EquipmentProfileCard, { props: { equipment } })

    expect(wrapper.find('[data-testid="source-evap-rate"]').text()).toBe('from profile')
    expect(wrapper.find('[data-testid="source-trub-loss"]').text()).toBe('from profile')
    expect(wrapper.find('[data-testid="source-brewhouse-efficiency"]').text()).toBe('from profile')
  })

  it('labels a typed 0 as the default it falls back on (#457)', () => {
    // Every live profile has evap_rate 0. The card used to show "10%/hr" for
    // it with nothing to say the number was made up.
    const wrapper = mount(EquipmentProfileCard, {
      props: { equipment: { ...equipment, evap_rate: 0, trub_chiller_loss: 0 } },
    })

    expect(wrapper.text()).toContain('10%/hr')
    expect(wrapper.find('[data-testid="source-evap-rate"]').text()).toBe('default')
    expect(wrapper.text()).toContain('2L')
    expect(wrapper.find('[data-testid="source-trub-loss"]').text()).toBe('default')
  })

  it('shows what the brews on this pot measured, over how many (#457)', () => {
    const wrapper = mount(EquipmentProfileCard, {
      props: {
        equipment: {
          ...equipment,
          evap_rate: 0,
          measured_from_brews: {
            evaporation_pct_per_h: { mean: 9.6, brews: 3 },
            trub_chiller_loss_l: { mean: 3.25, brews: 1 },
            brewhouse_efficiency_pct: { mean: null, brews: 0 },
          },
        },
      },
    })

    expect(wrapper.text()).toContain('9.6%/hr')
    expect(wrapper.find('[data-testid="source-evap-rate"]').text()).toBe('measured over 3 brews')
    expect(wrapper.text()).toContain('3.25L')
    expect(wrapper.find('[data-testid="source-trub-loss"]').text()).toBe('measured over 1 brew')
    // Not measured: the typed 72 % stands.
    expect(wrapper.find('[data-testid="source-brewhouse-efficiency"]').text()).toBe('from profile')
  })

  it('shows the empty state when no equipment is selected', () => {
    const text = mount(EquipmentProfileCard, { props: { equipment: null } }).text()
    expect(text).toContain('No equipment selected')
    expect(text).toContain('Select Equipment')
  })

  it('emits edit from the header pencil button', async () => {
    const wrapper = mount(EquipmentProfileCard, { props: { equipment } })
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('edit')).toBeTruthy()
  })

  it('emits edit from the empty-state select button', async () => {
    const wrapper = mount(EquipmentProfileCard, { props: { equipment: null } })
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('edit')).toBeTruthy()
  })

  it('offers a way to change the equipment once some is set', async () => {
    // The header pencil is off-screen on a phone -- the planning top row
    // renders wider than the viewport and an ancestor clips it -- so the
    // populated card needs a control of its own. Before the restore was fixed
    // this state was never reached, which is why nobody hit it.
    const wrapper = mount(EquipmentProfileCard, { props: { equipment } })

    const change = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Change Equipment'))

    expect(change).toBeDefined()
    await change!.trigger('click')
    expect(wrapper.emitted('edit')).toBeTruthy()
  })
})
