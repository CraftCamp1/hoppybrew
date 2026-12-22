/**
 * Cider and perry styles on the Styles page and wherever a style is compared.
 *
 * The BJCP 2025 cider styles come as numbers and a link: OG, FG and ABV, no
 * IBU, no colour and no text. What this holds:
 *
 * - the list has the recipe and batch lists' All / Beer / Cider filter and
 *   type badge, under the same rule (only while it holds both);
 * - a cider style never shows an IBU or a colour, as empty, as 0 or as a grey
 *   glass: on the card, in the table, on its own page, in the recipe's style
 *   comparison and in the batch's style picker;
 * - a style with no text says where the description is, and links to it.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'

import BeerStyleGrid from '@/components/beer-styles/BeerStyleGrid.vue'
import BeerStyleRefreshStatus from '@/components/beer-styles/BeerStyleRefreshStatus.vue'
import BeerStyleTable from '@/components/beer-styles/BeerStyleTable.vue'
import BeerStylesFilters from '@/components/beer-styles/BeerStylesFilters.vue'
import BeerStylesLoadPanel from '@/components/beer-styles/BeerStylesLoadPanel.vue'
import StylePickerDialog from '@/components/batch/planning/StylePickerDialog.vue'
import StyleMatchCard from '@/components/recipe/StyleMatchCard.vue'
import { styleSourceColor } from '@/composables/styleSource'
import { useBeerStyleBrowser } from '@/composables/useBeerStyleBrowser'
import BeerStyleDetail from '@/pages/beer-styles/[id].vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.definePageMeta = (): void => undefined
specGlobals.useHead = (): void => undefined

const IPA = {
  id: 1, name: 'American IPA', style_code: '21A', subcategory: 'IPA', guideline_source_id: 1,
  beverage_type: 'beer', abv_min: 5.5, abv_max: 7.5, ibu_min: 40, ibu_max: 70, color_min_srm: 6, color_max_srm: 14,
}
const COMMON_CIDER = {
  id: 2, name: 'Common Cider', style_code: 'C1A', subcategory: 'Traditional Cider', guideline_source_id: 3,
  beverage_type: 'cider', og_min: 1.045, og_max: 1.065, fg_min: 0.995, fg_max: 1.02, abv_min: 4.5, abv_max: 8,
  source_url: 'https://www.bjcp.org/style/2025/C1/C1A/common-cider/', fact_check_status: 'draft',
}
const COMMON_PERRY = {
  id: 3, name: 'Common Perry', style_code: 'C4A', subcategory: 'Perry', guideline_source_id: 3,
  beverage_type: 'cider', og_min: 1.05, og_max: 1.06, fg_min: 1, fg_max: 1.02, abv_min: 5, abv_max: 8,
  source_url: 'https://www.bjcp.org/style/2025/C4/C4A/common-perry/', fact_check_status: 'draft',
}
const SOURCES = [
  { id: 1, name: 'BJCP 2021', abbreviation: 'BJCP', year: 2021 },
  { id: 3, name: 'BJCP Cider 2025', abbreviation: 'BJCP Cider', year: 2025 },
]
const stubs = { Icon: true, BeerGlass: true }

let wrappers: VueWrapper[] = []
const keep = <T extends VueWrapper>(wrapper: T): T => {
  wrappers.push(wrapper)
  return wrapper
}

beforeEach(() => {
  localStorage.clear()
  // jsdom has no scrollIntoView; the style picker calls it on the highlighted row.
  Element.prototype.scrollIntoView = vi.fn()
})

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount()
  wrappers = []
  vi.unstubAllGlobals()
})

describe('the list’s beverage filter', () => {
  const browse = async (styles: unknown[]) => {
    specGlobals.fetch = vi.fn(async () => ({ ok: true, status: 200, statusText: '', json: async () => styles }))
    let browser!: ReturnType<typeof useBeerStyleBrowser>
    keep(mount(defineComponent({ setup() { browser = useBeerStyleBrowser(); return () => h('div') } })))
    await browser.fetchBeerStyles()
    browser.clearFilters()
    return browser
  }

  it('is hidden while every style is a beer style', async () => {
    const b = await browse([IPA, { ...IPA, id: 9, name: 'From before the column', beverage_type: undefined }])

    expect(b.showBeverage.value).toBe(false)
    expect(b.selectedBeverage.value).toBe('all')
    expect(b.filteredStyles.value).toHaveLength(2)
  })

  it('shows with both, narrows the list and its categories, and is remembered', async () => {
    const b = await browse([IPA, COMMON_CIDER, COMMON_PERRY])

    expect(b.showBeverage.value).toBe(true)
    expect(b.beverageOptions.value).toEqual([
      { value: 'beer', label: 'Beer' },
      { value: 'cider', label: 'Cider' },
    ])
    expect(b.filteredStyles.value.map((s) => s.name)).toEqual(['American IPA', 'Common Cider', 'Common Perry'])
    expect(b.uniqueCategories.value).toEqual(['IPA', 'Perry', 'Traditional Cider'])

    b.selectedBeverage.value = 'cider'
    await nextTick()
    // Perry is a cider style here: one filter entry for both.
    expect(b.filteredStyles.value.map((s) => s.name)).toEqual(['Common Cider', 'Common Perry'])
    expect(b.uniqueCategories.value).toEqual(['Perry', 'Traditional Cider'])
    expect(localStorage.getItem('hoppybrew_viewmode_beer-styles-beverage-type')).toBe('cider')

    b.selectedBeverage.value = 'beer'
    expect(b.filteredStyles.value.map((s) => s.name)).toEqual(['American IPA'])

    b.clearFilters()
    expect(b.selectedBeverage.value).toBe('all')
    expect(b.filteredStyles.value).toHaveLength(3)
  })

  it('is the same select as on the recipe and batch lists, shown only when asked', async () => {
    const mountFilters = (patch: Record<string, unknown> = {}) =>
      keep(mount(BeerStylesFilters, {
        props: {
          sources: SOURCES, categories: ['IPA'], search: '', source: 'all', category: 'all', sortBy: 'name', viewMode: 'grid',
          ...patch,
        } as any,
        global: { stubs },
      }))
    const clear = (wrapper: VueWrapper) => wrapper.findAll('button').find((b) => b.text().includes('Clear'))

    expect(mountFilters().find('[data-testid="beverage-type-filter"]').exists()).toBe(false)

    const options = [{ value: 'beer', label: 'Beer' }, { value: 'cider', label: 'Cider' }]
    const shown = mountFilters({ showBeverage: true, beverageOptions: options, beverage: 'cider' })
    expect(shown.find('[data-testid="beverage-type-filter"]').attributes('aria-label')).toBe('Beverage')
    // A chosen drink is a filter that Clear takes away.
    expect(clear(shown)).toBeDefined()
    expect(clear(mountFilters({ showBeverage: true, beverageOptions: options }))).toBeUndefined()
  })
})

describe('a cider style in the list', () => {
  const grid = (showBeverage: boolean) =>
    keep(mount(BeerStyleGrid, {
      props: { styles: [IPA, COMMON_CIDER], sources: SOURCES, colorUnit: 'srm', isSelected: () => false, showBeverage },
      global: { stubs },
    }))
  const table = (showBeverage: boolean) =>
    keep(mount(BeerStyleTable, {
      props: {
        styles: [IPA, COMMON_CIDER], sources: SOURCES, colorUnit: 'ebc', sortBy: 'name', sortOrder: 'asc',
        selectAll: false, isSelected: () => false, showBeverage,
      },
      global: { stubs },
    }))

  it('has a card with its ABV and its own icon, and no IBU, colour or glass', () => {
    const [beer, cider] = grid(true).findAll('div.grid > div')

    expect(beer.find('beer-glass-stub').exists()).toBe(true)
    expect(beer.text()).toContain('40-70 IBU')
    expect(beer.find('[data-testid="beverage-type-badge-beer"]').exists()).toBe(true)

    expect(cider.find('beer-glass-stub').exists()).toBe(false)
    expect(cider.find('[data-testid="style-beverage-icon"]').exists()).toBe(true)
    expect(cider.find('[data-testid="style-ranges"]').text()).toBe('4.5-8% ABV')
    expect(cider.text()).not.toMatch(/IBU|SRM|EBC|N\/A/)
    expect(cider.find('[data-testid="beverage-type-badge-cider"]').exists()).toBe(true)
    expect(cider.text()).toContain('BJCP Cider')
  })

  it('never shows figures a cider row happens to hold', () => {
    const stray = { ...COMMON_CIDER, ibu_min: 0, ibu_max: 0, color_min_srm: 0, color_max_srm: 0 }
    const wrapper = keep(mount(BeerStyleGrid, {
      props: { styles: [stray], sources: SOURCES, colorUnit: 'srm', isSelected: () => false },
      global: { stubs },
    }))

    expect(wrapper.find('[data-testid="style-ranges"]').text()).toBe('4.5-8% ABV')
  })

  it('has a table row with its gravities, and N/A where a beer has IBU and colour', () => {
    const rows = table(true).findAll('tbody tr')
    const cells = rows[1].findAll('td').map((cell) => cell.text().trim())

    expect(cells.slice(4)).toEqual(['1.045-1.065', '0.995-1.020', '4.5-8%', 'N/A', 'N/A'])
    expect(rows[1].find('[data-testid="style-no-ibu"]').exists()).toBe(true)
    expect(rows[1].find('[data-testid="style-no-colour"]').exists()).toBe(true)
    // No colour swatch: a style with no colour figures gets the whole scale.
    expect(rows[1].find('[data-testid="style-beverage-icon"]').attributes('title')).toBe('Cider')
    expect(rows[1].find('[style*="linear-gradient"]').exists()).toBe(false)
    expect(rows[0].find('[style*="linear-gradient"]').exists()).toBe(true)
    expect(rows[1].find('[data-testid="beverage-type-badge-cider"]').exists()).toBe(true)
  })

  it('carries no badge while the list holds one drink only', () => {
    expect(grid(false).find('[data-testid^="beverage-type-badge-"]').exists()).toBe(false)
    expect(table(false).find('[data-testid^="beverage-type-badge-"]').exists()).toBe(false)
  })

  it('has the BJCP colour on its source badge', () => {
    expect(styleSourceColor('BJCP Cider')).toBe(styleSourceColor('BJCP'))
    expect(styleSourceColor('BJCP Cider')).not.toBe(styleSourceColor('Somebody'))
  })
})

describe('a cider style’s own page', () => {
  const STUBS = ['Icon', 'BeerGlass', 'NuxtLink'].reduce<Record<string, any>>((acc, name) => {
    acc[name] = { name, template: '<div />' }
    return acc
  }, {})

  const mountDetail = async (style: Record<string, unknown>) => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown) => ({
        ok: true,
        status: 200,
        json: async () => (String(input).includes('/style-guideline-sources') ? SOURCES : style),
      }))
    )
    vi.stubGlobal('useRoute', () => ({ path: '/beer-styles/2', params: { id: '2' }, query: {}, fullPath: '/beer-styles/2' }))
    vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn() }))
    const page = keep(mount(BeerStyleDetail, { global: { stubs: STUBS } }))
    await flushPromises()
    await flushPromises()
    return page
  }

  it('shows OG, FG and ABV and nothing a cider has no figure for', async () => {
    const page = await mountDetail(COMMON_CIDER)
    const figures = page.find('[data-testid="style-vital-statistics"]')

    expect(figures.text()).toContain('1.045-1.065')
    expect(figures.text()).toContain('0.995-1.02')
    expect(figures.text()).toContain('4.5-8%')
    expect(figures.text()).not.toMatch(/IBU|SRM|EBC|N\/A/)
    expect(page.find('[data-testid="style-glasses"]').exists()).toBe(false)
    expect(page.text()).not.toMatch(/Color Range|Color data not available|Recommended glass/)
    expect(page.find('[data-testid="beverage-type-badge-cider"]').exists()).toBe(true)
    expect(page.text()).toContain('Back to Styles')
  })

  it('says where the description is, and links to the style on bjcp.org', async () => {
    const page = await mountDetail(COMMON_CIDER)
    const card = page.find('[data-testid="style-description-elsewhere"]')

    expect(card.text()).toContain('HoppyBrew holds the numbers of this style.')
    expect(card.text()).toContain('The full description is on bjcp.org.')
    const link = card.find('[data-testid="style-description-link"]')
    expect(link.text()).toContain('Read it on bjcp.org')
    expect(link.attributes('href')).toBe(COMMON_CIDER.source_url)
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toContain('noopener')
    expect(page.text()).not.toContain('No detailed description available')

    // The link under the title names the cider guideline, not a beer one.
    expect(page.find('[data-testid="style-source-link"]').text()).toContain('Source: BJCP Cider 2025 Style Guidelines')
  })

  it('keeps the old sentence for a style with no text and no link', async () => {
    const page = await mountDetail({ ...COMMON_CIDER, source_url: null })

    expect(page.find('[data-testid="style-description-elsewhere"]').exists()).toBe(false)
    expect(page.text()).toContain('No detailed description available for this style.')
  })

  it('leaves a beer style’s page as it was', async () => {
    const page = await mountDetail({ ...IPA, fact_check_status: 'draft', aroma: 'Hops.' })

    expect(page.find('[data-testid="style-vital-statistics"]').text()).toMatch(/IBU.*40-70/s)
    expect(page.find('[data-testid="style-vital-statistics"]').text()).toContain('SRM')
    expect(page.find('[data-testid="style-glasses"]').exists()).toBe(true)
    expect(page.text()).toContain('Recommended glass')
    expect(page.find('[data-testid^="beverage-type-badge-"]').exists()).toBe(false)
    expect(page.find('[data-testid="style-description-elsewhere"]').exists()).toBe(false)
  })
})

describe('a cider recipe compared with styles', () => {
  const MATCH = {
    style: { id: 2, name: 'Common Cider', style_code: 'C1A' },
    overall_match: 95.9, all_in_range: true, is_declared: false, coverage_score: 100, confidence_score: 87.5,
    rating: 'excellent', character: { recipe: [], style: [], delta: 0, reasons: [] },
    parameters: {
      og: { score: 95.2, in_range: true, deviation: 0 },
      fg: { score: 93.1, in_range: true, deviation: 0 },
      abv: { score: 99.4, in_range: true, deviation: 0 },
      ibu: { score: null, in_range: null, deviation: null },
      color: { score: null, in_range: null, deviation: null },
    },
  }
  let matches: unknown[] = []
  let stylesOf: Record<string, unknown[]> = {}
  let asked: string[] = []

  beforeEach(() => {
    matches = [MATCH, { ...MATCH, style: { id: 3, name: 'Common Perry', style_code: 'C4A' } }]
    stylesOf = {}
    asked = []
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown) => {
        const url = String(input)
        asked.push(url)
        const drink = /beverage_type=(\w+)/.exec(url)?.[1] ?? 'any'
        const body = url.includes('match-detailed') ? matches : (stylesOf[drink] ?? [])
        return { ok: true, status: 200, statusText: 'OK', json: async () => body } as unknown as Response
      })
    )
  })

  const card = async (props: Record<string, unknown>) => {
    const wrapper = keep(mount(StyleMatchCard, {
      props: { recipeOg: 1.05, recipeFg: 1.0, recipeAbv: 6.56, canWrite: true, ...props },
      global: { stubs: { Icon: true, NuxtLink: { template: '<a :href="to"><slot /></a>', props: ['to'] } } },
    }))
    await flushPromises()
    await flushPromises()
    return wrapper
  }
  const expand = async (wrapper: VueWrapper) => {
    const more = wrapper.findAll('button').find((b) => /Show|Compare/.test(b.text()))
    await more!.trigger('click')
    return wrapper.find('[data-testid="style-match-breakdown"]')
  }

  it('is broken down by OG, FG and ABV only', async () => {
    const breakdown = await expand(await card({ beverageType: 'cider' }))

    expect(breakdown.findAll('.font-medium').map((label) => label.text())).toEqual(['OG', 'FG', 'ABV'])
    expect(breakdown.text()).not.toMatch(/IBU|EBC|—/)
    expect(breakdown.attributes('style')).toContain('repeat(3')
  })

  it('keeps all five columns for a beer', async () => {
    const breakdown = await expand(await card({ beverageType: 'beer', recipeIbu: 30 }))

    expect(breakdown.findAll('.font-medium').map((label) => label.text())).toEqual(['OG', 'FG', 'ABV', 'IBU', 'EBC'])
    expect(breakdown.attributes('style')).toContain('repeat(5')
  })

  it('says when the install has styles but none for cider yet, and where to get them', async () => {
    matches = []
    stylesOf = { any: [IPA], cider: [] }
    const wrapper = await card({ beverageType: 'cider' })
    const hint = wrapper.find('[data-testid="style-match-no-styles-of-drink"]')

    expect(hint.text()).toContain('No cider styles loaded yet.')
    expect(hint.find('a').text()).toBe('Refresh the list on the Styles page to get them')
    expect(hint.find('a').attributes('href')).toBe('/beer-styles')
    expect(wrapper.text()).not.toContain('No matching styles found')
    expect(asked.some((url) => url.includes('/beer-styles?limit=1&beverage_type=cider'))).toBe(true)
  })

  it('still says "No matching styles found" when cider styles are there', async () => {
    matches = []
    stylesOf = { any: [IPA], cider: [COMMON_CIDER] }
    const wrapper = await card({ beverageType: 'cider' })

    expect(wrapper.find('[data-testid="style-match-no-styles-of-drink"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('No matching styles found')
  })

  it('asks a cider for its OG, FG and ABV, not for an IBU', async () => {
    const wrapper = await card({ beverageType: 'cider', recipeOg: undefined, recipeFg: undefined, recipeAbv: undefined })

    expect(wrapper.text()).toContain('Add recipe parameters (OG, FG, ABV) to see style matches')
  })
})

describe('the batch’s style picker for a cider', () => {
  const dialogStubs = {
    Icon: true,
    Dialog: { template: '<div><slot /></div>' },
    DialogContent: { template: '<div><slot /></div>' },
    DialogHeader: { template: '<div><slot /></div>' },
    DialogTitle: { template: '<h2><slot /></h2>' },
    DialogDescription: { template: '<p data-testid="description"><slot /></p>' },
    DialogFooter: { template: '<div><slot /></div>' },
  }
  const picker = (beverageType: string, style: Record<string, unknown>) =>
    keep(mount(StylePickerDialog, {
      props: {
        open: true, styles: [{ ...style, matchScore: 90 }], loading: false, guidelineSources: [], activeSourceIds: new Set<number>(),
        selectedStyle: { ...style, matchScore: 90 }, recipeStats: { abv: 6.5, ibu: 0, og: 1.05, fg: 1.0, color: 0 }, beverageType,
      } as any,
      global: { stubs: dialogStubs },
    }))

  it('is called "Select Style" and does not count a missing IBU against a cider style', () => {
    const wrapper = picker('cider', COMMON_CIDER)

    expect(wrapper.find('h2').text()).toBe('Select Style')
    expect(wrapper.find('[data-testid="description"]').text()).not.toContain('IBU')
    const row = wrapper.find('[data-testid="style-picker-list"] > div')
    expect(row.classes()).not.toContain('opacity-60')
    expect(row.text()).toContain('1.045–1.065 OG')
    expect(wrapper.text()).not.toContain('IBU')
    // Numbers and a link: say where the text is, not that there is none.
    expect(wrapper.find('[data-testid="style-picker-no-text"]').text()).toBe('The full description is on bjcp.org.')
  })

  it('still shows a beer its IBU, and marks a beer style without one incomplete', () => {
    const wrapper = picker('beer', { ...IPA, ibu_min: null, ibu_max: null })

    expect(wrapper.find('[data-testid="description"]').text()).toContain('IBU: 0')
    const row = wrapper.find('[data-testid="style-picker-list"] > div')
    expect(row.classes()).toContain('opacity-60')
    expect(row.text()).toContain('IBU')
    expect(wrapper.find('[data-testid="style-picker-no-text"]').text()).toBe('No descriptive text available for this style.')
  })
})

describe('loading the styles', () => {
  it('says that the cider styles come along, and need no internet', () => {
    const panel = keep(mount(BeerStylesLoadPanel, { props: { canLoad: true, inProgress: false, run: null }, global: { stubs } }))

    expect(panel.find('[data-testid="beer-styles-load-cider"]').text()).toContain('16 cider and perry styles')
    expect(panel.find('[data-testid="beer-styles-load-cider"]').text()).toContain('bjcp.org')
    expect(panel.find('[data-testid="beer-styles-load-cider"]').text()).toContain('no internet access')
  })

  it('offers "Try again" on a failed refresh to someone who may start one', async () => {
    const failed = { id: 4, status: 'failed' as const, error_message: 'Brewers Association 2026: Max retries exceeded' }
    const line = (canRetry: boolean, run: Record<string, unknown> = failed) =>
      keep(mount(BeerStyleRefreshStatus, { props: { run, summary: '', canRetry } as any, global: { stubs } }))

    const shown = line(true)
    expect(shown.text()).toContain('could not download the beer styles')
    await shown.find('[data-testid="beer-style-refresh-retry"]').trigger('click')
    expect(shown.emitted('retry')).toHaveLength(1)

    expect(line(false).find('[data-testid="beer-style-refresh-retry"]').exists()).toBe(false)
    expect(line(true, { id: 5, status: 'success' }).find('[data-testid="beer-style-refresh-retry"]').exists()).toBe(false)
  })
})
