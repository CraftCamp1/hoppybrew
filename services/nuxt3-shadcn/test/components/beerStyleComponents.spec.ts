/**
 * The beer-style list's components with logic of their own (#66), split out
 * of pages/beer-styles/index.vue: the filter card, the grid and the table.
 * What each shows from its props, and which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BeerStyleGrid from '@/components/beer-styles/BeerStyleGrid.vue'
import BeerStyleTable from '@/components/beer-styles/BeerStyleTable.vue'
import BeerStylesFilters from '@/components/beer-styles/BeerStylesFilters.vue'

const STYLES = [
  { id: 1, name: 'American IPA', style_code: '21A', subcategory: 'IPA', guideline_source_id: 1, abv_min: 5.5, abv_max: 7.5, ibu_min: 40, ibu_max: 70, color_min_srm: 6, color_max_srm: 14 },
  { id: 2, name: 'Hazy IPA', style_code: 'None', guideline_source_id: 2, color_min_ebc: 8 },
]
const SOURCES = [{ id: 1, name: 'BJCP 2021', abbreviation: 'BJCP' }, { id: 2, name: 'Brewers Association', abbreviation: 'BA' }]
const stubs = { Icon: true, BeerGlass: true }

describe('BeerStylesFilters', () => {
  const mountFilters = (models: Record<string, unknown> = {}) =>
    mount(BeerStylesFilters, {
      props: {
        sources: SOURCES,
        categories: ['IPA'],
        search: '',
        source: 'all',
        category: 'all',
        sortBy: 'name',
        viewMode: 'grid',
        ...models,
      } as any,
      global: { stubs },
    })
  const clearButton = (wrapper: any) => wrapper.findAll('button').find((b: any) => b.text().includes('Clear'))

  it('offers Clear only while a filter is set', async () => {
    expect(clearButton(mountFilters())).toBeUndefined()
    const wrapper = mountFilters({ source: 2 })
    await clearButton(wrapper).trigger('click')
    expect(wrapper.emitted('clear')).toHaveLength(1)
    expect(clearButton(mountFilters({ search: 'ipa' }))).toBeDefined()
  })

  it('updates the search and the view by v-model', async () => {
    const wrapper = mountFilters()
    await wrapper.find('input[placeholder="Search styles..."]').setValue('ipa')
    expect(wrapper.emitted('update:search')).toEqual([['ipa']])
    const views = wrapper.findAll('div.flex.border.rounded-md button')
    expect(views[0].classes()).toContain('bg-muted')
    await views[1].trigger('click')
    expect(wrapper.emitted('update:viewMode')).toEqual([['table']])
  })
})

describe('BeerStyleGrid', () => {
  const mountGrid = (selected: number[] = []) =>
    mount(BeerStyleGrid, {
      props: { styles: STYLES, sources: SOURCES, colorUnit: 'srm', isSelected: (id: number) => selected.includes(id) },
      global: { stubs },
    })

  it('shows a card per style with its ranges, and hides the "None" code', () => {
    const wrapper = mountGrid([2])
    const text = wrapper.text()
    expect(text).toContain('5.5-7.5% ABV')
    expect(text).toContain('40-70 IBU')
    expect(text).toContain('6-14 SRM')
    expect(text).toContain('21A')
    expect(text).not.toContain('None')
    const cards = wrapper.findAll('div.grid > div')
    expect(cards[1].classes()).toContain('border-primary')
    expect(cards[0].classes()).not.toContain('border-primary')
  })

  it('opens a style, and filters by its source from the badge without opening it', async () => {
    const wrapper = mountGrid()
    await wrapper.findAll('div.grid > div')[0].trigger('click')
    expect(wrapper.emitted('open')).toEqual([[1]])
    await wrapper.find('[title="Filter by Brewers Association"]').trigger('click')
    expect(wrapper.emitted('filter-source')).toEqual([[2]])
    expect(wrapper.emitted('open')).toHaveLength(1)
  })
})

describe('BeerStyleTable', () => {
  const mountTable = (patch: Record<string, unknown> = {}) =>
    mount(BeerStyleTable, {
      props: {
        styles: STYLES,
        sources: SOURCES,
        colorUnit: 'ebc',
        sortBy: 'ibu',
        sortOrder: 'desc',
        selectAll: false,
        isSelected: () => false,
        ...patch,
      },
      global: { stubs },
    })

  it('sorts by a header click and marks the sorted column', async () => {
    const wrapper = mountTable()
    const heads = wrapper.findAll('th')
    expect(heads.map((h) => h.text().trim())).toEqual(['', 'Color', 'Style', 'Source', 'OG', 'FG', 'ABV', 'IBU', 'EBC'])
    expect(heads[7].find('icon-stub').attributes('name')).toBe('lucide:chevron-down')
    await heads[2].trigger('click')
    await heads[8].trigger('click')
    expect(wrapper.emitted('sort')).toEqual([['name'], ['color']])
  })

  it('selects a row without opening it, and selects all', async () => {
    const wrapper = mountTable()
    const boxes = wrapper.findAll('input[type="checkbox"]')
    await boxes[2].setValue(true)
    expect(wrapper.emitted('toggle')).toEqual([[2]])
    expect(wrapper.emitted('open')).toBeUndefined()
    await boxes[0].setValue(true)
    expect(wrapper.emitted('toggle-all')).toHaveLength(1)
    await wrapper.findAll('tbody tr')[0].trigger('click')
    expect(wrapper.emitted('open')).toEqual([[1]])
  })

  it('shows the colour range in the chosen unit and on the SRM scale', () => {
    const wrapper = mountTable()
    expect(wrapper.text()).toContain('12-28 EBC')
    const swatch = wrapper.find('tbody tr div[title="12-28 EBC"]')
    const [left, right] = swatch.findAll('div')
    expect((left.element as HTMLElement).style.width).toMatch(/^12\.82/)
    expect((right.element as HTMLElement).style.width).toMatch(/^66\.66/)
  })
})
