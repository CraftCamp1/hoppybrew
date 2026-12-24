/**
 * The brew-day alarm must sound, and must never be able to break the brew day (#324).
 *
 * Two different kinds of assertion live here, and both matter:
 *
 *   - **it actually makes a sound.** `components/mash/BrewDayTimer.vue` had a
 *     `new Audio('/notification.mp3')` and a `.catch(() => {})` around it for
 *     months. The file was not in `public/`, so the catch swallowed a 404 on
 *     every step, and nothing anywhere said so. A guard that hides its own
 *     failure is worse than no guard, so the oscillator calls are asserted.
 *   - **it survives every way a browser can refuse.** No `AudioContext`, a
 *     constructor that throws, a context stuck `suspended`, `Notification`
 *     missing, permission `denied`, a `Notification` constructor that throws.
 *     None may propagate, because the caller is a brew timer.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { NOTIFICATION_ICON, useBrewAlarm } from '~/composables/useBrewAlarm'
import { gesture } from '~/test/utils/gesture'
import { specGlobals } from '../utils/specGlobals'

interface FakeOscillator {
  type: string
  frequency: { value: number }
  connect: ReturnType<typeof vi.fn>
  start: ReturnType<typeof vi.fn>
  stop: ReturnType<typeof vi.fn>
}

const makeFakeContext = (state: AudioContextState = 'running') => {
  const oscillators: FakeOscillator[] = []
  const context = {
    state,
    currentTime: 0,
    resume: vi.fn(() => {
      context.state = 'running'
      return Promise.resolve()
    }),
    close: vi.fn(() => Promise.resolve()),
    destination: {},
    createOscillator: vi.fn(() => {
      const osc: FakeOscillator = {
        type: '',
        frequency: { value: 0 },
        connect: vi.fn(),
        start: vi.fn(),
        stop: vi.fn(),
      }
      oscillators.push(osc)
      return osc
    }),
    createGain: vi.fn(() => ({
      gain: {
        setValueAtTime: vi.fn(),
        exponentialRampToValueAtTime: vi.fn(),
      },
      connect: vi.fn(),
    })),
    // Captured so a spec can fire `statechange` by hand, which is how iOS
    // suspending the context in the background is simulated.
    addEventListener: vi.fn((event: string, handler: () => void) => {
      if (event === 'statechange') (context as any).__statechange = handler
    }),
    removeEventListener: vi.fn(),
  }
  return { context, oscillators }
}

/** Install a working AudioContext and return the instances it hands out. */
const installAudio = (state: AudioContextState = 'running') => {
  const made: ReturnType<typeof makeFakeContext>[] = []
  const Ctor = vi.fn(function AudioContextStub() {
    const fake = makeFakeContext(state)
    made.push(fake)
    return fake.context
  })
  ;(window as any).AudioContext = Ctor
  return { Ctor, made }
}

const installNotification = (
  permission: NotificationPermission,
  options: { throwOnConstruct?: boolean } = {}
) => {
  const calls: Array<[string, NotificationOptions | undefined]> = []
  const Ctor = vi.fn(function NotificationStub(
    title: string,
    opts?: NotificationOptions
  ) {
    if (options.throwOnConstruct) throw new Error('illegal constructor')
    calls.push([title, opts])
  }) as unknown as typeof Notification & { permission: NotificationPermission }
  ;(Ctor as any).permission = permission
  ;(Ctor as any).requestPermission = vi.fn(() => Promise.resolve(permission))
  specGlobals.Notification = Ctor
  return { Ctor, calls }
}

describe('useBrewAlarm', () => {
  beforeEach(() => {
    delete (window as any).AudioContext
    delete (window as any).webkitAudioContext
    delete specGlobals.Notification
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  // ---------------------------------------------------------------- sounding

  it('makes no AudioContext until armed, so nothing is created on mount', () => {
    const { Ctor } = installAudio()
    useBrewAlarm()
    expect(Ctor).not.toHaveBeenCalled()
  })

  it('creates the AudioContext when armed from a gesture', () => {
    const { Ctor } = installAudio()
    useBrewAlarm().arm()
    expect(Ctor).toHaveBeenCalledTimes(1)
  })

  it('reuses one AudioContext across repeated arms', () => {
    const { Ctor } = installAudio()
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.arm()
    alarm.arm()
    expect(Ctor).toHaveBeenCalledTimes(1)
  })

  it('resumes a suspended context when armed (phone woken from lock)', () => {
    const { made } = installAudio('suspended')
    useBrewAlarm().arm()
    expect(made[0].context.resume).toHaveBeenCalled()
  })

  it('really plays a tone: oscillators are started and stopped', () => {
    const { made } = installAudio()
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.fire('boil:test', 'Add Cascade')

    const { oscillators } = made[0]
    expect(oscillators.length).toBeGreaterThan(0)
    for (const osc of oscillators) {
      expect(osc.type).toBe('sine')
      expect(osc.frequency.value).toBeGreaterThan(0)
      expect(osc.start).toHaveBeenCalled()
      expect(osc.stop).toHaveBeenCalled()
      expect(osc.connect).toHaveBeenCalled()
    }
  })

  it('schedules the beeps in order rather than on top of each other', () => {
    const { made } = installAudio()
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.fire('boil:test', 'Boil complete')

    const startTimes = made[0].oscillators.map(
      (o) => (o.start as any).mock.calls[0][0] as number
    )
    const sorted = [...startTimes].sort((a, b) => a - b)
    expect(startTimes).toEqual(sorted)
    expect(new Set(startTimes).size).toBe(startTimes.length)
  })

  // ----------------------------------------------------------- notifications

  it('raises a notification carrying the app icon', () => {
    installAudio()
    const { calls } = installNotification('granted')
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.fire('boil:hop-7', 'Add Cascade', '30 g, at 15 min remaining.')

    expect(calls).toHaveLength(1)
    const [title, options] = calls[0]
    expect(title).toBe('Add Cascade')
    expect(options?.body).toBe('30 g, at 15 min remaining.')
    // The point of #324's second half: it used to ask for /logo.png, which is
    // not in public/.
    expect(options?.icon).toBe(NOTIFICATION_ICON)
    expect(NOTIFICATION_ICON).toBe('/pwa-192x192.png')
    // Per event, so a later alarm cannot replace an earlier instruction in
    // the OS tray.
    expect(options?.tag).toBe('hoppybrew-boil:hop-7')
  })

  it('tags each event separately, so one alarm cannot replace another', () => {
    // A single constant tag would make the OS replace the previous
    // notification every time: a brewer who steps away during the boil comes
    // back to "Boil complete" with no trace that the Citra was due earlier.
    installAudio()
    const { calls } = installNotification('granted')
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.fire('boil:hop-1', 'Add Magnum')
    alarm.fire('boil:hop-5', 'Add Citra')
    alarm.fire('boil:complete', 'Boil complete')

    const tags = calls.map(([, options]) => options?.tag)
    expect(new Set(tags).size).toBe(3)
  })

  it('asks for permission only while it is still default', () => {
    installAudio()
    const granted = installNotification('granted')
    useBrewAlarm().arm()
    expect((granted.Ctor as any).requestPermission).not.toHaveBeenCalled()

    const denied = installNotification('denied')
    useBrewAlarm().arm()
    expect((denied.Ctor as any).requestPermission).not.toHaveBeenCalled()

    const undecided = installNotification('default')
    useBrewAlarm().arm()
    expect((undecided.Ctor as any).requestPermission).toHaveBeenCalledTimes(1)
  })

  it('still sounds when notification permission was denied', () => {
    const { made } = installAudio()
    const { calls } = installNotification('denied')
    const alarm = useBrewAlarm()
    alarm.arm()

    expect(() => alarm.fire('boil:test', 'Boil complete')).not.toThrow()
    expect(calls).toHaveLength(0)
    expect(made[0].oscillators.length).toBeGreaterThan(0)
  })

  it('still sounds when the Notification constructor throws', () => {
    const { made } = installAudio()
    installNotification('granted', { throwOnConstruct: true })
    const alarm = useBrewAlarm()
    alarm.arm()

    expect(() => alarm.fire('boil:test', 'Boil complete')).not.toThrow()
    expect(made[0].oscillators.length).toBeGreaterThan(0)
  })

  // --------------------------------------------------------------- surviving

  it('does not throw when the browser has no AudioContext at all', () => {
    installNotification('granted')
    const alarm = useBrewAlarm()
    expect(() => alarm.arm()).not.toThrow()
    expect(() => alarm.fire('boil:test', 'Mash complete')).not.toThrow()
  })

  it('does not throw when the AudioContext constructor throws', () => {
    ;(window as any).AudioContext = vi.fn(() => {
      throw new Error('not allowed')
    })
    const alarm = useBrewAlarm()
    expect(() => alarm.arm()).not.toThrow()
    expect(() => alarm.fire('boil:test', 'Mash complete')).not.toThrow()
  })

  it('does not throw when firing without ever having been armed', () => {
    installAudio()
    installNotification('granted')
    const alarm = useBrewAlarm()
    // No arm(): the brewer never pressed Start, so there is no context.
    expect(() => alarm.fire('boil:test', 'Mash complete')).not.toThrow()
  })

  it('does not throw when resume() rejects (iOS with the tab in the background)', () => {
    const { made } = installAudio('suspended')
    const alarm = useBrewAlarm()
    alarm.arm()
    made[0].context.resume.mockImplementation(() => Promise.reject(new Error('nope')))
    made[0].context.state = 'suspended'
    expect(() => alarm.fire('boil:test', 'Add Citra')).not.toThrow()
  })

  it('falls back to webkitAudioContext on older Safari', () => {
    const Ctor = vi.fn(() => makeFakeContext().context)
    ;(window as any).webkitAudioContext = Ctor
    useBrewAlarm().arm()
    expect(Ctor).toHaveBeenCalledTimes(1)
  })

  // ------------------------------------------------------- surviving a reload

  describe('unlocking again after a reload', () => {
    it('reports audio as not ready until something unlocks it', () => {
      installAudio()
      const alarm = useBrewAlarm()
      expect(alarm.audioReady.value).toBe(false)
      alarm.unlockAudio()
      expect(alarm.audioReady.value).toBe(true)
    })

    it('unlocks on the next pointerdown while a timer is running', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      expect(Ctor).not.toHaveBeenCalled()

      document.dispatchEvent(new Event('pointerdown'))

      expect(Ctor).toHaveBeenCalledTimes(1)
      expect(alarm.audioReady.value).toBe(true)
    })

    it('unlocks on a keypress too', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      document.dispatchEvent(new Event('keydown'))
      expect(Ctor).toHaveBeenCalledTimes(1)
    })

    it('removes the listener once audio is unlocked', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      document.dispatchEvent(new Event('pointerdown'))
      document.dispatchEvent(new Event('pointerdown'))
      document.dispatchEvent(new Event('pointerdown'))
      // One context, not one per tap.
      expect(Ctor).toHaveBeenCalledTimes(1)
    })

    // ------------------------------------------------- a tap is not a click
    //
    // Review round 4, and the reason this block exists. The HTML spec's
    // activation-triggering input events are `keydown`, `mousedown`,
    // `pointerdown` *only when `pointerType` is `"mouse"`*, `pointerup` when
    // it is not, and `touchend` (html.spec.whatwg.org, "Tracking user
    // activation"). A `pointerdown`-only listener therefore never sees an
    // activation from a finger: Android Chrome would want a second tap, and
    // iOS Safari -- which unlocks Web Audio only inside `touchend`/`click` --
    // might never unlock at all. The cue says "tap anywhere", so one tap of a
    // real finger has to be enough.

    it("unlocks on a finger's pointerup, which is where the activation is", () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      gesture('pointerup', 'touch')
      expect(Ctor).toHaveBeenCalledTimes(1)
      expect(alarm.audioReady.value).toBe(true)
    })

    it('unlocks on a touchend', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      gesture('touchend')
      expect(Ctor).toHaveBeenCalledTimes(1)
      expect(alarm.audioReady.value).toBe(true)
    })

    it('unlocks on a click, which is what iOS Safari has always wanted', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      gesture('click')
      expect(Ctor).toHaveBeenCalledTimes(1)
      expect(alarm.audioReady.value).toBe(true)
    })

    it("ignores a finger's pointerdown and unlocks on the pointerup instead", () => {
      // The whole finding. A context built on the way down is born
      // `suspended`, and on WebKit that can be permanent -- so the events
      // later in the same tap are the ones allowed to build it.
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)

      gesture('pointerdown', 'touch')
      expect(Ctor).not.toHaveBeenCalled()
      expect(alarm.audioReady.value).toBe(false)

      gesture('pointerup', 'touch')
      expect(Ctor).toHaveBeenCalledTimes(1)
      expect(alarm.audioReady.value).toBe(true)
    })

    it("still unlocks on a mouse's pointerdown, which does activate", () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      gesture('pointerdown', 'mouse')
      expect(Ctor).toHaveBeenCalledTimes(1)
    })

    it('listens for all five events, and removes all five when unlocked', () => {
      const added = vi.spyOn(document, 'addEventListener')
      const removed = vi.spyOn(document, 'removeEventListener')
      installAudio()
      const alarm = useBrewAlarm()

      alarm.listenForGesture(true)
      const addedTypes = added.mock.calls.map(([type]) => type)
      for (const type of ['pointerdown', 'pointerup', 'touchend', 'click', 'keydown'])
        expect(addedTypes, `listens for ${type}`).toContain(type)

      gesture('touchend')
      const removedTypes = removed.mock.calls.map(([type]) => type)
      for (const type of ['pointerdown', 'pointerup', 'touchend', 'click', 'keydown'])
        expect(removedTypes, `stops listening for ${type}`).toContain(type)
    })

    it('keeps listening while the context refuses to leave suspended', () => {
      // Removal is tied to the context reaching `running` and to nothing else.
      // Tying it to "unlockAudio() was called" would break the touch path: the
      // first attempt of a tap can legitimately fail, and the next event in
      // that same tap is the one that works.
      let allowResume = false
      const made: ReturnType<typeof makeFakeContext>[] = []
      ;(window as any).AudioContext = vi.fn(function AudioContextStub() {
        const fake = makeFakeContext('suspended')
        fake.context.resume = vi.fn(() => {
          if (allowResume) fake.context.state = 'running'
          return Promise.resolve()
        })
        made.push(fake)
        return fake.context
      })

      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)

      gesture('pointerup', 'touch')
      expect(made).toHaveLength(1)
      expect(alarm.audioReady.value).toBe(false)

      // Still listening, so a later gesture gets another go -- and this time
      // the OS allows the resume.
      allowResume = true
      gesture('click')
      expect(alarm.audioReady.value).toBe(true)
    })

    // ------------------------------------------ nothing to offer, nothing said

    it('reports audio as unsupported when the browser has no AudioContext', () => {
      // The cue reads "tap anywhere to turn it on". Where there is no
      // AudioContext at all that is advice that cannot work, so the component
      // uses this to stay quiet instead.
      const alarm = useBrewAlarm()
      expect(alarm.audioSupported).toBe(false)
    })

    it('reports audio as supported when there is a constructor', () => {
      installAudio()
      expect(useBrewAlarm().audioSupported).toBe(true)
    })

    it('does not listen at all when there is no AudioContext', () => {
      // Nothing to unlock, so there is nothing to wait for a gesture for.
      const added = vi.spyOn(document, 'addEventListener')
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      const types = added.mock.calls.map(([type]) => type)
      for (const type of ['pointerdown', 'pointerup', 'touchend', 'click', 'keydown'])
        expect(types, `does not listen for ${type}`).not.toContain(type)
    })

    it('never prompts for notification permission from a stray gesture', () => {
      // The whole reason `unlockAudio` is separate from `arm`: unlocking audio
      // is invisible and may ride on any tap, but a permission prompt is a
      // modal the brewer did not ask for.
      installAudio()
      const { Ctor } = installNotification('default')
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      document.dispatchEvent(new Event('pointerdown'))
      expect((Ctor as any).requestPermission).not.toHaveBeenCalled()
    })

    it('does prompt from arm(), which is the Start button', () => {
      installAudio()
      const { Ctor } = installNotification('default')
      useBrewAlarm().arm()
      expect((Ctor as any).requestPermission).toHaveBeenCalledTimes(1)
    })

    it('stops listening when no timer is running any more', () => {
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      alarm.listenForGesture(false)
      document.dispatchEvent(new Event('pointerdown'))
      expect(Ctor).not.toHaveBeenCalled()
    })

    it('removes the document listener on dispose', () => {
      // A handler that outlived its component would keep firing on every tap
      // for the rest of the session.
      const { Ctor } = installAudio()
      const alarm = useBrewAlarm()
      alarm.listenForGesture(true)
      alarm.dispose()
      document.dispatchEvent(new Event('pointerdown'))
      expect(Ctor).not.toHaveBeenCalled()
      expect(alarm.audioReady.value).toBe(false)
    })

    it('goes back to not-ready when the context is suspended again', () => {
      // iOS suspends the context when the tab goes to the background. The cue
      // has to come back by itself, or it would be claiming sound that will
      // not play.
      const { made } = installAudio()
      const alarm = useBrewAlarm()
      alarm.unlockAudio()
      expect(alarm.audioReady.value).toBe(true)

      const { context } = made[0]
      context.state = 'suspended'
      const handler = (context as any).__statechange
      expect(handler, 'a statechange listener must be registered').toBeTypeOf(
        'function'
      )
      handler()
      expect(alarm.audioReady.value).toBe(false)
    })
  })

  it('dispose closes the context and does not throw twice', () => {
    const { made } = installAudio()
    const alarm = useBrewAlarm()
    alarm.arm()
    alarm.dispose()
    expect(made[0].context.close).toHaveBeenCalled()
    expect(() => alarm.dispose()).not.toThrow()
  })
})
