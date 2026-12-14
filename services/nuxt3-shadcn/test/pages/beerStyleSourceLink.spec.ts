/**
 * The beer style detail page says where the style is written down (#438).
 *
 * The page has had a "Source" link since #45, but `source_url` was NULL on
 * every one of the 390 styles because the import dropped it, and the link read
 * as a bare "Source" with no indication of where it went. The refresh fills
 * the column in; this covers the render side:
 *
 * - a style with a link shows "Source: <guideline> Beer Style Guidelines";
 * - a style without one shows nothing at all, rather than a dead link;
 * - the string "None", which an older import wrote into `style_code` for every
 *   Brewers Association style, is not printed as if it were a style code.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import BeerStyleDetail from '@/pages/beer-styles/[id].vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.definePageMeta = (): void => undefined
specGlobals.useHead = (): void => undefined

const STYLE = {
  id: 330,
  name: 'New Zealand-Style India Pale Ale',
  guideline_source_id: 8,
  style_code: null as string | null,
  subcategory: 'Ale',
  source_url:
    'https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/#936',
  fact_check_status: 'draft',
  description: 'Origin: Other Origin Ale Styles\n\nColor: Straw to gold',
  appearance: 'Color: Straw to gold',
  aroma: 'Malt aroma and flavor: Low to medium',
  flavor: 'Bitterness: Medium-high to very high',
  mouthfeel: 'Medium-low to medium with a dry finish',
  comments: 'Diacetyl and DMS should not be present.',
  abv_min: 6.3,
  abv_max: 7.5,
  ibu_min: 50,
  ibu_max: 70,
  color_min_srm: 3,
  color_max_srm: 8,
}

const SOURCES = [
  { id: 8, name: 'Brewers Association 2026', abbreviation: 'BA', year: 2026 },
]

const recorded: { url: string; method: string; body: any }[] = []

function installFetch(style: Record<string, unknown>) {
  recorded.length = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      const method = (init.method || 'GET').toUpperCase()
      recorded.push({
        url,
        method,
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      if (url.includes('/style-guideline-sources')) {
        return { ok: true, status: 200, json: async () => SOURCES } as unknown as Response
      }
      if (method === 'PATCH') {
        // The endpoint answers with the whole updated style, where the status
        // it was sent has landed in fact_check_status.
        const sent = init.body ? JSON.parse(String(init.body)) : {}
        return {
          ok: true,
          status: 200,
          json: async () => ({ ...style, fact_check_status: sent.status }),
        } as unknown as Response
      }
      return { ok: true, status: 200, json: async () => style } as unknown as Response
    })
  )
}

const STUBS = ['Icon', 'BeerGlass', 'NuxtLink'].reduce<Record<string, any>>(
  (acc, name) => {
    acc[name] = { name, template: '<div />' }
    return acc
  },
  {}
)

let wrapper: VueWrapper | null = null

async function mountDetail(style: Record<string, unknown> = STYLE) {
  installFetch(style)
  vi.stubGlobal('useRoute', () => ({
    path: '/beer-styles/330',
    params: { id: '330' },
    query: {},
    fullPath: '/beer-styles/330',
  }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn() }))
  wrapper = mount(BeerStyleDetail, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the source link', () => {
  it('names the guideline it links to', async () => {
    const page = await mountDetail()
    const link = page.find('[data-testid="style-source-link"]')

    expect(link.exists()).toBe(true)
    expect(link.text()).toContain(
      'Source: Brewers Association 2026 Beer Style Guidelines'
    )
    expect(link.attributes('href')).toBe(STYLE.source_url)
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toContain('noopener')
  })

  it('says nothing when the style has no link, rather than offering a dead one', async () => {
    const page = await mountDetail({ ...STYLE, source_url: null })

    expect(page.find('[data-testid="style-source-link"]').exists()).toBe(false)
    expect(page.text()).not.toContain('Source:')
  })

  it('falls back to the host when the guideline source is unknown', async () => {
    const page = await mountDetail({ ...STYLE, guideline_source_id: 99 })
    const link = page.find('[data-testid="style-source-link"]')

    expect(link.text()).toContain('Source: brewersassociation.org')
  })
})

describe('the style code', () => {
  it('shows a real code', async () => {
    const page = await mountDetail({ ...STYLE, style_code: '21B' })
    expect(page.text()).toContain('21B')
  })

  it('does not print the string "None" that an older import left behind', async () => {
    const page = await mountDetail({ ...STYLE, style_code: 'None' })
    expect(page.text()).not.toContain('None')
  })
})

describe('the text sections', () => {
  it('shows every section the refresh fills in', async () => {
    const page = await mountDetail()
    const text = page.text()

    for (const heading of ['Appearance', 'Aroma', 'Flavor', 'Mouthfeel', 'Comments']) {
      expect(text).toContain(heading)
    }
    expect(text).toContain('Medium-low to medium with a dry finish')
    // Description is held back while the other sections have something to say.
    expect(text).not.toContain('Origin: Other Origin Ale Styles')
    expect(text).not.toContain('No detailed description available')
  })

  it('shows the description when there is nothing else', async () => {
    const page = await mountDetail({
      ...STYLE,
      appearance: null,
      aroma: null,
      flavor: null,
      mouthfeel: null,
      comments: null,
    })

    expect(page.text()).toContain('Origin: Other Origin Ale Styles')
    expect(page.text()).not.toContain('No detailed description available')
  })
})

describe('the vital statistics', () => {
  it('reads a range as a range and an open-ended one as a floor', async () => {
    const page = await mountDetail({
      ...STYLE,
      // A stout the guideline describes as "40+ SRM": a minimum and no maximum.
      color_min_srm: 40,
      color_max_srm: null,
      ibu_min: 30,
      ibu_max: 40,
    })
    const text = page.text()

    expect(text).toContain('30-40')
    expect(text).toContain('40+')
  })

  it('says N/A for a figure the guideline does not give, never 0', async () => {
    const page = await mountDetail({
      ...STYLE,
      og_min: null,
      og_max: null,
      color_min_srm: null,
      color_max_srm: null,
    })
    const text = page.text()

    expect(text).toContain('N/A')
    expect(text).not.toMatch(/\bOG\s*0\b/)
    expect(text).not.toContain('0-0')
  })
})

describe('the fact-check controls', () => {
  it('marks a style verified and keeps the answer', async () => {
    const page = await mountDetail()

    const verify = page
      .findAll('button')
      .find((b) => b.text().includes('Mark verified'))
    expect(verify).toBeTruthy()
    await verify!.trigger('click')
    await flushPromises()

    const patch = recorded.find((r) => r.method === 'PATCH')
    expect(patch).toBeTruthy()
    expect(patch!.url).toContain('/beer-styles/330/fact-check')
    expect(patch!.body).toEqual({ status: 'verified' })
    // The page keeps the answer: "Reset" only appears once a style is no
    // longer a draft.
    const reset = page.findAll('button').find((b) => b.text().includes('Reset'))
    expect(reset).toBeTruthy()
  })

  it('disputes a style', async () => {
    const page = await mountDetail()

    const dispute = page.findAll('button').find((b) => b.text().includes('Dispute'))
    await dispute!.trigger('click')
    await flushPromises()

    expect(recorded.find((r) => r.method === 'PATCH')!.body).toEqual({
      status: 'disputed',
    })
  })
})

describe('when the style cannot be loaded', () => {
  it('says so instead of rendering an empty page', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response)
    )
    vi.stubGlobal('useRoute', () => ({
      path: '/beer-styles/999',
      params: { id: '999' },
      query: {},
      fullPath: '/beer-styles/999',
    }))
    vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn() }))
    wrapper = mount(BeerStyleDetail, { global: { stubs: STUBS } })
    await flushPromises()

    expect(wrapper.text()).toContain('Style not found')
  })
})

describe('the colour preview', () => {
  it('spreads a wide colour range across five glasses', async () => {
    const page = await mountDetail({ ...STYLE, color_min_srm: 4, color_max_srm: 24 })
    const labels = page.findAll('span').map((s) => s.text()).filter((t) => t.startsWith('SRM '))

    expect(labels).toEqual(['SRM 4', 'SRM 9', 'SRM 14', 'SRM 19', 'SRM 24'])
  })

  it('shows one glass when the range is narrow', async () => {
    const page = await mountDetail({ ...STYLE, color_min_srm: 3, color_max_srm: 4 })
    const labels = page.findAll('span').map((s) => s.text()).filter((t) => t.startsWith('SRM '))

    expect(labels).toEqual(['SRM 4'])
  })

  it('falls back to EBC when a style has no SRM', async () => {
    // Several guideline rows give EBC only; the glasses are drawn in SRM.
    const page = await mountDetail({
      ...STYLE,
      color_min_srm: null,
      color_max_srm: null,
      color_min_ebc: 10,
      color_max_ebc: 40,
    })
    const labels = page.findAll('span').map((s) => s.text()).filter((t) => t.startsWith('SRM '))

    // 10 EBC -> 5.076 SRM, 40 EBC -> 20.30 SRM (EBC / 1.97, lib/colour.ts),
    // rounded across five glasses. The fourth glass is 16.50, which was 16.51
    // and so "SRM 17" while this page multiplied by 0.508 instead (#427).
    expect(labels).toEqual(['SRM 5', 'SRM 9', 'SRM 13', 'SRM 16', 'SRM 20'])
  })

  it('says the colour is unknown rather than showing a pale glass', async () => {
    const page = await mountDetail({
      ...STYLE,
      color_min_srm: null,
      color_max_srm: null,
      color_min_ebc: null,
      color_max_ebc: null,
    })

    expect(page.text()).toContain('Color N/A')
  })
})

// Release phase 4 (M1): source_url comes from the style scrapers and imports.
describe('a source address that is not a web address', () => {
  it.each(['javascript:alert(1)', 'data:text/html,<script>alert(1)</script>'])(
    'shows no link for %s',
    async (url) => {
      const page = await mountDetail({ ...STYLE, source_url: url })

      expect(page.find('[data-testid="style-source-link"]').exists()).toBe(false)
      expect(page.html()).not.toContain(url)
    },
  )
})
