/**
 * The brew day's stateful composables (#66), split out of BrewDayWorkflow.vue:
 * the saved state and its debounced save, the one-second clock, the number
 * boxes, the boil, the alarms and the mash data. Each is run inside a tiny
 * host component; the network is stubbed at `fetch`, so what is checked is
 * the request that would really go out.
 */
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, defineComponent, h, nextTick, reactive, ref } from 'vue'

import { restoreBrewDayState } from '@/composables/brewDay'
import { useBrewDayAlarms } from '@/composables/useBrewDayAlarms'
import { useBrewDayBoil } from '@/composables/useBrewDayBoil'
import { useBrewDayClock } from '@/composables/useBrewDayClock'
import { useBrewDayMash } from '@/composables/useBrewDayMash'
import { useBrewDayNumberBox } from '@/composables/useBrewDayNumberBox'
import { useBrewDayState } from '@/composables/useBrewDayState'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: any }
let sent: Sent[]
let replies: Record<string, { status: number; body?: unknown }>

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-12-10T08:00:00Z'))
  sent = []
  replies = {}
  useToast().clear()
  specGlobals.fetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const key = Object.keys(replies).find((k) => {
      const [m, path] = k.split(' ')
      return m === method && url.includes(path)
    })
    const reply = key ? replies[key] : { status: 200, body: [] }
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: '',
      json: async () => reply.body ?? {},
    }
  })
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  useToast().clear()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('useBrewDayState', () => {
  it('saves the whole state once, 600 ms after the last change', async () => {
    const { state } = withSetup(() => useBrewDayState(() => ({ id: 9, brew_day_state: { mashPh: 5.3 } })))
    expect(state.mashPh).toBe(5.3)
    state.init.heatWater = true
    await nextTick()
    await vi.advanceTimersByTimeAsync(300)
    state.cleaning.kettle = true
    await nextTick()
    await vi.advanceTimersByTimeAsync(599)
    expect(sent).toEqual([])
    await vi.advanceTimersByTimeAsync(1)
    expect(sent).toHaveLength(1)
    expect(sent[0].method).toBe('PUT')
    expect(sent[0].url).toContain('/batches/9')
    expect(sent[0].body.brew_day_state).toMatchObject({
      mashPh: 5.3,
      init: { heatWater: true },
      cleaning: { kettle: true },
    })
  })

  it('drops a pending save when cancelled', async () => {
    const s = withSetup(() => useBrewDayState(() => ({ id: 9 })))
    s.state.chillPitched = true
    await nextTick()
    s.cancelPendingSave()
    await vi.advanceTimersByTimeAsync(1000)
    expect(sent).toEqual([])
  })
})

describe('useBrewDayClock', () => {
  it('ticks every second once started, and stops', async () => {
    const state = reactive(restoreBrewDayState({ mashStartedAt: '2026-12-10T08:00:00Z', whirlpoolStartedAt: '2026-12-10T08:00:00Z', whirlpoolMinutes: 1 }))
    const clock = withSetup(() => useBrewDayClock(state))
    clock.startTicking()
    expect(clock.mashElapsed.value).toBe('00:00:00')
    expect(clock.elapsed.value).toBeNull()
    await vi.advanceTimersByTimeAsync(61_000)
    expect(clock.mashElapsed.value).toBe('00:01:01')
    expect(clock.mashElapsedMin.value).toBe(1)
    expect(clock.whirlpoolDone.value).toBe(true)
    clock.stopTicking()
    await vi.advanceTimersByTimeAsync(5_000)
    expect(clock.mashElapsed.value).toBe('00:01:01')
  })
})

describe('useBrewDayNumberBox', () => {
  it('keeps the typed text and hands on the number', () => {
    const seen: Array<number | null> = []
    const box = useBrewDayNumberBox(5.4, (n) => seen.push(n))
    expect(box.text.value).toBe('5.4')
    box.onInput('5.')
    box.onInput('')
    expect(box.text.value).toBe('')
    expect(seen).toEqual([5, null])
    expect(useBrewDayNumberBox(null, () => {}).text.value).toBe('')
  })
})

describe('useBrewDayBoil', () => {
  const setup = (boilElapsedSec: number | null) => {
    const state = reactive(restoreBrewDayState({}))
    const boil = useBrewDayBoil(
      () => ({ recipe: { boil_time: 60 } }),
      state,
      ref([
        { id: 1, name: 'Magnum', amount: 20, use: 'Boil', time: 60 },
        { id: 2, name: 'Cascade', amount: 30, use: 'Boil', time: 10 },
        { id: 3, name: 'Citra', amount: 40, use: 'Whirlpool', time: 20 },
      ]),
      ref([]),
      { boilElapsedSec: ref(boilElapsedSec), boilElapsedMin: ref(boilElapsedSec == null ? null : boilElapsedSec / 60) }
    )
    return { state, boil }
  }

  it('marks an addition due once its add-point has passed', () => {
    const { boil } = setup(50 * 60)
    expect(boil.boilTime.value).toBe(60)
    expect(boil.additionDue(60)).toBe(true)
    expect(boil.additionDue(10)).toBe(true)
    expect(boil.additionDue(5)).toBe(false)
    expect(boil.boilProgressPct.value).toBeCloseTo(83.33, 1)
    expect(setup(null).boil.additionDue(60)).toBe(false)
    expect(setup(null).boil.boilProgressPct.value).toBeNull()
  })

  it('keeps the whirlpool boxes as text and the state as numbers', () => {
    const { state, boil } = setup(null)
    expect(boil.whirlpoolTargetInput.value).toBe('80')
    expect(boil.whirlpoolMinInput.value).toBe('20')
    boil.onWhirlpoolField('whirlpoolActualTemp', '79.')
    boil.onWhirlpoolField('whirlpoolMinutes', '')
    expect(boil.whirlpoolActualInput.value).toBe('79.')
    expect(state.whirlpoolActualTemp).toBe(79)
    expect(state.whirlpoolMinutes).toBeNull()
    expect(boil.whirlpoolHops.value.map((h) => h.name)).toEqual(['Citra'])
  })
})

describe('useBrewDayAlarms', () => {
  let toasts: string[]
  beforeEach(() => {
    toasts = []
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: (_m: string, o?: { title?: string }) => toasts.push(o?.title ?? '') },
    }))
  })

  const setup = (saved: Record<string, unknown>) => {
    const state = reactive(restoreBrewDayState(saved))
    const now = ref(Date.now())
    const mashElapsedMin = computed(() =>
      state.mashStartedAt ? (now.value - Date.parse(state.mashStartedAt)) / 60000 : null
    )
    const alarms = withSetup(() =>
      useBrewDayAlarms(() => ({ id: 3 }), state, {
        now,
        mashElapsedMin,
        totalMashTime: ref(60),
        spargeHeatAtMin: ref(30),
        boilElapsedSec: ref(null),
        boilTime: ref(60),
        boilAdditions: ref([]),
        additionDue: () => false,
      })
    )
    return { state, now, alarms }
  }

  it('rings each mash alarm once and relays it with its run', async () => {
    const { state, now } = setup({ mashStartedAt: '2026-12-10T08:00:00Z' })
    now.value += 31 * 60_000
    await nextTick()
    now.value += 1000
    await nextTick()
    expect(toasts).toEqual(['Start heating sparge water'])
    now.value += 30 * 60_000
    await nextTick()
    expect(toasts).toEqual(['Start heating sparge water', 'Mash complete'])
    expect(state.alarmsFired).toEqual({ 'mash:sparge-heat': true, 'mash:complete': true })
    const relays = sent.filter((r) => r.url.includes('/batches/3/notifications/alarm'))
    expect(relays.map((r) => r.body.key)).toEqual(['mash:sparge-heat', 'mash:complete'])
    expect(relays[0].body.run).toBe('2026-12-10T08:00:00Z')
  })

  it('stays silent about an alarm more than three hours late', async () => {
    const { state, now } = setup({ mashStartedAt: '2026-12-09T08:00:00Z' })
    now.value += 1000
    await nextTick()
    expect(toasts).toEqual([])
    expect(state.alarmsFired).toEqual({})
  })

  it('re-arms only the reset timer', () => {
    const { state, alarms } = setup({ alarmsFired: { 'mash:complete': true, 'boil:complete': true } })
    alarms.rearmAlarms('mash:')
    expect(state.alarmsFired).toEqual({ 'boil:complete': true })
  })

  it('shows no sound-off cue without a running timer', () => {
    expect(setup({}).alarms.soundIsOff.value).toBe(false)
  })
})

describe('useBrewDayMash', () => {
  const STEPS = [
    { id: 1, name: 'Protein rest', step_temp: 52, step_time: 10, ramp_time: 5 },
    { id: 2, name: 'Saccharification', step_temp: 66, step_time: 60, ramp_time: 10 },
  ]

  it('loads the steps and fills the actual boxes from the saved state', async () => {
    replies['GET /mash/3/steps'] = { status: 200, body: STEPS }
    const state = reactive(restoreBrewDayState({ mashActuals: { '2': { ramp: 14, temp: null } } }))
    const mash = withSetup(() => useBrewDayMash(() => ({ mash_profile_id: 3 }), state))
    await mash.loadMashSteps()
    expect(mash.totalMashTime.value).toBe(70)
    expect(mash.hasRampToBoil.value).toBe(false)
    expect(mash.mashActualInputs['2']).toEqual({ ramp: '14', temp: '' })
    expect(mash.plannedMashEndMin.value).toBe(85)
    expect(mash.spargeHeatAtMin.value).toBe(40)

    mash.onMashActual('1', 'temp', '52.')
    expect(mash.mashActualInputs['1'].temp).toBe('52.')
    expect(state.mashActuals['1']).toEqual({ ramp: null, temp: 52 })
  })

  it('leaves no steps without a profile', async () => {
    const state = reactive(restoreBrewDayState({}))
    const mash = withSetup(() => useBrewDayMash(() => ({}), state))
    await mash.loadMashSteps()
    expect(mash.mashSteps.value).toEqual([])
    expect(sent).toEqual([])
  })

  it('folds the recorded ramps into the equipment heat profile', async () => {
    replies['GET /mash/3/steps'] = { status: 200, body: STEPS }
    replies['GET /equipment-profiles/4'] = { status: 200, body: { id: 4, name: 'Kettle', heat_profile: { ramps: { '66': { avgMin: 12, n: 1 } } } } }
    const state = reactive(restoreBrewDayState({ mashActuals: { '2': { ramp: 14, temp: null } } }))
    const mash = withSetup(() => useBrewDayMash(() => ({ mash_profile_id: 3, equipment_id: 4 }), state))
    await mash.loadMashSteps()
    await mash.loadEquipment()
    expect(mash.equipmentName.value).toBe('Kettle')
    expect(mash.learnedSampleCount.value).toBe(1)
    await mash.saveLearnedRamps()
    const put = sent.find((r) => r.method === 'PUT')!
    expect(put.url).toContain('/equipment-profiles/4')
    expect(put.body.heat_profile.ramps).toEqual({ '66': { avgMin: 13, n: 2 } })
    expect(put.body.heat_profile.updatedAt).toBe('2026-12-10T08:00:00.000Z')
    expect(mash.learnedSavedAt.value).not.toBeNull()
  })

  it("tells the brewer the server's reason when the ramp-to-boil step is refused", async () => {
    replies['GET /mash/3/steps'] = { status: 200, body: STEPS }
    replies['POST /mash/3/steps'] = { status: 400, body: { detail: 'Profile is read-only' } }
    const state = reactive(restoreBrewDayState({}))
    const mash = withSetup(() => useBrewDayMash(() => ({ mash_profile_id: 3 }), state))
    await mash.loadMashSteps()
    await mash.addRampToBoilStep()
    const post = sent.find((r) => r.method === 'POST')!
    expect(post.body).toMatchObject({ name: 'Ramp to boil', step_temp: 100, step_time: 0, ramp_time: 15 })
    expect(useToast().toasts.value.map((t) => [t.title, t.message])).toEqual([
      ['Ramp-to-boil step not added', 'Profile is read-only'],
    ])
    expect(mash.addingRampToBoil.value).toBe(false)
  })
})
