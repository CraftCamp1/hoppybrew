/**
 * The video library's search, filters, sort and page, and how they travel (#560).
 *
 * One `VideoFilters` object is the page's state. It is written into the URL
 * query (so a view can be shared and survives a reload) and read back from it,
 * and it is turned into the backend's query parameters. All three mappings are
 * pure and live here so they can be tested without mounting the page.
 *
 * The URL keeps only what differs from the defaults, with short keys
 * (`fav`, `later`, `from`, `to`), so `/library/videos` stays clean until
 * someone narrows it. Anything the URL says that is not a known value is
 * ignored rather than trusted: a hand-edited link cannot put the page into a
 * state the backend would refuse.
 */

import { tx } from '@/lib/translate'

export type WatchStatus = 'unwatched' | 'in_progress' | 'watched'
export type DurationBand = 'short' | 'medium' | 'long' | 'extra_long'
export type VideoSort =
  | 'playlist'
  | 'newest'
  | 'oldest'
  | 'most_viewed'
  | 'longest'
  | 'shortest'
  | 'recently_watched'

export interface VideoFilters {
  q: string
  /** A playlist id, `other-<channel id>`, or '' for every section. */
  section: string
  status: WatchStatus | ''
  favourite: boolean
  watchLater: boolean
  duration: DurationBand | ''
  /** `YYYY-MM-DD`, inclusive. */
  from: string
  to: string
  sort: VideoSort
  /** 1-based. */
  page: number
}

export const PAGE_SIZE = 24

export const DEFAULT_FILTERS: Readonly<VideoFilters> = Object.freeze({
  q: '',
  section: '',
  status: '',
  favourite: false,
  watchLater: false,
  duration: '',
  from: '',
  to: '',
  sort: 'playlist',
  page: 1,
})

export const SORT_OPTIONS: ReadonlyArray<{ value: VideoSort; label: string }> = [
  { value: 'playlist', label: tx('Playlist order') },
  { value: 'newest', label: tx('Newest') },
  { value: 'oldest', label: tx('Oldest') },
  { value: 'most_viewed', label: tx('Most viewed') },
  { value: 'longest', label: tx('Longest') },
  { value: 'shortest', label: tx('Shortest') },
  { value: 'recently_watched', label: tx('Recently watched') },
]

export const STATUS_OPTIONS: ReadonlyArray<{ value: WatchStatus; label: string }> = [
  { value: 'unwatched', label: tx('Unwatched') },
  { value: 'in_progress', label: tx('In progress') },
  { value: 'watched', label: tx('Watched') },
]

/** Same bands as `DURATION_BANDS` in modules/video_library_service.py. */
export const DURATION_OPTIONS: ReadonlyArray<{ value: DurationBand; label: string }> = [
  { value: 'short', label: tx('Under 10 min') },
  { value: 'medium', label: tx('10-20 min') },
  { value: 'long', label: tx('20-40 min') },
  { value: 'extra_long', label: tx('Over 40 min') },
]

const SORTS = new Set<string>(SORT_OPTIONS.map((o) => o.value))
const STATUSES = new Set<string>(STATUS_OPTIONS.map((o) => o.value))
const DURATIONS = new Set<string>(DURATION_OPTIONS.map((o) => o.value))
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/
const SECTION_RE = /^(\d+|other-\d+)$/

type QueryValue = string | null | undefined | Array<string | null>

/** The first value of a query key, as a string ('' when absent). */
const first = (value: QueryValue | unknown): string => {
  const raw = Array.isArray(value) ? value[0] : value
  return typeof raw === 'string' ? raw : ''
}

const isRealDate = (value: string): boolean =>
  DATE_RE.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`))

/** Read the page's state back out of `route.query`. Unknown values are dropped. */
export const filtersFromQuery = (query: Record<string, unknown>): VideoFilters => {
  const status = first(query.status)
  const duration = first(query.duration)
  const sort = first(query.sort)
  const section = first(query.section)
  const from = first(query.from)
  const to = first(query.to)
  const page = Number.parseInt(first(query.page), 10)
  return {
    q: first(query.q).slice(0, 200),
    section: SECTION_RE.test(section) ? section : '',
    status: STATUSES.has(status) ? (status as WatchStatus) : '',
    favourite: first(query.fav) === '1',
    watchLater: first(query.later) === '1',
    duration: DURATIONS.has(duration) ? (duration as DurationBand) : '',
    from: isRealDate(from) ? from : '',
    to: isRealDate(to) ? to : '',
    sort: SORTS.has(sort) ? (sort as VideoSort) : DEFAULT_FILTERS.sort,
    page: Number.isFinite(page) && page > 1 ? page : 1,
  }
}

/** The URL query for a state: only what differs from the defaults. */
export const queryFromFilters = (filters: VideoFilters): Record<string, string> => {
  const query: Record<string, string> = {}
  const q = filters.q.trim()
  if (q) query.q = q
  if (filters.section) query.section = filters.section
  if (filters.status) query.status = filters.status
  if (filters.favourite) query.fav = '1'
  if (filters.watchLater) query.later = '1'
  if (filters.duration) query.duration = filters.duration
  if (filters.from) query.from = filters.from
  if (filters.to) query.to = filters.to
  if (filters.sort !== DEFAULT_FILTERS.sort) query.sort = filters.sort
  if (filters.page > 1) query.page = String(filters.page)
  return query
}

/** The backend's query string for one page of `GET /video-library/videos`. */
export const apiParamsFromFilters = (
  filters: VideoFilters,
  pageSize: number = PAGE_SIZE
): string => {
  const params = new URLSearchParams()
  const q = filters.q.trim()
  if (q) params.set('q', q)
  if (filters.section) params.set('section', filters.section)
  if (filters.status) params.set('status', filters.status)
  if (filters.favourite) params.set('favourite', 'true')
  if (filters.watchLater) params.set('watch_later', 'true')
  if (filters.duration) params.set('duration', filters.duration)
  if (filters.from) params.set('published_from', filters.from)
  if (filters.to) params.set('published_to', filters.to)
  params.set('sort', filters.sort)
  params.set('skip', String((Math.max(1, filters.page) - 1) * pageSize))
  params.set('limit', String(pageSize))
  return params.toString()
}

/** True when anything narrows the list (the page number does not count). */
export const hasActiveFilters = (filters: VideoFilters): boolean =>
  Boolean(
    filters.q.trim() ||
      filters.section ||
      filters.status ||
      filters.favourite ||
      filters.watchLater ||
      filters.duration ||
      filters.from ||
      filters.to
  )

/**
 * A change to anything but the page number starts again at page 1: page 4 of
 * a different search is rarely what anybody means.
 */
export const withChange = (
  filters: VideoFilters,
  change: Partial<VideoFilters>
): VideoFilters => {
  const next = { ...filters, ...change }
  if (!('page' in change)) next.page = 1
  return next
}
