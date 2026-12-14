/**
 * The brew day's alarm (#324).
 *
 * A brewer who misses a hop addition has changed the beer. Until now nothing
 * in HoppyBrew made a sound: `components/mash/BrewDayTimer.vue` tried to, but
 * it was mounted nowhere and the two files it reached for (`/notification.mp3`,
 * `/logo.png`) are not in `public/` either. The brew day a brewer actually
 * opens is `components/batch/BrewDayWorkflow.vue`, whose timers count *up* and
 * said nothing at all.
 *
 * ## Why a generated tone and not an audio file
 *
 * A file would need a licence we can ship, a place in `public/`, a line in the
 * service worker's precache list, and it would 404 the day someone moves it --
 * which is exactly the bug being fixed. `OscillatorNode` needs none of that,
 * is a few hundred bytes of code, and works with the internet unplugged, which
 * is the same property #374 just bought for the icons.
 *
 * ## Why the AudioContext is created from a click and not on mount
 *
 * Every current browser blocks audio until the user has interacted with the
 * page, and a context constructed before that interaction starts life
 * `suspended` -- so an alarm an hour later is silent, with no error anywhere.
 * `arm()` is therefore called from the "Start mashing" / "Start boil" click
 * handlers: a real user gesture, and the one moment where we know the brewer
 * intends a timer to run. After that the context stays unlocked for the rest
 * of the session and later alarms sound without further interaction.
 *
 * Because the Start buttons are hidden while a timer runs, `listenForGesture`
 * re-unlocks from any later gesture -- and *which* events it listens to is not
 * a detail: see `UNLOCK_EVENTS` below. A finger's `pointerdown` is not a user
 * activation.
 *
 * On a phone that means:
 *
 *   - **Android Chrome** -- the tone plays while the tab is in the foreground.
 *     Backgrounded, the tab is throttled and may be discarded entirely; the
 *     Notification is what survives.
 *   - **iOS Safari** -- same in the foreground. When the tab is backgrounded or
 *     the screen locks, iOS *suspends* the AudioContext, so the tone will not
 *     play until the brewer returns to the tab. There is no way around that
 *     from a web page.
 *   - **iOS installed PWA** -- same audio behaviour; Notifications work only on
 *     iOS 16.4+ and only once the app is added to the home screen.
 *
 * None of that is something a brewer should have to know, which is why
 * `BrewDayWorkflow` also shows an in-page cue for every alarm: the sound and
 * the notification are both best-effort, the visible cue is not.
 *
 * ## Everything here is best-effort by construction
 *
 * A browser with no `AudioContext`, a constructor that throws, a context the
 * OS refuses to resume, a `Notification` permission the brewer denied -- none
 * of these may throw, and none may stop a timer. Every entry point is wrapped.
 * The alarm is an accessory to the timer; the timer is the thing that matters.
 */

import { ref } from 'vue'
import type { Ref } from 'vue'

/** A short two-beep alarm, in seconds and Hz. Deliberately boring and clear. */
const BEEP_HZ = 880
const BEEP_SECONDS = 0.18
const BEEP_GAP_SECONDS = 0.12
const BEEP_COUNT = 2
/** Well under a notification chime, so it carries across a kitchen. */
const PEAK_GAIN = 0.25

/** The hop mark, already in `public/` and already precached by the PWA. */
export const NOTIFICATION_ICON = '/pwa-192x192.png'

type AudioContextCtor = new () => AudioContext

const audioContextCtor = (): AudioContextCtor | null => {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    AudioContext?: AudioContextCtor
    webkitAudioContext?: AudioContextCtor
  }
  return w.AudioContext ?? w.webkitAudioContext ?? null
}

/**
 * The document events that are worth listening to for an audio unlock, and why
 * each one is in the list.
 *
 * The HTML spec's activation-triggering input events are `keydown`,
 * `mousedown`, `pointerdown` **only when `pointerType` is `"mouse"`**,
 * `pointerup` when it is **not** `"mouse"`, and `touchend`
 * (html.spec.whatwg.org, "Tracking user activation"). A listener on
 * `pointerdown` alone therefore never sees an activation on a touch screen: it
 * runs on the way *down*, before the finger has lifted, and the spec gives the
 * page its activation on the way up. The consequence is not theoretical --
 * Android Chrome would need a second tap and iOS Safari, which only unlocks
 * Web Audio inside `touchend`/`click`, might never unlock at all. The cue
 * promises one tap, so one tap has to be enough.
 *
 * `click` is deliberately redundant: it is the event every historical Safari
 * unlock recipe uses, it is what a keyboard-activated control dispatches, and
 * a one-shot handler cannot be harmed by an extra chance to run.
 *
 * `mousedown` is **not** here, and that is not an oversight: a mouse also
 * sends `pointerdown` with `pointerType: "mouse"`, which is already in the
 * list, so adding it would buy a sixth listener and no new case.
 *
 * What one tap actually delivers, measured with a Playwright walkthrough on
 * 2026-10-24:
 *
 *   Chromium  pointerdown(touch), touchstart, pointerup(touch), touchend,
 *             mousedown, click(touch)
 *   WebKit    pointerdown(touch), touchstart, pointerup(touch), touchend
 *             -- **no `click` and no `mousedown` at all**
 *
 * So on WebKit, the browser whose gate is strictest, `pointerup` and
 * `touchend` are the only two listeners that can carry the unlock. Dropping
 * either of them would put iOS back where this fix found it.
 */
const UNLOCK_EVENTS = [
  'pointerdown',
  'pointerup',
  'touchend',
  'click',
  'keydown',
] as const

export interface BrewAlarm {
  /**
   * Whether this browser could ever play the tone at all.
   *
   * False only when there is no `AudioContext` constructor of either name. The
   * UI needs it to decide whether "tap anywhere to turn the sound on" is
   * advice or a lie: a tap cannot buy audio a browser does not have, and
   * telling a brewer to keep tapping would be worse than saying nothing.
   */
  audioSupported: boolean
  /**
   * Whether a tone would actually be heard right now.
   *
   * Reactive, and the UI is expected to show it. A brewer who cannot hear the
   * next addition has to be told so, because the failure is otherwise silent
   * by definition.
   */
  audioReady: Readonly<Ref<boolean>>
  /**
   * Unlock audio from *any* user gesture. No permission prompt.
   *
   * Separate from `arm` because the two have different rights to interrupt:
   * unlocking audio is invisible and can happen on any tap, while a
   * notification prompt is a modal the brewer did not ask for and may only
   * follow a deliberate "Start" press.
   */
  unlockAudio: () => void
  /**
   * The Start-button path: unlock audio *and* ask for notification
   * permission. Safe to call repeatedly; the context is created once.
   */
  arm: () => void
  /**
   * While enabled, the next real gesture anywhere in the document unlocks
   * audio; the listeners come off once the context is actually `running`.
   *
   * This is what makes the alarm survive a reload (#324, review round 2).
   * `arm()` runs from the Start click, but a brewer who reloads the page, is
   * handed a discarded tab back by Android, or navigates away and returns
   * mid-boil never presses Start again -- the button is hidden while the
   * timer runs. Without this, `context` stays null and **every remaining
   * addition and the flame-out are silent for the rest of that boil**, with
   * no error and nothing to click.
   */
  listenForGesture: (enabled: boolean) => void
  /**
   * Sound the alarm and raise a notification. Never throws.
   *
   * `key` becomes the notification's `tag`, which is what the OS dedupes on.
   * It must be per *event*, not a single constant for the app: a shared tag
   * makes every alarm replace the one before it in the tray, so a brewer who
   * steps away during the boil comes back to "Boil complete" with no trace
   * that the Citra was due five minutes earlier. Replacing a notification with
   * a later, different instruction is worse than showing neither.
   */
  fire: (key: string, title: string, body?: string) => void
  /** Release the AudioContext. Call from `onBeforeUnmount`. */
  dispose: () => void
}

export const useBrewAlarm = (): BrewAlarm => {
  let context: AudioContext | null = null
  let gestureWanted = false
  let listening = false

  const audioSupported = audioContextCtor() !== null
  const audioReady = ref(false)

  const startListening = (): void => {
    if (listening || typeof document === 'undefined') return
    listening = true
    for (const type of UNLOCK_EVENTS) {
      document.addEventListener(type, onGesture, true)
    }
  }

  const stopListening = (): void => {
    if (!listening || typeof document === 'undefined') return
    listening = false
    for (const type of UNLOCK_EVENTS) {
      document.removeEventListener(type, onGesture, true)
    }
  }

  /**
   * Recompute `audioReady` and start or stop the gesture listener to match.
   *
   * Called after every state change, including the AudioContext's own
   * `statechange` -- which is what makes the cue honest on a phone: iOS
   * suspends the context when the tab goes to the background, so the cue
   * comes back by itself rather than claiming sound that will not play.
   */
  const syncReady = (): void => {
    audioReady.value = !!context && context.state === 'running'
    // Listening stops on `running` and on nothing else. Not on "unlockAudio()
    // was called": the first event of a touch tap arrives before the page has
    // an activation, so that call can legitimately fail and the events that
    // follow it in the same tap are the ones that succeed.
    if (audioReady.value) stopListening()
    else if (gestureWanted && audioSupported) startListening()
  }

  function onGesture(event: Event): void {
    // `pointerdown` counts as an activation only from a mouse; from a finger
    // the activation arrives with `pointerup`/`touchend`/`click`, and a
    // context constructed before it is born `suspended` -- on WebKit,
    // sometimes permanently. Let the later events in the same tap do the work.
    if (event.type === 'pointerdown') {
      const pointerType = (event as PointerEvent).pointerType
      if (pointerType && pointerType !== 'mouse') return
    }
    unlockAudio()
  }

  const unlockAudio = (): void => {
    try {
      const Ctor = audioContextCtor()
      if (Ctor && !context) {
        context = new Ctor()
        context.addEventListener?.('statechange', syncReady)
      }
      // A context created during a gesture is usually already `running`, but
      // one that was suspended by the OS (phone locked, tab backgrounded)
      // needs waking, and `resume()` only succeeds from a gesture.
      if (context && context.state === 'suspended') {
        context
          .resume()
          .then(syncReady)
          .catch((): undefined => undefined)
      }
    } catch {
      // No audio on this browser. The timer does not care.
      context = null
    }
    syncReady()
  }

  const listenForGesture = (enabled: boolean): void => {
    gestureWanted = enabled
    if (!enabled) stopListening()
    else syncReady()
  }

  const arm = (): void => {
    unlockAudio()

    try {
      // Only from `default`: asking again after a denial is both futile (the
      // browser answers `denied` without a prompt) and, on some browsers,
      // counted against the origin.
      if (
        typeof Notification !== 'undefined' &&
        Notification.permission === 'default'
      ) {
        Notification.requestPermission().catch((): undefined => undefined)
      }
    } catch {
      /* no Notification API; the sound and the in-page cue remain */
    }
  }

  const beep = (): void => {
    if (!context) return
    try {
      if (context.state === 'suspended') {
        // Best-effort: outside a gesture this usually fails, and on iOS it
        // always does while the tab is in the background. Not an error.
        context.resume().catch((): undefined => undefined)
      }
      for (let i = 0; i < BEEP_COUNT; i++) {
        const startAt = context.currentTime + i * (BEEP_SECONDS + BEEP_GAP_SECONDS)
        const endAt = startAt + BEEP_SECONDS
        const oscillator = context.createOscillator()
        const gain = context.createGain()
        oscillator.type = 'sine'
        oscillator.frequency.value = BEEP_HZ
        // Ramp rather than a hard stop: a square-edged gate on a sine wave
        // clicks, and a click is what a cheap alarm sounds like.
        gain.gain.setValueAtTime(0.0001, startAt)
        gain.gain.exponentialRampToValueAtTime(PEAK_GAIN, startAt + 0.02)
        gain.gain.exponentialRampToValueAtTime(0.0001, endAt)
        oscillator.connect(gain)
        gain.connect(context.destination)
        oscillator.start(startAt)
        oscillator.stop(endAt + 0.02)
      }
    } catch {
      /* a refused or broken context must not stop the brew day */
    }
  }

  const notify = (key: string, title: string, body?: string): void => {
    try {
      if (typeof Notification === 'undefined') return
      if (Notification.permission !== 'granted') return
      // eslint-disable-next-line no-new -- the Notification is the side effect
      new Notification(title, {
        body,
        icon: NOTIFICATION_ICON,
        // Per event: see `fire` in the BrewAlarm interface above.
        tag: `hoppybrew-${key}`,
      })
    } catch {
      /* some browsers throw here when called outside a service worker */
    }
  }

  const fire = (key: string, title: string, body?: string): void => {
    beep()
    notify(key, title, body)
  }

  const dispose = (): void => {
    // The listener goes first, and unconditionally: a document-level handler
    // that outlived its component would keep a closed context alive and fire
    // on every tap for the rest of the session.
    gestureWanted = false
    stopListening()
    try {
      context?.removeEventListener?.('statechange', syncReady)
      context?.close().catch((): undefined => undefined)
    } catch {
      /* already closed */
    }
    context = null
    audioReady.value = false
  }

  return {
    audioSupported,
    audioReady,
    unlockAudio,
    arm,
    listenForGesture,
    fire,
    dispose,
  }
}
