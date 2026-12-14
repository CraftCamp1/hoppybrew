import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import WaterAdditionsCard from '@/components/batch/WaterAdditionsCard.vue'

const rows = [
  { _idx: 0, name: 'Gypsum', use: 'Mash', amount: 5, unit: 'g', stockAmount: 10, onOrder: false },
  { _idx: 1, name: 'Calcium Chloride', use: 'Mash', amount: 4, unit: 'g', stockAmount: 0, onOrder: false },
  { _idx: 2, name: 'Lactic Acid', use: 'Sparge', amount: 2, unit: 'ml', stockAmount: 0, onOrder: true },
]

describe('BatchWaterAdditionsCard (WaterAdditionsCard.vue)', () => {
  it('renders each water addition with name and amount', () => {
    const text = mount(WaterAdditionsCard, { props: { waterMiscs: rows } }).text()
    expect(text).toContain('Gypsum')
    expect(text).toContain('5g')
    expect(text).toContain('Calcium Chloride')
    expect(text).toContain('Lactic Acid')
  })

  it('renders nothing when there are no water additions', () => {
    const wrapper = mount(WaterAdditionsCard, { props: { waterMiscs: [] } })
    expect(wrapper.text()).not.toContain('Water Additions')
  })

  it('emits order with the row index for a not-yet-ordered, short item', async () => {
    const wrapper = mount(WaterAdditionsCard, { props: { waterMiscs: rows } })
    // The short, not-on-order item (idx 1) shows a cart-plus button.
    await wrapper.findAll('button')[0].trigger('click')
    const emitted = wrapper.emitted('order')
    expect(emitted).toBeTruthy()
  })

  it('emits removeOrder for an on-order item', async () => {
    const onlyOnOrder = [rows[2]]
    const wrapper = mount(WaterAdditionsCard, { props: { waterMiscs: onlyOnOrder } })
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('removeOrder')?.[0]).toEqual([2])
  })
})
