/**
 * The Beer Styles page after a fresh-install test (2.1.1):
 *
 * - a card leaves out a range the style has no value for, instead of
 *   "N/A ABV N/A IBU N/A" (several BA styles have none);
 * - a long name wraps, and the card carries the whole name as a tooltip;
 * - the refresh status is a sentence ("Styles updated 15 Dec, 168 styles")
 *   rather than a bare lowercase "success" pill;
 * - a viewer's page does not ask for the refresh status, which the API
 *   refuses a viewer (a red 403 in the console).
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import BeerStyleGrid from '@/components/beer-styles/BeerStyleGrid.vue'
import BeerStyleRefreshStatus from '@/components/beer-styles/BeerStyleRefreshStatus.vue'
import { beerStyleRefreshSentence, hasStyleRange, type BeerStyleRefreshRun } from '@/composables/beerStyleList'
import { clearCurrentUser } from '@/composables/useCurrentUser'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { useViewMode } from '@/composables/useViewMode'
import BeerStylesPage from '@/pages/beer-styles/index.vue'
import type { BeerStyle } from '~/types/beer-style'

const STUBS = { Icon: true, BeerGlass: true, NuxtLink: true }

const style = (over: Partial<BeerStyle>): BeerStyle =>
  ({ id: 1, name: 'American IPA', guideline_source_id: 1, ...over }) as BeerStyle

describe('the style cards', () => {
  const mountGrid = (styles: BeerStyle[]) =>
    mount(BeerStyleGrid, {
      props: { styles, sources: [], colorUnit: 'ebc', isSelected: () => false },
      global: { stubs: STUBS },
    })

  it('leave out the ranges a style has no value for', () => {
    const grid = mountGrid([
      style({ id: 1, abv_min: 5.5, abv_max: 7.5 }),
      style({ id: 2, name: 'Experimental Beer' }),
    ])
    const cards = grid.findAll('.cursor-pointer')
    expect(cards[0].text()).toContain('5.5-7.5% ABV')
    expect(cards[0].text()).not.toContain('IBU')
    expect(grid.text()).not.toContain('N/A')
    // A style with no ranges at all has no stats row.
    expect(cards[1].find('[data-testid="style-ranges"]').exists()).toBe(false)
  })

  it('wrap a long name and carry it as a tooltip', () => {
    const name = 'Contemporary American-Style Specialty Fruit Wheat Beer'
    const title = mountGrid([style({ name })]).get('h3, [class*="leading-tight"]')
    expect(title.attributes('title')).toBe(name)
    expect(title.classes()).not.toContain('truncate')
    expect(title.classes()).toContain('break-words')
  })

  it('hasStyleRange is true when either end is known, 0 included', () => {
    expect(hasStyleRange(null, undefined)).toBe(false)
    expect(hasStyleRange(0, null)).toBe(true)
    expect(hasStyleRange(undefined, 40)).toBe(true)
  })
})

describe('the refresh status', () => {
  const done: BeerStyleRefreshRun = {
    id: 3, status: 'success', finished_at: '2026-12-15T09:04:00Z', total_count: 168, updated_count: 168,
  }

  it('is a sentence, not a status pill', () => {
    const line = mount(BeerStyleRefreshStatus, {
      props: { run: done, summary: '168 updated · 168 styles in total' },
      global: { stubs: STUBS },
    })
    expect(line.text()).toMatch(/^Styles updated (15 Dec|Dec 15), 168 styles$/)
    expect(line.text()).not.toMatch(/\bsuccess\b/)
    expect(line.get('[data-testid="beer-style-refresh-status"]').attributes('title')).toContain('168 updated')
  })

  it('says a failure and a run in progress in words', () => {
    expect(beerStyleRefreshSentence({ id: 1, status: 'failed', error_message: 'BA page: 0 styles parsed' })).toBe(
      'Loading the styles failed: BA page: 0 styles parsed'
    )
    expect(beerStyleRefreshSentence({ id: 1, status: 'running' })).toBe('Updating the styles…')
    expect(beerStyleRefreshSentence({ id: 1, status: 'success', total_count: 1 })).toBe('Styles updated, 1 style')
    expect(beerStyleRefreshSentence(null)).toBe('')
  })
})

describe('a viewer’s Beer Styles page', () => {
  let wrapper: VueWrapper<any> | null = null

  const serve = (role: string) => {
    const fetchMock = vi.fn(async (input: unknown) => {
      const url = String(input)
      let body: unknown = []
      if (url.includes('/auth/me')) body = { id: 1, username: 'u', role, is_active: true }
      else if (url.includes('/refresh-beer-styles/status')) body = null
      else if (url.includes('/styles')) body = [style({})]
      return {
        ok: true, status: 200, statusText: '',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => body, text: async () => JSON.stringify(body),
      }
    })
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  const statusCalls = (fetchMock: ReturnType<typeof serve>) =>
    fetchMock.mock.calls.filter(([url]) => String(url).includes('/refresh-beer-styles/status'))

  beforeEach(() => {
    clearCurrentUser()
    vi.stubGlobal('definePageMeta', () => {})
    vi.stubGlobal('useUserPreferences', useUserPreferences)
    vi.stubGlobal('useViewMode', useViewMode)
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.unstubAllGlobals()
  })

  const mountPage = async () => {
    wrapper = mount(BeerStylesPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
    await flushPromises()
    await flushPromises()
  }

  it('does not ask for the refresh status', async () => {
    const fetchMock = serve('viewer')
    await mountPage()
    expect(statusCalls(fetchMock)).toHaveLength(0)
  })

  it('still asks for a brewer', async () => {
    const fetchMock = serve('brewer')
    await mountPage()
    expect(statusCalls(fetchMock)).toHaveLength(1)
  })
})
