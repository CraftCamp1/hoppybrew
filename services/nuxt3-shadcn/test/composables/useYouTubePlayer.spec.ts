/**
 * The embedded player and its progress saves (#560), against a fake IFrame
 * Player API: when a save goes out, when it does not, and what it carries.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  IFRAME_API_SRC,
  NOCOOKIE_HOST,
  PLAYER_STATE,
  SAVE_EVERY_MS,
  attachPlayer,
  createProgressTracker,
  loadIframeApi,
  resetIframeApi,
  resumePosition,
  type ProgressSave,
} from '@/composables/useYouTubePlayer'

/** A stand-in for `YT.Player`: records what it was built with, plays on demand. */
class FakePlayer {
  static last: FakePlayer | null = null
  time = 0
  duration = 845
  destroyed = false
  seeks: number[] = []
  constructor(
    public element: HTMLElement,
    public options: Record<string, any>
  ) {
    FakePlayer.last = this
  }

  getCurrentTime() {
    return this.time
  }

  getDuration() {
    return this.duration
  }

  seekTo(seconds: number) {
    this.seeks.push(seconds)
    this.time = seconds
  }

  playVideo() {}
  destroy() {
    this.destroyed = true
  }

  /** What YouTube does when the state changes. */
  emit(state: number) {
    this.options.events.onStateChange({ data: state })
  }
}

const fakeApi = { Player: FakePlayer as any }

let saves: Array<{ body: ProgressSave; keepalive: boolean }>
const save = (body: ProgressSave, options: { keepalive: boolean }) => {
  saves.push({ body, keepalive: options.keepalive })
}

beforeEach(() => {
  vi.useFakeTimers()
  saves = []
  FakePlayer.last = null
})

afterEach(() => {
  vi.useRealTimers()
  resetIframeApi()
  delete (window as any).YT
  delete (window as any).onYouTubeIframeAPIReady
})

const attach = (startSeconds = 0) => {
  const element = document.createElement('div')
  const controller = attachPlayer(fakeApi, element, { videoId: 'vidMash0001', startSeconds, save, origin: 'https://brew.example' })
  return { controller, player: FakePlayer.last as FakePlayer }
}

describe('the player', () => {
  it('is built on the privacy-enhanced host, inline on phones, at the resume point', () => {
    const { player } = attach(125.7)
    expect(player.options.host).toBe(NOCOOKIE_HOST)
    expect(player.options.videoId).toBe('vidMash0001')
    expect(player.options.playerVars).toMatchObject({ start: 125, playsinline: 1, rel: 0, origin: 'https://brew.example' })
  })

  it('seeks for a chapter', () => {
    const { controller, player } = attach()
    controller.seekTo(602)
    expect(player.seeks).toEqual([602])
  })
})

describe('progress saves', () => {
  it('saves nothing for a video that was opened and never played', () => {
    const { controller } = attach()
    document.dispatchEvent(new Event('visibilitychange'))
    controller.destroy()
    expect(saves).toEqual([])
  })

  it('saves every 15 s while playing', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 15
    vi.advanceTimersByTime(SAVE_EVERY_MS)
    player.time = 30
    vi.advanceTimersByTime(SAVE_EVERY_MS)
    expect(saves.map((s) => s.body.position_seconds)).toEqual([15, 30])
    expect(saves[0].body.duration_seconds).toBe(845)
    expect(saves[0].keepalive).toBe(false)
  })

  it('saves at once on pause and stops the timer', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 42.25
    player.emit(PLAYER_STATE.PAUSED)
    expect(saves.map((s) => s.body.position_seconds)).toEqual([42.3])
    vi.advanceTimersByTime(SAVE_EVERY_MS * 3)
    expect(saves).toHaveLength(1)
  })

  it('skips a save that would repeat the last one (pause, then the tab is hidden)', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 100
    player.emit(PLAYER_STATE.PAUSED)
    Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true })
    document.dispatchEvent(new Event('visibilitychange'))
    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true })
    expect(saves).toHaveLength(1)
  })

  it('saves with keepalive when the tab is hidden while playing', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 75
    Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true })
    document.dispatchEvent(new Event('visibilitychange'))
    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true })
    expect(saves).toEqual([{ body: { position_seconds: 75, duration_seconds: 845, ended: false }, keepalive: true }])
  })

  it('saves with keepalive when the page goes away', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 80
    window.dispatchEvent(new Event('pagehide'))
    expect(saves.at(-1)).toMatchObject({ keepalive: true, body: { position_seconds: 80 } })
  })

  it('reports the end, even at a position already saved', () => {
    const { player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 845
    player.emit(PLAYER_STATE.PAUSED)
    player.emit(PLAYER_STATE.ENDED)
    expect(saves.map((s) => s.body.ended)).toEqual([false, true])
  })

  it('saves once more and lets go of everything when destroyed', () => {
    const { controller, player } = attach()
    player.emit(PLAYER_STATE.PLAYING)
    player.time = 200
    controller.destroy()
    expect(saves).toEqual([{ body: { position_seconds: 200, duration_seconds: 845, ended: false }, keepalive: true }])
    expect(player.destroyed).toBe(true)
    // The listeners are gone too.
    window.dispatchEvent(new Event('pagehide'))
    vi.advanceTimersByTime(SAVE_EVERY_MS * 2)
    expect(saves).toHaveLength(1)
  })
})

describe('createProgressTracker on its own', () => {
  it('sends no duration it does not know', () => {
    let position = 10
    const tracker = createProgressTracker({ getPosition: () => position, getDuration: () => 0, save })
    tracker.playing()
    tracker.paused()
    expect(saves[0].body.duration_seconds).toBeNull()
    position = Number.NaN
    tracker.playing()
    expect(tracker.flush()).toBe(false)
  })
})

describe('resumePosition', () => {
  it.each([
    [0, 845, 0],
    [3, 845, 0],
    [400.9, 845, 400],
    [830, 845, 0], // within the last 3 %: start over
    [400, null, 400],
  ])('%s of %s -> %s', (position, duration, expected) => {
    expect(resumePosition(position, duration)).toBe(expected)
  })
})

describe('loadIframeApi', () => {
  it('uses an API that is already there', async () => {
    ;(window as any).YT = fakeApi
    await expect(loadIframeApi()).resolves.toBe(fakeApi)
  })

  it('adds the script once and resolves when YouTube calls back', async () => {
    const first = loadIframeApi()
    const second = loadIframeApi()
    const scripts = [...document.head.querySelectorAll('script')].filter((s) => s.src === IFRAME_API_SRC)
    expect(scripts).toHaveLength(1)
    ;(window as any).YT = fakeApi
    ;(window as any).onYouTubeIframeAPIReady()
    await expect(first).resolves.toBe(fakeApi)
    await expect(second).resolves.toBe(fakeApi)
    scripts.forEach((s) => s.remove())
  })

  it('rejects when the script cannot load, and may be tried again', async () => {
    const attempt = loadIframeApi()
    const script = [...document.head.querySelectorAll('script')].find((s) => s.src === IFRAME_API_SRC)!
    script.onerror?.(new Event('error'))
    await expect(attempt).rejects.toThrow('could not be loaded')
    script.remove()
    loadIframeApi().catch((): undefined => undefined)
    expect([...document.head.querySelectorAll('script')].filter((s) => s.src === IFRAME_API_SRC)).toHaveLength(1)
  })
})
