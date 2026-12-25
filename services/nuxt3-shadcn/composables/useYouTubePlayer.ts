/**
 * The embedded YouTube player and watch-progress tracking (#560).
 *
 * The player is YouTube's IFrame Player API with the privacy-enhanced host
 * (`www.youtube-nocookie.com`), so HoppyBrew can read the position and resume
 * where the brewer stopped. The API's script comes from `www.youtube.com`;
 * thumbnails from `i.ytimg.com`. Those three hosts are all a Content-Security
 * -Policy would need to allow (see the nginx example config).
 *
 * **When progress is saved.** Every 15 s while playing, and at once on pause,
 * on the end of the video, when the tab is hidden (the phone locks, the app is
 * switched) and when the page is left. Saves closer than a second to the last
 * one are skipped, which is what keeps a pause followed by a visibility change
 * from sending two. Nothing is saved for a video that was opened and never
 * played, so looking at a page does not put it in "Continue watching". The
 * saves made as the page goes away use `keepalive`, so they survive it.
 *
 * The server decides "watched" (90 % of the duration it has from YouTube, or
 * the end); the player only reports where it is.
 */
import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { tx } from '@/lib/translate'

export const IFRAME_API_SRC = 'https://www.youtube.com/iframe_api'
export const NOCOOKIE_HOST = 'https://www.youtube-nocookie.com'
export const SAVE_EVERY_MS = 15_000
/** Matches WATCHED_FRACTION in modules/video_library_service.py. */
export const WATCHED_FRACTION = 0.9

/** YT.PlayerState */
export const PLAYER_STATE = { ENDED: 0, PLAYING: 1, PAUSED: 2, BUFFERING: 3, CUED: 5 } as const

export interface YTPlayer {
  getCurrentTime(): number
  getDuration(): number
  seekTo(seconds: number, allowSeekAhead: boolean): void
  playVideo(): void
  destroy(): void
}

export interface YTApi {
  Player: new (element: HTMLElement, options: Record<string, unknown>) => YTPlayer
}

export interface ProgressSave {
  position_seconds: number
  duration_seconds: number | null
  ended: boolean
}

export type SaveProgress = (body: ProgressSave, options: { keepalive: boolean }) => unknown

let apiPromise: Promise<YTApi> | null = null

/** Load the IFrame API once per page; later calls share the same promise. */
export const loadIframeApi = (win: Window & { YT?: Partial<YTApi>; onYouTubeIframeAPIReady?: () => void } = window): Promise<YTApi> => {
  if (win.YT?.Player) return Promise.resolve(win.YT as YTApi)
  if (apiPromise) return apiPromise
  apiPromise = new Promise<YTApi>((resolve, reject) => {
    const previous = win.onYouTubeIframeAPIReady
    win.onYouTubeIframeAPIReady = () => {
      previous?.()
      resolve(win.YT as YTApi)
    }
    const script = win.document.createElement('script')
    script.src = IFRAME_API_SRC
    script.async = true
    script.onerror = () => {
      apiPromise = null
      reject(new Error(tx('The YouTube player could not be loaded.')))
    }
    win.document.head.appendChild(script)
  })
  return apiPromise
}

/** For tests: forget a load in progress. */
export const resetIframeApi = () => {
  apiPromise = null
}

/**
 * Where to start: the saved position, unless it is so close to the start or
 * the end that starting over is what anybody would want.
 */
export const resumePosition = (position: number | null | undefined, duration: number | null | undefined): number => {
  if (!position || position < 5) return 0
  if (duration && position >= duration * 0.97) return 0
  return Math.floor(position)
}

export interface ProgressTrackerOptions {
  getPosition: () => number
  getDuration: () => number | null
  save: SaveProgress
  intervalMs?: number
  minDeltaSeconds?: number
}

/** The timing rules above, without a player: tested with fake timers. */
export const createProgressTracker = (options: ProgressTrackerOptions) => {
  const intervalMs = options.intervalMs ?? SAVE_EVERY_MS
  const minDelta = options.minDeltaSeconds ?? 1
  let timer: ReturnType<typeof setInterval> | null = null
  let lastSaved: number | null = null
  let played = false

  const stopTimer = () => {
    if (timer !== null) clearInterval(timer)
    timer = null
  }

  /** Save now, unless nothing moved. Returns whether a save was sent. */
  const flush = ({ keepalive = false, ended = false } = {}): boolean => {
    if (!played) return false
    const position = options.getPosition()
    if (!Number.isFinite(position) || position < 0) return false
    if (!ended && lastSaved !== null && Math.abs(position - lastSaved) < minDelta) return false
    lastSaved = position
    const duration = options.getDuration()
    options.save(
      {
        position_seconds: Math.round(position * 10) / 10,
        duration_seconds: duration && Number.isFinite(duration) && duration > 0 ? duration : null,
        ended,
      },
      { keepalive }
    )
    return true
  }

  return {
    playing() {
      played = true
      if (timer === null) timer = setInterval(() => flush(), intervalMs)
    },
    paused() {
      stopTimer()
      flush()
    },
    ended() {
      stopTimer()
      flush({ ended: true })
    },
    flush,
    dispose: stopTimer,
  }
}

export interface AttachOptions {
  videoId: string
  startSeconds: number
  save: SaveProgress
  onStateChange?: (state: number) => void
  onError?: (code: number) => void
  origin?: string
}

/** Create the player in `element` and wire it to a tracker and the page's lifecycle. */
export const attachPlayer = (api: YTApi, element: HTMLElement, options: AttachOptions, doc: Document = document) => {
  let player: YTPlayer | null = null
  const tracker = createProgressTracker({
    getPosition: () => player?.getCurrentTime() ?? Number.NaN,
    getDuration: () => player?.getDuration() ?? null,
    save: options.save,
  })

  const onVisibility = () => {
    if (doc.visibilityState === 'hidden') tracker.flush({ keepalive: true })
  }
  const onPageHide = () => tracker.flush({ keepalive: true })
  doc.addEventListener('visibilitychange', onVisibility)
  doc.defaultView?.addEventListener('pagehide', onPageHide)

  player = new api.Player(element, {
    host: NOCOOKIE_HOST,
    videoId: options.videoId,
    width: '100%',
    height: '100%',
    playerVars: {
      start: Math.max(0, Math.floor(options.startSeconds)),
      playsinline: 1,
      rel: 0,
      enablejsapi: 1,
      ...(options.origin ? { origin: options.origin } : {}),
    },
    events: {
      onStateChange: (event: { data: number }) => {
        if (event.data === PLAYER_STATE.PLAYING) tracker.playing()
        else if (event.data === PLAYER_STATE.PAUSED) tracker.paused()
        else if (event.data === PLAYER_STATE.ENDED) tracker.ended()
        options.onStateChange?.(event.data)
      },
      onError: (event: { data: number }) => options.onError?.(event.data),
    },
  })

  return {
    tracker,
    seekTo(seconds: number) {
      player?.seekTo(Math.max(0, seconds), true)
      player?.playVideo()
    },
    destroy() {
      tracker.flush({ keepalive: true })
      tracker.dispose()
      doc.removeEventListener('visibilitychange', onVisibility)
      doc.defaultView?.removeEventListener('pagehide', onPageHide)
      player?.destroy()
      player = null
    },
  }
}

/** The player for a component: created on mount, saved and destroyed on unmount. */
export const useYouTubePlayer = (target: Ref<HTMLElement | null>, options: AttachOptions) => {
  const failed = ref<string | null>(null)
  const ready = ref(false)
  let controller: ReturnType<typeof attachPlayer> | null = null
  let unmounted = false

  onMounted(async () => {
    try {
      const api = await loadIframeApi()
      if (unmounted || !target.value) return
      controller = attachPlayer(api, target.value, {
        ...options,
        origin: options.origin ?? window.location.origin,
      })
      ready.value = true
    } catch (error) {
      failed.value = error instanceof Error ? error.message : tx('The YouTube player could not be loaded.')
    }
  })

  onBeforeUnmount(() => {
    unmounted = true
    controller?.destroy()
    controller = null
  })

  return {
    ready,
    failed,
    seekTo: (seconds: number) => controller?.seekTo(seconds),
  }
}
