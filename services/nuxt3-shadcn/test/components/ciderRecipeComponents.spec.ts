/**
 * The recipe page's components for a cider recipe, beside a beer one
 * (docs/beverage-types.md): what the action bar, the heading, Brew
 * Parameters and Vital Statistics leave out for a cider, and that the style
 * picker and the style matcher ask for styles of the recipe's own drink.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'

import StyleMatchCard from '@/components/recipe/StyleMatchCard.vue'
import StylePicker from '@/components/recipe/StylePicker.vue'
import RecipeDetailActionBar from '@/components/recipe/detail/RecipeDetailActionBar.vue'
import RecipeDetailHeading from '@/components/recipe/detail/RecipeDetailHeading.vue'
import RecipeDetailParametersCard from '@/components/recipe/detail/RecipeDetailParametersCard.vue'
import RecipeDetailVitalsCard from '@/components/recipe/detail/RecipeDetailVitalsCard.vue'
import { recipeEditFormFrom } from '@/composables/recipeDetail'
import type { Recipe } from '@/types/recipe'
import { specGlobals } from '../utils/specGlobals'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  BeerGlass: { template: '<i class="glass" />' },
  OwnerBadge: true,
  OwnerReassign: true,
  RecipeStylePicker: {
    props: ['modelValue', 'id', 'selectClass', 'beverageType'],
    template: '<input class="style-picker" :data-beverage="beverageType" />',
  },
  DropdownMenu: slot,
  DropdownMenuTrigger: slot,
  DropdownMenuContent: slot,
  DropdownMenuLabel: slot,
  DropdownMenuSeparator: true,
  DropdownMenuItem: {
    inheritAttrs: false,
    props: ['disabled'],
    template: '<button class="menu-item" :disabled="disabled" v-bind="$attrs"><slot /></button>',
  },
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}

const CIDER = {
  id: '42',
  name: 'Dry House Cider',
  beverage_type: 'cider',
  type: null,
  style: { id: 243, name: 'Common Cider' },
  style_id: 243,
  batch_size: 20,
  est_og: 1.047,
  est_fg: 1.0,
  est_abv: 6.17,
} as unknown as Recipe

const BEER = {
  id: '7',
  name: 'Citrus IPA',
  beverage_type: 'beer',
  type: 'All Grain',
  batch_size: 21.5,
  boil_time: 60,
  efficiency: 72,
  og: 1.062,
  est_fg: 1.012,
  ibu: 58.4,
  est_color: 9,
} as unknown as Recipe

describe('the action bar', () => {
  const mountBar = (brewBlockedHint?: string) =>
    mount(RecipeDetailActionBar, {
      props: { isEditMode: false, isSnapshot: false, canWrite: true, brewBlockedHint },
      global: { stubs },
    })

  it('disables Start Batch and says why when the recipe cannot be brewed yet', async () => {
    // No type is blocked today; the bar still honours a hint when given one.
    const wrapper = mountBar('Brewing this drink is not in the app yet.')
    const blocked = wrapper.find('[data-testid="start-batch-blocked"]')
    expect(blocked.attributes('disabled')).toBeDefined()
    expect(blocked.text()).toContain('Start Batch')
    expect(blocked.text()).toContain('not in the app yet')
    expect(wrapper.find('[data-testid="start-batch-action"]').exists()).toBe(false)
    await blocked.trigger('click')
    expect(wrapper.emitted('start-batch')).toBeUndefined()
    // The rest of the menu is what it was.
    for (const id of ['clone-recipe-action', 'scale-recipe-action', 'delete-recipe-action']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(true)
    }
  })

  it('starts a batch as before without a hint', async () => {
    for (const hint of [undefined, '']) {
      const wrapper = mountBar(hint)
      expect(wrapper.find('[data-testid="start-batch-blocked"]').exists()).toBe(false)
      await wrapper.find('[data-testid="start-batch-action"]').trigger('click')
      expect(wrapper.emitted('start-batch')).toHaveLength(1)
    }
  })
})

describe('the heading', () => {
  const mountHeading = (recipe: Recipe, isEditMode = false) =>
    mount(RecipeDetailHeading, {
      props: {
        recipe,
        isEditMode,
        isSnapshot: false,
        isAdmin: false,
        form: reactive(recipeEditFormFrom(recipe)),
        styleId: '',
        assignOwner: async () => {},
      },
      global: { stubs },
    })

  it('badges a cider as one, and has no brewing method for it', () => {
    const view = mountHeading(CIDER)
    expect(view.find('[data-testid="beverage-type-badge-cider"]').text()).toBe('Cider')
    expect(view.text()).not.toContain('All Grain')

    const edit = mountHeading(CIDER, true)
    expect(edit.find('#recipe-type').exists()).toBe(false)
    expect(edit.findAll('.option')).toHaveLength(0)
    expect(edit.find('.style-picker').attributes('data-beverage')).toBe('cider')
  })

  it('leaves a beer heading as it was: the method, and no beverage badge', () => {
    const view = mountHeading(BEER)
    expect(view.find('[data-testid^="beverage-type-badge"]').exists()).toBe(false)
    expect(view.text()).toContain('All Grain')

    const edit = mountHeading(BEER, true)
    expect(edit.findAll('.option').map((o) => o.attributes('data-value'))).toContain('All Grain')
    expect(edit.find('.style-picker').attributes('data-beverage')).toBe('beer')
    // A recipe from before the column existed is a beer.
    const old = mountHeading({ ...BEER, beverage_type: undefined } as unknown as Recipe)
    expect(old.find('[data-testid^="beverage-type-badge"]').exists()).toBe(false)
    expect(old.text()).toContain('All Grain')
  })
})

describe('Brew Parameters', () => {
  const mountCard = (recipe: Recipe, isEditMode = false) =>
    mount(RecipeDetailParametersCard, {
      props: { recipe, isEditMode, form: reactive(recipeEditFormFrom(recipe)) },
      global: { stubs },
    })

  it('is batch size and gravities for a cider', () => {
    const text = mountCard(CIDER).text().replace(/\s+/g, ' ')
    expect(text).toContain('Batch Size20 L')
    expect(text).toContain('OG (est.)1.047')
    expect(text).toContain('FG (est.)1.000')
    for (const beerOnly of ['Boil Time', 'Efficiency', 'Color']) expect(text, beerOnly).not.toContain(beerOnly)
  })

  it('edits a cider without a boil time or an efficiency, and suggests a dry FG', () => {
    const edit = mountCard({ ...CIDER, est_fg: null } as unknown as Recipe, true)
    expect(edit.text()).not.toContain('Boil Time')
    expect(edit.text()).not.toContain('Efficiency')
    expect(edit.find('[data-testid="recipe-edit-og"]').exists()).toBe(true)
    expect(edit.find('[data-testid="recipe-edit-fg"]').attributes('placeholder')).toBe('1.000')
  })

  it('keeps every box for a beer', () => {
    const text = mountCard(BEER).text().replace(/\s+/g, ' ')
    for (const label of ['Batch Size', 'Boil Time60 min', 'Efficiency72 %', 'Color']) expect(text).toContain(label)
    const edit = mountCard({ ...BEER, est_fg: null } as unknown as Recipe, true)
    expect(edit.text()).toContain('Boil Time')
    expect(edit.text()).toContain('Efficiency')
    expect(edit.find('[data-testid="recipe-edit-fg"]').attributes('placeholder')).toBe('1.010')
  })
})

describe('Vital Statistics', () => {
  const mountCard = (recipe: Recipe) =>
    mount(RecipeDetailVitalsCard, { props: { recipe }, global: { stubs } })

  it('is OG, FG and ABV for a cider', () => {
    const wrapper = mountCard(CIDER)
    expect(wrapper.find('[data-testid="vital-og"]').text()).toContain('1.047')
    expect(wrapper.find('[data-testid="vital-fg"]').text()).toContain('1.000')
    expect(wrapper.find('[data-testid="vital-abv"]').text()).toContain('6.2')
    for (const id of ['vital-ibu', 'vital-colour', 'vital-glass']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists(), id).toBe(false)
    }
    expect(wrapper.find('.glass').exists()).toBe(false)
    expect(wrapper.find('.grid').classes()).not.toContain('lg:grid-cols-6')
  })

  it('keeps the six tiles of a beer', () => {
    const wrapper = mountCard(BEER)
    for (const id of ['vital-og', 'vital-fg', 'vital-abv', 'vital-ibu', 'vital-colour']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists(), id).toBe(true)
    }
    expect(wrapper.find('.glass').exists()).toBe(true)
    expect(wrapper.find('.grid').classes()).toContain('lg:grid-cols-6')
  })
})

describe('styles of the recipe\'s own drink', () => {
  let asked: string[]

  beforeEach(() => {
    asked = []
    specGlobals.useApiConfig = () => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => p,
      buildUrl: (p: string) => `/api${p}`,
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown) => {
        const url = String(input)
        asked.push(url)
        const styles = url.includes('beverage_type=cider')
          ? [{ id: 243, name: 'Common Cider', beverage_type: 'cider' }]
          : [{ id: 1, name: 'American IPA', style_code: '21A', beverage_type: 'beer' }]
        return {
          ok: true,
          status: 200,
          statusText: 'OK',
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => (url.includes('match-detailed') ? [] : styles),
        } as unknown as Response
      })
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('the picker asks for the styles of the given type', async () => {
    const wrapper = mount(StylePicker, { props: { modelValue: '', beverageType: 'cider' } })
    await flushPromises()
    expect(asked).toEqual(['/api/beer-styles?beverage_type=cider&limit=1000'])
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['No style', 'Common Cider'])
  })

  it('the picker asks for every style when no type is given, as before', async () => {
    const wrapper = mount(StylePicker, { props: { modelValue: '' } })
    await flushPromises()
    expect(asked).toEqual(['/api/beer-styles?limit=1000'])
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['No style', '21A - American IPA'])
  })

  it('the picker follows a change of type and drops the style chosen for the other one', async () => {
    const wrapper = mount(StylePicker, { props: { modelValue: '1', beverageType: 'beer' } })
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()

    await wrapper.setProps({ beverageType: 'cider' })
    await flushPromises()
    expect(asked).toEqual([
      '/api/beer-styles?beverage_type=beer&limit=1000',
      '/api/beer-styles?beverage_type=cider&limit=1000',
    ])
    expect(wrapper.emitted('update:modelValue')).toEqual([['']])
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['No style', 'Common Cider'])
  })

  it('the matcher asks for matches among styles of the recipe\'s type', async () => {
    const wrapper = mount(StyleMatchCard, {
      props: { recipeOg: 1.047, recipeFg: 1.0, recipeAbv: 6.2, beverageType: 'cider', canWrite: true },
      global: { stubs },
    })
    await flushPromises()
    await flushPromises()
    expect(wrapper.text()).toContain('recognized cider styles')
    const match = asked.find((url) => url.includes('match-detailed'))!
    const params = new URLSearchParams(match.split('?')[1])
    expect(params.get('beverage_type')).toBe('cider')
    expect(params.get('og')).toBe('1.047')
    expect(params.has('ibu')).toBe(false)
    expect(params.has('ebc')).toBe(false)
  })

  it('the matcher sends no type when it is given none, as before', async () => {
    const wrapper = mount(StyleMatchCard, {
      props: { recipeOg: 1.05, recipeIbu: 30, canWrite: true },
      global: { stubs },
    })
    await flushPromises()
    await flushPromises()
    expect(wrapper.text()).toContain('recognized beer styles')
    const match = asked.find((url) => url.includes('match-detailed'))!
    expect(new URLSearchParams(match.split('?')[1]).has('beverage_type')).toBe(false)
  })
})
