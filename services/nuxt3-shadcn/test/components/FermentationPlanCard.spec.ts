/**
 * The fermentation plan card (batch 34, 7 Dec 2026): "Now", the editable
 * pitch time, and every step of the plan with the current one highlighted.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import FermentationPlanCard from '@/components/batch/FermentationPlanCard.vue'
import { batch34Plan } from './fermentationPlanFixture'

const mountCard = (props: Record<string, unknown>) =>
  mount(FermentationPlanCard, {
    props: { plan: null, ...props },
    global: { stubs: { Icon: true } },
  })

describe('FermentationPlanCard', () => {
  it('says where the beer is in its plan', () => {
    const wrapper = mountCard({ plan: batch34Plan() })
    expect(wrapper.get('[data-testid="now-step"]').text()).toBe('Primary')
    expect(wrapper.get('[data-testid="now-day"]').text()).toBe('Day 1 of 4')
    expect(wrapper.get('[data-testid="now-temperature"]').text()).toBe('18 °C')
    expect(wrapper.get('[data-testid="now-pressure"]').text()).toBe('10 psi (0.69 bar)')
    expect(wrapper.get('[data-testid="now-notes"]').text()).toContain('Yeast eats most')
    const next = wrapper.get('[data-testid="now-next"]').text()
    expect(next).toContain('Next: Free rise / clean-up')
    expect(next).toContain('20 °C')
    expect(next).toContain('in 4 days')
  })

  it('says when the temperature is still ramping', () => {
    const plan = batch34Plan({ current_index: 1, current_phase: 'ramp', day_of_step: 1, next_index: 2 })
    const wrapper = mountCard({ plan })
    expect(wrapper.get('[data-testid="now-temperature"]').text()).toBe('Ramping 18 °C → 20 °C')
    expect(wrapper.get('[data-testid="now-day"]').text()).toBe('Day 1 of 3')
  })

  it('lists every step and highlights the current one', () => {
    const wrapper = mountCard({ plan: batch34Plan({ current_index: 2, next_index: 3 }) })
    const states = [0, 1, 2, 3, 4].map(
      (i) => wrapper.get(`[data-testid="plan-step-${i}"]`).attributes('data-state')
    )
    expect(states).toEqual(['past', 'past', 'current', 'future', 'future'])
    const freeRise = wrapper.get('[data-testid="plan-step-1"]').text()
    expect(freeRise).toContain('20 °C')
    expect(freeRise).toContain('after a 1 day ramp')
    expect(freeRise).toContain('12 psi (0.83 bar)')
  })

  it('puts bar first when that is the preferred pressure unit', () => {
    ;(globalThis as unknown as { useState: (k: string, i: () => object) => { value: object } })
      .useState('user-preferences', () => ({})).value = { pressureUnit: 'bar' }
    const wrapper = mountCard({ plan: batch34Plan() })
    expect(wrapper.get('[data-testid="now-pressure"]').text()).toBe('0.69 bar (10 psi)')
    ;(globalThis as unknown as { clearNuxtState: () => void }).clearNuxtState()
  })

  it('without a profile, says how to get one', () => {
    const wrapper = mountCard({ plan: batch34Plan({ status: 'no_profile', steps: [], profile: null }) })
    expect(wrapper.text()).toContain('No fermentation profile is linked')
    expect(wrapper.find('[data-testid="fermentation-plan"]').exists()).toBe(false)
  })

  it('without a pitch time, asks for one', () => {
    const plan = batch34Plan({ status: 'not_started', started_at: null, current_index: null, next_index: 0, next_starts_at: null })
    plan.steps = plan.steps.map((s) => ({ ...s, start: null as string | null, hold_start: null as string | null, end: null as string | null }))
    const wrapper = mountCard({ plan, startedAt: null })
    expect(wrapper.get('[data-testid="now-not-started"]').text()).toContain('set the pitch time')
    expect(wrapper.get('[data-testid="plan-step-0"]').text()).toContain('4 days')
  })

  it('a corrected pitch time goes up as UTC', async () => {
    const wrapper = mountCard({ plan: batch34Plan(), startedAt: '2026-12-07T09:38:04Z' })
    const save = wrapper.get('[data-testid="pitch-time-save"]')
    expect(save.attributes('disabled')).toBeDefined()

    await wrapper.get('[data-testid="pitch-time"]').setValue('2026-12-07T18:45')
    expect(wrapper.get('[data-testid="pitch-time-save"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="pitch-time-save"]').trigger('click')

    const [value] = wrapper.emitted('update-pitch-time')![0] as [string]
    // The input is local time; whatever the test machine's zone, the emitted
    // value is the same instant as that local time.
    expect(new Date(value).getTime()).toBe(new Date('2026-12-07T18:45').getTime())
    expect(value.endsWith('Z')).toBe(true)
  })

  it('an emptied pitch time clears it', async () => {
    const wrapper = mountCard({ plan: batch34Plan(), startedAt: '2026-12-07T17:45:00Z' })
    await wrapper.get('[data-testid="pitch-time"]').setValue('')
    await wrapper.get('[data-testid="pitch-time-save"]').trigger('click')
    expect(wrapper.emitted('update-pitch-time')![0]).toEqual([null])
  })
})
