/**
 * The guideline source badge on a beer style page has its source's colour
 * (#441).
 *
 * The detail page coloured the badge with a switch on "BJCP" / "BA" / "WBC"
 * but handed it the source's full name -- "Brewers Association 2026" -- so
 * nothing ever matched and every badge was grey, while the style list coloured
 * the same source correctly. Both pages now ask `composables/styleSource.ts`.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { styleSourceAbbr, styleSourceColor } from '@/composables/styleSource'
import BeerStyleDetail from '@/pages/beer-styles/[id].vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.definePageMeta = (): void => undefined
specGlobals.useHead = (): void => undefined

const STYLE = {
  id: 330,
  name: 'New Zealand-Style India Pale Ale',
  guideline_source_id: 8,
  style_code: null as string | null,
  source_url: null as string | null,
  fact_check_status: 'draft',
  description: 'Straw to gold.',
  abv_min: 6.3,
  abv_max: 7.5,
  ibu_min: 50,
  ibu_max: 70,
  color_min_srm: 3,
  color_max_srm: 8,
}

const STUBS = ['Icon', 'BeerGlass', 'NuxtLink'].reduce<Record<string, any>>(
  (acc, name) => {
    acc[name] = { name, template: '<div />' }
    return acc
  },
  {}
)

let wrapper: VueWrapper | null = null

async function mountDetail(sources: Array<Record<string, unknown>>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const url = typeof input === 'string' ? input : String(input)
      const body = url.includes('/style-guideline-sources') ? sources : STYLE
      return { ok: true, status: 200, json: async () => body } as unknown as Response
    })
  )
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

const badge = (page: VueWrapper) =>
  page.get('[data-testid="style-source-badge"]')

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the source badge on the style detail page', () => {
  it.each([
    ['Brewers Association 2026', 'BA', 'bg-amber-500'],
    ['BJCP 2021', 'BJCP', 'bg-blue-500'],
    ['World Beer Cup 2026', 'WBC', 'bg-purple-500'],
  ])('colours %s by its abbreviation %s', async (name, abbreviation, colour) => {
    const page = await mountDetail([{ id: 8, name, abbreviation, year: 2026 }])

    // The badge still reads the full name; only its colour comes from the
    // abbreviation.
    expect(badge(page).text()).toBe(name)
    expect(badge(page).classes()).toContain(colour)
    expect(badge(page).classes()).not.toContain('bg-gray-500')
  })

  it('falls back to the start of the name when no abbreviation is stored', async () => {
    const page = await mountDetail([
      { id: 8, name: 'BJCP 2021', abbreviation: null, year: 2021 },
    ])

    expect(badge(page).classes()).toContain('bg-blue-500')
  })

  it('stays grey for a source nobody has given a colour', async () => {
    const page = await mountDetail([
      { id: 8, name: 'House Styles', abbreviation: 'HS', year: 2026 },
    ])

    expect(badge(page).classes()).toContain('bg-gray-500')
  })
})

describe('styleSource helpers', () => {
  it('abbreviates the way the style list always has', () => {
    expect(styleSourceAbbr({ name: 'Brewers Association 2026', abbreviation: 'BA' })).toBe('BA')
    expect(styleSourceAbbr({ name: 'BJCP 2021', abbreviation: null })).toBe('BJCP')
    expect(styleSourceAbbr(undefined)).toBe('?')
  })

  it('matches the abbreviation whatever its case', () => {
    expect(styleSourceColor('ba')).toBe('bg-amber-500')
    expect(styleSourceColor('Bjcp')).toBe('bg-blue-500')
    expect(styleSourceColor('WBC')).toBe('bg-purple-500')
    expect(styleSourceColor('?')).toBe('bg-gray-500')
    expect(styleSourceColor(null)).toBe('bg-gray-500')
  })
})
