import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BoilScheduleCard from '@/components/batch/BoilScheduleCard.vue'

const groups = [
  { time: 60, items: [{ kind: 'hop' as const, time: 60, tooltip: 'Magnum 20g' }] },
  {
    time: 10,
    items: [
      { kind: 'hop' as const, time: 10, tooltip: 'Citra 30g' },
      { kind: 'misc' as const, time: 10, tooltip: 'Irish Moss 1tsp' },
    ],
  },
]

describe('BatchBoilScheduleCard (BoilScheduleCard.vue)', () => {
  it('renders the boil time and timeline marker times', () => {
    const text = mount(BoilScheduleCard, {
      props: { boilTime: 60, groups },
    }).text()
    expect(text).toContain('60 min')
    expect(text).toContain('60m')
    expect(text).toContain('10m')
  })

  it('renders a marker group per addition time', () => {
    const wrapper = mount(BoilScheduleCard, {
      props: { boilTime: 60, groups },
    })
    // one positioned group wrapper per group
    const positioned = wrapper.findAll('.absolute.top-0')
    expect(positioned.length).toBe(groups.length)
  })

  it('handles an empty schedule without error', () => {
    const wrapper = mount(BoilScheduleCard, {
      props: { boilTime: 60, groups: [] },
    })
    expect(wrapper.text()).toContain('60 min')
  })
})
