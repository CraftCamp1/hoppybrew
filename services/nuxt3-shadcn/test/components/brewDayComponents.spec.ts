/**
 * The brew-day phase pieces with logic of their own (#66), split out of
 * BrewDayWorkflow.vue. The workflow's own specs (BrewDayWorkflow*.spec.ts)
 * cover them in place; these check each one's contract on its own: what it
 * shows from its props and which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'

import BrewDayBoilTimeline from '@/components/batch/brewday/BrewDayBoilTimeline.vue'
import BrewDayChillPhase from '@/components/batch/brewday/BrewDayChillPhase.vue'
import BrewDayInitPhase from '@/components/batch/brewday/BrewDayInitPhase.vue'
import BrewDayMashSteps from '@/components/batch/brewday/BrewDayMashSteps.vue'
import BrewDayWhirlpool from '@/components/batch/brewday/BrewDayWhirlpool.vue'
import { restoreBrewDayState } from '@/composables/brewDay'

const stubs = { Icon: true, BrewDayVolumePrompt: true }

describe('BrewDayMashSteps', () => {
  const STEPS = [
    { id: 1, name: 'Protein rest', step_temp: 52, step_time: 10 },
    { id: 2, name: '', step_temp: 66, step_time: 60 },
  ]
  const mountSteps = (props: Record<string, unknown> = {}) =>
    mount(BrewDayMashSteps, {
      props: {
        steps: STEPS,
        actualInputs: { '1': { ramp: '6.', temp: '' } },
        learnedRamps: { '66': { avgMin: 12.5, n: 2 } },
        hasRampToBoil: false,
        addingRampToBoil: false,
        ...props,
      },
      global: { stubs },
    })

  it('shows each step with its typed actuals and the learned ramp as a hint', () => {
    const wrapper = mountSteps()
    const ramps = wrapper.findAll('input[title="Actual minutes taken to reach this step"]')
    expect(ramps.map((r) => (r.element as HTMLInputElement).placeholder)).toEqual(['min', '~12.5'])
    expect(wrapper.text()).toContain('Protein rest')
    expect(wrapper.text()).toContain('Step')
  })

  it('sends each keystroke with its step and field', async () => {
    const wrapper = mountSteps()
    await wrapper.findAll('input[title="Actual temperature reached"]')[1].setValue('65.5')
    expect(wrapper.emitted('actual')).toEqual([['2', 'temp', '65.5']])
  })

  it('offers the ramp-to-boil step until the profile has one', async () => {
    const wrapper = mountSteps()
    const add = wrapper.findAll('button').find((b) => b.text().includes('Add ramp-to-boil step'))!
    await add.trigger('click')
    expect(wrapper.emitted('add-ramp-to-boil')).toHaveLength(1)
    expect(mountSteps({ hasRampToBoil: true }).text()).not.toContain('Add ramp-to-boil step')
    expect(mountSteps({ steps: [] }).text()).toContain('No mash profile selected')
  })
})

describe('BrewDayBoilTimeline', () => {
  it('places each time group along the boil, kept off the edges', () => {
    const wrapper = mount(BrewDayBoilTimeline, {
      props: {
        groups: [
          { time: 60, items: [{ key: 'hop-1', name: 'Magnum', amount: '20 g', time: 60 }] },
          { time: 15, items: [{ key: 'misc-2', name: 'Nutrient', amount: '2g', time: 15 }] },
        ],
        boilTime: 60,
        progressPct: 50,
        done: { 'hop-1': true },
      },
      global: { stubs },
    })
    const markers = wrapper.findAll('div.absolute.top-1')
    expect(markers.map((m) => (m.element as HTMLElement).style.left)).toEqual(['4%', '75%'])
    expect(wrapper.text()).toContain('now')
    const icons = wrapper.findAll('icon-stub')
    expect(icons[0].attributes('class')).toContain('text-muted-foreground/40')
    expect(icons[1].attributes('class')).toContain('text-orange-500')
  })
})

describe('BrewDayWhirlpool', () => {
  const mountWhirlpool = (patch: Record<string, unknown> = {}) =>
    mount(BrewDayWhirlpool, {
      props: {
        state: reactive(restoreBrewDayState({})),
        targetInput: '80',
        actualInput: '',
        minutesInput: '20',
        elapsed: null,
        done: false,
        hops: [{ key: 'whp-3', name: 'Citra', amount: '40 g', time: 20 }],
        ...patch,
      },
      global: { stubs },
    })

  it('sends each box by its field', async () => {
    const wrapper = mountWhirlpool()
    const boxes = wrapper.findAll('input[type="number"]')
    await boxes[0].setValue('78')
    await boxes[2].setValue('')
    expect(wrapper.emitted('field')).toEqual([['whirlpoolTargetTemp', '78'], ['whirlpoolMinutes', '']])
  })

  it('starts, then shows the timer and when it is done', async () => {
    const wrapper = mountWhirlpool()
    await wrapper.findAll('button').find((b) => b.text().includes('Start whirlpool'))!.trigger('click')
    expect(wrapper.emitted('start')).toHaveLength(1)
    const running = mountWhirlpool({
      state: reactive(restoreBrewDayState({ whirlpoolStartedAt: '2026-12-10T08:00:00Z' })),
      elapsed: '00:20:00',
      done: true,
    })
    expect(running.text()).toContain('00:20:00')
    expect(running.text()).toContain('done — ready to chill')
  })

  it('ticks a whirlpool hop in the brew-day state', async () => {
    const state = reactive(restoreBrewDayState({}))
    const wrapper = mountWhirlpool({ state })
    await wrapper.find('input[type="checkbox"]').setValue(true)
    expect(state.whirlpoolHopsDone).toEqual({ 'whp-3': true })
  })
})

describe('BrewDayInitPhase', () => {
  it('ticks the prep tasks in the state and starts the brew timer', async () => {
    const state = reactive(restoreBrewDayState({}))
    const wrapper = mount(BrewDayInitPhase, {
      props: { state, fermentables: [], hops: [], miscs: [], yeasts: [{ id: 1, name: 'US-05', form: 'Dry' }] },
      global: { stubs },
    })
    await wrapper.findAll('input[type="checkbox"]')[1].setValue(true)
    expect(state.init.grindGrains).toBe(true)
    expect(wrapper.text()).toContain('US-05 · Dry')
    await wrapper.findAll('button').find((b) => b.text().includes('Start brew timer'))!.trigger('click')
    expect(wrapper.emitted('start')).toHaveLength(1)
  })
})

describe('BrewDayChillPhase', () => {
  it('says whether the wort is cold enough to pitch', () => {
    const at = (chillTemp: number | null, chillReady: boolean) =>
      mount(BrewDayChillPhase, {
        props: {
          batch: { id: 1 },
          state: reactive(restoreBrewDayState({ chillTemp })),
          chillTempInput: chillTemp == null ? '' : String(chillTemp),
          chillReady,
          yeastNames: 'US-05',
        },
        global: { stubs },
      }).text()
    expect(at(null, false)).not.toContain('Keep chilling')
    expect(at(30, false)).toContain('Keep chilling (target ≤ 25°C)')
    expect(at(22, true)).toContain('At pitching temp')
    expect(at(22, true)).toContain('Pitched yeast · US-05')
  })
})
