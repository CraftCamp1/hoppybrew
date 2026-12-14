/**
 * The video library's requests (#560). Every call rejects with an `ApiError`
 * (see `useApi.ts`) on a non-2xx answer and with fetch's own error when there
 * is no answer.
 *
 * `normaliseOverview` exists because an answer is not always the shape asked
 * for: the backend-free smoke sweep answers every `/api/**` with `[]`, and a
 * page that indexed into that would fail for a reason that has nothing to do
 * with it. Anything that is not an object reads as an empty library.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'
import type { WatchStatus } from '@/composables/videoLibraryQuery'

export interface VideoState {
  status: WatchStatus
  position_seconds: number
  watched_at: string | null
  last_watched_at: string | null
  favourite: boolean
  watch_later: boolean
  rating: number | null
  notes: string | null
}

export interface VideoCard {
  id: number
  youtube_video_id: string
  title: string
  thumbnail_url: string | null
  duration_seconds: number | null
  published_at: string | null
  view_count: number | null
  channel_title: string | null
  is_available: boolean
  unavailable_reason: string | null
  state: VideoState
}

export interface PlaylistContext {
  playlist_id: number
  title: string
  index: number
  size: number
  previous: VideoCard | null
  next: VideoCard | null
}

export interface VideoDetail extends VideoCard {
  description: string | null
  tags: string[]
  like_count: number | null
  playlists: Array<{ playlist_id: number; title: string }>
  playlist: PlaylistContext | null
}

export interface VideoSection {
  key: string
  playlist_id: number | null
  channel_id: number
  title: string
  thumbnail_url: string | null
  video_count: number
  total_seconds: number
  watched_count: number
  in_progress_count: number
}

export interface SyncStatus {
  status: 'running' | 'ok' | 'failed' | null
  started_at: string | null
  finished_at: string | null
  detail: string | null
}

export interface VideoOverview {
  configured: boolean
  sync: SyncStatus
  channels: Array<{
    id: number
    handle: string
    title: string | null
    thumbnail_url: string | null
    last_synced_at: string | null
  }>
  sections: VideoSection[]
  continue_watching: VideoCard[]
  total_videos: number
  watched_count: number
  watch_later_count: number
  favourite_count: number
}

export interface VideoAdminSettings {
  has_api_key: boolean
  api_key_hint: string | null
  nightly_sync: boolean
  sync: SyncStatus
  last_sync_summary: Record<string, number> | null
  channels: Array<{
    id: number
    handle: string
    title: string | null
    youtube_channel_id: string | null
    enabled: boolean
    last_synced_at: string | null
  }>
  default_channel_handle: string
}

export interface VideoPage {
  items: VideoCard[]
  total: number
}

export interface ProgressBody {
  position_seconds: number
  duration_seconds?: number | null
  ended?: boolean
}

export type VideoStateChange = Partial<
  Pick<VideoState, 'favourite' | 'watch_later' | 'rating' | 'notes'>
> & { status?: 'watched' | 'unwatched' }

const EMPTY_SYNC: SyncStatus = { status: null, started_at: null, finished_at: null, detail: null }

export const emptyOverview = (): VideoOverview => ({
  configured: false,
  sync: { ...EMPTY_SYNC },
  channels: [],
  sections: [],
  continue_watching: [],
  total_videos: 0,
  watched_count: 0,
  watch_later_count: 0,
  favourite_count: 0,
})

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

/** An overview from whatever came back; anything unexpected is an empty library. */
export const normaliseOverview = (body: unknown): VideoOverview => {
  const empty = emptyOverview()
  if (!isObject(body)) return empty
  const list = <T>(value: unknown): T[] => (Array.isArray(value) ? (value as T[]) : [])
  const count = (value: unknown): number => (typeof value === 'number' ? value : 0)
  return {
    configured: body.configured === true,
    sync: isObject(body.sync) ? { ...EMPTY_SYNC, ...(body.sync as Partial<SyncStatus>) } : empty.sync,
    channels: list(body.channels),
    sections: list(body.sections),
    continue_watching: list(body.continue_watching),
    total_videos: count(body.total_videos),
    watched_count: count(body.watched_count),
    watch_later_count: count(body.watch_later_count),
    favourite_count: count(body.favourite_count),
  }
}

const JSON_HEADERS = { 'Content-Type': 'application/json', Accept: 'application/json' }

export const useVideoLibrary = () => {
  const { buildUrl } = useApiConfig()

  /** Sections, "Continue watching", counts and the last sync. */
  const getOverview = async (): Promise<VideoOverview> =>
    normaliseOverview(await requestApiJson(buildUrl('/video-library')))

  /** One page of videos; `params` comes from `apiParamsFromFilters`. */
  const listVideos = async (params: string): Promise<VideoPage> => {
    const response = await sendApiRequest(buildUrl(`/video-library/videos?${params}`), {
      headers: { Accept: 'application/json' },
    })
    const body = await response.json()
    const items: VideoCard[] = Array.isArray(body) ? body : []
    const header = Number(response.headers.get('X-Total-Count'))
    return { items, total: Number.isFinite(header) && header >= items.length ? header : items.length }
  }

  /** One video; `section` picks which of its playlists gives previous/next. */
  const getVideo = async (id: number | string, section?: string): Promise<VideoDetail> => {
    const query = section ? `?section=${encodeURIComponent(section)}` : ''
    return await requestApiJson<VideoDetail>(buildUrl(`/video-library/videos/${id}${query}`))
  }

  const updateVideoState = async (
    id: number | string,
    change: VideoStateChange
  ): Promise<VideoState> =>
    await requestApiJson<VideoState>(buildUrl(`/video-library/videos/${id}/state`), {
      method: 'PATCH',
      headers: JSON_HEADERS,
      body: JSON.stringify(change),
    })

  /**
   * Where playback is. `keepalive` lets the request outlive the page, for the
   * save made as the tab is closed or the phone locks.
   */
  const saveProgress = async (
    id: number | string,
    body: ProgressBody,
    options: { keepalive?: boolean } = {}
  ): Promise<VideoState> =>
    await requestApiJson<VideoState>(buildUrl(`/video-library/videos/${id}/progress`), {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify(body),
      keepalive: options.keepalive === true,
    })

  // -- admin ---------------------------------------------------------------

  const getAdminSettings = async (): Promise<VideoAdminSettings> =>
    await requestApiJson<VideoAdminSettings>(buildUrl('/video-library/admin/settings'))

  /** `api_key`: leave it out to keep the stored key, `''` to clear it. */
  const saveAdminSettings = async (body: {
    api_key?: string
    nightly_sync?: boolean
  }): Promise<VideoAdminSettings> =>
    await requestApiJson<VideoAdminSettings>(buildUrl('/video-library/admin/settings'), {
      method: 'PUT',
      headers: JSON_HEADERS,
      body: JSON.stringify(body),
    })

  /** Start a sync; it runs on the server. Poll `getAdminSettings` for the outcome. */
  const startSync = async (): Promise<SyncStatus> =>
    await requestApiJson<SyncStatus>(buildUrl('/video-library/admin/sync'), {
      method: 'POST',
      headers: { Accept: 'application/json' },
    })

  const addChannel = async (handle: string) =>
    await requestApiJson(buildUrl('/video-library/admin/channels'), {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ handle }),
    })

  return {
    getOverview,
    listVideos,
    getVideo,
    updateVideoState,
    saveProgress,
    getAdminSettings,
    saveAdminSettings,
    startSync,
    addChannel,
  }
}
