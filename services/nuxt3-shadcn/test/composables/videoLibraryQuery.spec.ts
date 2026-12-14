/**
 * The video library's filters in the URL and in the API request (#560).
 */
import { describe, expect, it } from 'vitest'
import {
  DEFAULT_FILTERS,
  apiParamsFromFilters,
  filtersFromQuery,
  hasActiveFilters,
  queryFromFilters,
  withChange,
  type VideoFilters,
} from '@/composables/videoLibraryQuery'

const full: VideoFilters = {
  q: 'mash ph',
  section: '12',
  status: 'in_progress',
  favourite: true,
  watchLater: true,
  duration: 'long',
  from: '2022-01-01',
  to: '2023-12-31',
  sort: 'most_viewed',
  page: 3,
}

describe('filters <-> URL query', () => {
  it('an empty query is the defaults, and the defaults write an empty query', () => {
    expect(filtersFromQuery({})).toEqual(DEFAULT_FILTERS)
    expect(queryFromFilters({ ...DEFAULT_FILTERS })).toEqual({})
  })

  it('round-trips every filter with short keys', () => {
    const query = queryFromFilters(full)
    expect(query).toEqual({
      q: 'mash ph',
      section: '12',
      status: 'in_progress',
      fav: '1',
      later: '1',
      duration: 'long',
      from: '2022-01-01',
      to: '2023-12-31',
      sort: 'most_viewed',
      page: '3',
    })
    expect(filtersFromQuery(query)).toEqual(full)
  })

  it('keeps an "other uploads" section', () => {
    expect(filtersFromQuery({ section: 'other-2' }).section).toBe('other-2')
  })

  it('drops values it does not know instead of trusting the URL', () => {
    const filters = filtersFromQuery({
      section: "1' OR 1=1",
      status: 'paused',
      duration: 'forever',
      sort: 'random',
      from: '2023-13-45',
      to: 'yesterday',
      page: '-4',
      fav: 'yes',
    })
    expect(filters).toEqual(DEFAULT_FILTERS)
  })

  it('reads the first of a repeated key', () => {
    expect(filtersFromQuery({ q: ['lager', 'ale'] }).q).toBe('lager')
  })

  it('trims the search and leaves a blank one out of the URL', () => {
    expect(queryFromFilters({ ...DEFAULT_FILTERS, q: '   ' })).toEqual({})
    expect(queryFromFilters({ ...DEFAULT_FILTERS, q: ' ipa ' })).toEqual({ q: 'ipa' })
  })
})

describe('filters -> API parameters', () => {
  it('names every filter as the backend does and pages by skip/limit', () => {
    const params = new URLSearchParams(apiParamsFromFilters(full, 24))
    expect(Object.fromEntries(params)).toEqual({
      q: 'mash ph',
      section: '12',
      status: 'in_progress',
      favourite: 'true',
      watch_later: 'true',
      duration: 'long',
      published_from: '2022-01-01',
      published_to: '2023-12-31',
      sort: 'most_viewed',
      skip: '48',
      limit: '24',
    })
  })

  it('sends only the sort and the page for the defaults', () => {
    expect(apiParamsFromFilters({ ...DEFAULT_FILTERS })).toBe('sort=playlist&skip=0&limit=24')
  })

  it('encodes what the user typed', () => {
    expect(apiParamsFromFilters({ ...DEFAULT_FILTERS, q: '100% & more' })).toContain('q=100%25+%26+more')
  })
})

describe('changing filters', () => {
  it('goes back to page 1 when anything but the page changes', () => {
    expect(withChange(full, { status: 'watched' }).page).toBe(1)
    expect(withChange(full, { page: 5 }).page).toBe(5)
  })

  it('knows when anything narrows the list', () => {
    expect(hasActiveFilters({ ...DEFAULT_FILTERS })).toBe(false)
    expect(hasActiveFilters({ ...DEFAULT_FILTERS, sort: 'newest', page: 4 })).toBe(false)
    expect(hasActiveFilters({ ...DEFAULT_FILTERS, watchLater: true })).toBe(true)
  })
})
