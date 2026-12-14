/**
 * The video library's components (#560): the description renders a stranger's
 * text safely, chapters seek, the filter bar emits whole filter states, cards
 * show progress, sections show "N of M watched".
 */
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import VideoCard from '@/components/library/videos/VideoCard.vue'
import VideoDescription from '@/components/library/videos/VideoDescription.vue'
import VideoFilterBar from '@/components/library/videos/VideoFilterBar.vue'
import VideoSectionList from '@/components/library/videos/VideoSectionList.vue'
import { DEFAULT_FILTERS } from '@/composables/videoLibraryQuery'
import type { VideoCard as Card, VideoSection } from '@/composables/useVideoLibrary'

const card = (overrides: Partial<Card> = {}): Card => ({
  id: 7,
  youtube_video_id: 'vidMash0001',
  title: 'Mash pH explained',
  thumbnail_url: 'https://i.ytimg.com/vi/vidMash0001/mqdefault.jpg',
  duration_seconds: 845,
  published_at: '2022-03-01T17:00:00Z',
  view_count: 52000,
  channel_title: 'David Heath Homebrew',
  is_available: true,
  unavailable_reason: null,
  state: {
    status: 'unwatched',
    position_seconds: 0,
    watched_at: null,
    last_watched_at: null,
    favourite: false,
    watch_later: false,
    rating: null,
    notes: null,
  },
  ...overrides,
})

describe('VideoDescription', () => {
  const description = [
    'Water chemistry <script>alert(1)</script> made easy.',
    '0:00 Intro',
    '1:30 Why pH matters',
    'Kit list: https://example.com/kit?ref=hb. Also javascript:alert(2)',
  ].join('\n')

  it('renders markup as text and only http(s) links, opening in a new tab', () => {
    const wrapper = mount(VideoDescription, { props: { description, tags: [] } })
    const text = wrapper.get('[data-testid="video-description"]')
    expect(text.find('script').exists()).toBe(false)
    expect(text.text()).toContain('<script>alert(1)</script>')
    const links = text.findAll('a')
    expect(links.map((a) => a.attributes('href'))).toEqual(['https://example.com/kit?ref=hb'])
    expect(links[0].attributes('target')).toBe('_blank')
    expect(links[0].attributes('rel')).toContain('noopener')
  })

  it('lists the chapters and seeks to one', async () => {
    const wrapper = mount(VideoDescription, { props: { description, tags: ['mash'] } })
    const chapters = wrapper.get('[data-testid="video-chapters"]').findAll('button')
    expect(chapters.map((b) => b.text())).toEqual(['0:00Intro', '1:30Why pH matters'])
    await chapters[1].trigger('click')
    expect(wrapper.emitted('seek')).toEqual([[90]])
  })

  it('makes a timestamp inside the text a seek button too', async () => {
    const wrapper = mount(VideoDescription, { props: { description: 'Skip to 12:30 for the mash.', tags: [] } })
    await wrapper.get('[data-testid="video-description"] button').trigger('click')
    expect(wrapper.emitted('seek')).toEqual([[750]])
  })
})

describe('VideoCard', () => {
  it('shows the length, and a progress bar while in progress', () => {
    const wrapper = mount(VideoCard, {
      props: { video: card({ state: { ...card().state, status: 'in_progress', position_seconds: 422 } }), section: '12' },
    })
    expect(wrapper.text()).toContain('14:05')
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('50')
    expect(wrapper.get('a').attributes('href')).toBe('/library/videos/7?section=12')
  })

  it('marks a watched video and one that left YouTube', () => {
    const watched = mount(VideoCard, { props: { video: card({ state: { ...card().state, status: 'watched' } }) } })
    expect(watched.text()).toContain('Watched')
    const gone = mount(VideoCard, { props: { video: card({ is_available: false }) } })
    expect(gone.text()).toContain('No longer on YouTube')
  })
})

describe('VideoSectionList', () => {
  const sections: VideoSection[] = Array.from({ length: 8 }, (_, i) => ({
    key: String(i + 1),
    playlist_id: i + 1,
    channel_id: 1,
    title: `Playlist ${i + 1}`,
    thumbnail_url: null as string | null,
    video_count: 10,
    total_seconds: 6000,
    watched_count: i,
    in_progress_count: 0,
  }))

  it('shows count, total and N of M watched, folding after six', async () => {
    const wrapper = mount(VideoSectionList, { props: { sections, active: '' } })
    const buttons = wrapper.findAll('[data-testid^="video-section-"]')
    expect(buttons).toHaveLength(6)
    expect(buttons[2].text()).toContain('10 videos')
    expect(buttons[2].text()).toContain('1 h 40 min')
    expect(buttons[2].text()).toContain('2 of 10 watched')
    await wrapper.findAll('button').find((b) => b.text() === 'Show all 8 sections')!.trigger('click')
    expect(wrapper.findAll('[data-testid^="video-section-"]')).toHaveLength(8)
  })

  it('keeps the active section visible and toggles it off', async () => {
    const wrapper = mount(VideoSectionList, { props: { sections, active: '8' } })
    const active = wrapper.get('[data-testid="video-section-8"]')
    expect(active.attributes('aria-pressed')).toBe('true')
    await active.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['']])
  })
})

describe('VideoFilterBar', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  const mountBar = () =>
    mount(VideoFilterBar, {
      props: { filters: { ...DEFAULT_FILTERS, page: 3 }, sections: [], favouriteCount: 2, watchLaterCount: 5 },
    })

  it('debounces the search and starts again at page 1', async () => {
    const wrapper = mountBar()
    const input = wrapper.get('[data-testid="video-search"]')
    await input.setValue('lag')
    await input.setValue('lager')
    expect(wrapper.emitted('change')).toBeUndefined()
    vi.advanceTimersByTime(400)
    expect(wrapper.emitted('change')).toEqual([[{ ...DEFAULT_FILTERS, q: 'lager', page: 1 }]])
  })

  it('toggles watch later and changes the sort', async () => {
    const wrapper = mountBar()
    await wrapper.findAll('button').find((b) => b.text().startsWith('Watch later'))!.trigger('click')
    await wrapper.get('[data-testid="video-sort"]').setValue('newest')
    expect(wrapper.emitted('change')).toEqual([
      [{ ...DEFAULT_FILTERS, watchLater: true, page: 1 }],
      [{ ...DEFAULT_FILTERS, sort: 'newest', page: 1 }],
    ])
  })
})
