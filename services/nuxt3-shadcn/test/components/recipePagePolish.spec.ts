/**
 * Recipe page polish from a fresh-install test (2.1.1):
 *
 * - the ingredient blocks' orange "N unlinked" badge only when the install
 *   has stock to link to (`hasStock`), with a tooltip saying what it means;
 * - Style Match says "No styles loaded yet" when the styles table is
 *   empty, with a link to /beer-styles for a writer and text for a viewer;
 * - Recipe Overview hides an empty "Calculated" column and calls the
 *   brewhouse efficiency "Efficiency", not "Brew Yield".
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import FermentablesBlock from '@/components/recipe/FermentablesBlock.vue'
import HopsBlock from '@/components/recipe/HopsBlock.vue'
import MiscsBlock from '@/components/recipe/MiscsBlock.vue'
import RecipeBlock from '@/components/recipe/RecipeBlock.vue'
import StyleMatchCard from '@/components/recipe/StyleMatchCard.vue'
import YeastBlock from '@/components/recipe/YeastBlock.vue'
import type { Recipe } from '@/types/recipe'
import { specGlobals } from '../utils/specGlobals'

const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  IngredientLinkDialog: true,
  YeastPitchCalculator: true,
  RecipeIngredientRowActions: true,
}
const components = { Badge, Button }

describe('the "unlinked" badge', () => {
  const blocks = [
    ['fermentables', FermentablesBlock, { fermentables: [{ id: 1, name: 'Pale Malt', amount: 4 }] }],
    ['hops', HopsBlock, { hops: [{ id: 2, name: 'Citra', amount: 20 }] }],
    ['yeast', YeastBlock, { yeasts: [{ id: 3, name: 'US-05' }] }],
    ['miscs', MiscsBlock, { miscs: [{ id: 4, name: 'Irish Moss' }] }],
  ] as const

  it.each(blocks)('is hidden in %s when the install has no stock to link to', (kind, block, lines) => {
    const wrapper = mount(block as any, {
      props: { ...lines, showLinkingControls: true, hasStock: false },
      global: { stubs, components },
    })
    expect(wrapper.find(`[data-testid="unlinked-badge-${kind}"]`).exists()).toBe(false)
    expect(wrapper.text()).not.toContain('unlinked')
  })

  it.each(blocks)('shows in %s when there is stock, and says what it means', (kind, block, lines) => {
    const wrapper = mount(block as any, {
      props: { ...lines, showLinkingControls: true, hasStock: true },
      global: { stubs, components },
    })
    const badge = wrapper.find(`[data-testid="unlinked-badge-${kind}"]`)
    expect(badge.text()).toBe('1 unlinked')
    expect(badge.attributes('title')).toBe('Not linked to an inventory item')
  })
})

describe('Style Match with no styles loaded', () => {
  let stylesInTable: unknown[] = []

  beforeEach(() => {
    stylesInTable = []
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => {
        const withSlash = p.startsWith('/') ? p : `/${p}`
        return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
      },
    }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown) => {
        const url = String(input)
        const body = url.includes('match-detailed') ? [] : stylesInTable
        return { ok: true, status: 200, statusText: 'OK', json: async () => body } as unknown as Response
      })
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  const mountCard = async (canWrite: boolean) => {
    const wrapper = mount(StyleMatchCard, {
      props: { recipeOg: 1.05, recipeAbv: 5, recipeIbu: 30, canWrite },
      global: { stubs },
    })
    await flushPromises()
    await flushPromises()
    return wrapper
  }

  it('says so, and links a writer to the Styles page', async () => {
    const wrapper = await mountCard(true)
    const empty = wrapper.find('[data-testid="style-match-no-styles"]')
    expect(empty.text()).toContain('No styles loaded yet.')
    expect(empty.text()).toContain('Load them on the Styles page')
    expect(empty.find('a').attributes('href')).toBe('/beer-styles')
    expect(wrapper.text()).not.toContain('No matching styles found')
  })

  it('gives a viewer the text only', async () => {
    const wrapper = await mountCard(false)
    const empty = wrapper.find('[data-testid="style-match-no-styles"]')
    expect(empty.text()).toBe('No styles loaded yet.')
    expect(empty.find('a').exists()).toBe(false)
  })

  it('still says "No matching styles found" when there are styles but no match', async () => {
    stylesInTable = [{ id: 1, name: 'American IPA' }]
    const wrapper = await mountCard(true)
    expect(wrapper.find('[data-testid="style-match-no-styles"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('No matching styles found')
  })
})

describe('Recipe Overview', () => {
  const EMPTY = { id: '1', name: 'New', type: 'All Grain', batch_size: 20, boil_time: 60, version: 1 } as Recipe

  it('has no "Calculated" heading while there is nothing calculated', () => {
    const wrapper = mount(RecipeBlock, { props: { recipe: EMPTY }, global: { stubs } })
    expect(wrapper.find('[data-testid="recipe-overview-calculated"]').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/calculated/i)
  })

  it('shows it once there is a figure under it', () => {
    const wrapper = mount(RecipeBlock, {
      props: { recipe: { ...EMPTY, est_abv: 5.2 } as Recipe },
      global: { stubs },
    })
    const column = wrapper.find('[data-testid="recipe-overview-calculated"]')
    expect(column.text()).toContain('Calculated')
    expect(column.text().replace(/\s+/g, ' ')).toContain('ABV:5.2%')
  })

  it('calls the efficiency "Efficiency", not "Brew Yield"', () => {
    const wrapper = mount(RecipeBlock, {
      props: { recipe: { ...EMPTY, efficiency: 72 } as Recipe },
      global: { stubs },
    })
    const text = wrapper.text().replace(/\s+/g, ' ')
    expect(text).toContain('Efficiency:72%')
    expect(text).not.toContain('Brew Yield')
  })
})
