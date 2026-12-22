/**
 * The recipe page's components (#66), split out of
 * pages/recipes/[id]/index.vue: the action bar, the snapshot banner, the
 * delete dialog, the image with its dialog, the heading, Brew Parameters and
 * Vital Statistics. What each shows from its props, and which events it sends.
 */
import { mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { reactive } from 'vue'

import RecipeDetailActionBar from '@/components/recipe/detail/RecipeDetailActionBar.vue'
import RecipeDetailDeleteDialog from '@/components/recipe/detail/RecipeDetailDeleteDialog.vue'
import RecipeDetailHeading from '@/components/recipe/detail/RecipeDetailHeading.vue'
import RecipeDetailImage from '@/components/recipe/detail/RecipeDetailImage.vue'
import RecipeDetailParametersCard from '@/components/recipe/detail/RecipeDetailParametersCard.vue'
import RecipeDetailSnapshotBanner from '@/components/recipe/detail/RecipeDetailSnapshotBanner.vue'
import RecipeDetailVitalsCard from '@/components/recipe/detail/RecipeDetailVitalsCard.vue'
import { RECIPE_NO_COLOUR_HEX, recipeDetailSrmColor, recipeEditFormFrom } from '@/composables/recipeDetail'
import { useUserPreferences } from '@/composables/useUserPreferences'
import type { Recipe } from '@/types/recipe'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  BeerGlass: {
    props: ['srm', 'size', 'fillColor'],
    template: '<i class="glass" :data-srm="srm" :data-fill="fillColor" :data-size="size" />',
  },
  OwnerBadge: { props: ['owner'], template: '<span class="owner-badge">{{ owner?.full_name ?? "Unassigned" }}</span>' },
  OwnerReassign: {
    props: ['kind', 'ownerId', 'onAssign'],
    template: '<button class="owner-reassign" :data-kind="kind" :data-owner="ownerId" @click="onAssign(5)" />',
  },
  RecipeStylePicker: {
    props: ['modelValue', 'id', 'selectClass'],
    emits: ['update:modelValue'],
    template: '<input class="style-picker" :id="id" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  Dialog: slot,
  DialogTrigger: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  DropdownMenu: slot,
  DropdownMenuTrigger: slot,
  DropdownMenuContent: slot,
  DropdownMenuLabel: slot,
  DropdownMenuSeparator: true,
  DropdownMenuItem: { template: '<button class="menu-item" v-bind="$attrs"><slot /></button>' },
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}

const RECIPE = {
  id: '42',
  name: 'Citrus IPA',
  type: 'All Grain',
  style: { id: 3, name: 'American IPA' },
  style_id: 3,
  batch_size: 21.5,
  boil_size: 26,
  boil_time: 60,
  efficiency: 72,
  og: 1.062,
  est_fg: 1.012,
  abv: 6.6,
  est_abv: 5.9,
  ibu: 58.4,
  est_color: 9,
  notes: 'Dry hop on day 5',
  owner: { id: 2, username: 'bo', full_name: 'Bo Tester' },
  owner_id: 2,
} as unknown as Recipe

const buttonWith = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll('button').find((b) => b.text().trim() === text)!
const texts = (wrapper: VueWrapper, selector: string) => wrapper.findAll(selector).map((n) => n.text().trim())

describe('RecipeDetailActionBar', () => {
  const mountBar = (props: { isEditMode: boolean; isSnapshot: boolean; canWrite?: boolean }) =>
    mount(RecipeDetailActionBar, { props: { canWrite: true, ...props }, global: { stubs } })

  it('offers every action for an ordinary recipe and sends each one', async () => {
    const wrapper = mountBar({ isEditMode: false, isSnapshot: false })
    expect(texts(wrapper, '.menu-item')).toEqual([
      'Start Batch', 'Clone', 'Scale to another batch size', 'Share', 'Delete',
    ])
    expect(wrapper.find('a').attributes('href')).toBe('/recipes')
    for (const item of wrapper.findAll('.menu-item')) await item.trigger('click')
    await wrapper.find('[data-testid="edit-recipe-action"]').trigger('click')
    expect(Object.keys(wrapper.emitted())).toEqual(
      expect.arrayContaining(['start-batch', 'toggle-mode', 'clone', 'scale', 'share', 'delete'])
    )
    expect(wrapper.emitted('save')).toBeUndefined()
  })

  it('shows Edit as a button of its own, outside the menu, for a writer', async () => {
    const wrapper = mountBar({ isEditMode: false, isSnapshot: false })
    const edit = wrapper.find('[data-testid="edit-recipe-action"]')
    expect(edit.exists()).toBe(true)
    expect(edit.classes()).not.toContain('menu-item')
    expect(edit.text()).toBe('Edit')
    await edit.trigger('click')
    expect(wrapper.emitted('toggle-mode')).toHaveLength(1)
  })

  it('names the three-dot menu for a screen reader', () => {
    const wrapper = mountBar({ isEditMode: false, isSnapshot: false })
    const menu = wrapper.find('[data-testid="recipe-actions-menu"]')
    expect(menu.attributes('aria-label')).toBe('Recipe actions')
  })

  it('has no Edit button on a brewed snapshot, nor for a viewer', () => {
    expect(mountBar({ isEditMode: false, isSnapshot: true })
      .find('[data-testid="edit-recipe-action"]').exists()).toBe(false)
    expect(mountBar({ isEditMode: false, isSnapshot: false, canWrite: false })
      .find('[data-testid="edit-recipe-action"]').exists()).toBe(false)
  })

  it('keeps the ids the tests and the smoke sweep look for', () => {
    const wrapper = mountBar({ isEditMode: false, isSnapshot: false })
    for (const id of ['edit-recipe-action', 'scale-recipe-action', 'delete-recipe-action']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(true)
    }
    expect(wrapper.find('button[title="Recipe actions"]').exists()).toBe(true)
  })

  it('offers only Clone and Scale for a brewed snapshot', () => {
    const wrapper = mountBar({ isEditMode: false, isSnapshot: true })
    expect(texts(wrapper, '.menu-item')).toEqual(['Clone', 'Scale to another batch size'])
  })

  it('offers a viewer no actions at all, as the API refuses each of them (#638)', () => {
    for (const isSnapshot of [false, true]) {
      const wrapper = mountBar({ isEditMode: false, isSnapshot, canWrite: false })
      expect(wrapper.findAll('.menu-item')).toHaveLength(0)
      expect(wrapper.find('[data-testid="recipe-actions-menu"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="edit-recipe-action"]').exists()).toBe(false)
      // Back to the list stays.
      expect(wrapper.find('a').attributes('href')).toBe('/recipes')
    }
  })

  it('shows Cancel and Save instead of the menu while editing', async () => {
    const wrapper = mountBar({ isEditMode: true, isSnapshot: false })
    expect(wrapper.findAll('.menu-item')).toHaveLength(0)
    expect(wrapper.find('[data-testid="edit-recipe-action"]').exists()).toBe(false)
    await buttonWith(wrapper, 'Cancel').trigger('click')
    await buttonWith(wrapper, 'Save').trigger('click')
    expect(wrapper.emitted('toggle-mode')).toHaveLength(1)
    expect(wrapper.emitted('save')).toHaveLength(1)
  })
})

describe('RecipeDetailSnapshotBanner', () => {
  const mountBanner = (recipe: Partial<Recipe>, batchLabel: string | null, isPlan: boolean) =>
    mount(RecipeDetailSnapshotBanner, {
      props: { recipe: { ...RECIPE, ...recipe } as Recipe, batchLabel, isPlan },
      global: { stubs },
    })

  it('names the batch it was brewed in and links to it and to the original recipe', () => {
    const wrapper = mountBanner(
      { brewed_batch: { id: 31, batch_number: 3 }, origin_recipe_id: 9 },
      '#3 Citrus IPA - Batch 1',
      false
    )
    expect(wrapper.attributes('data-testid')).toBe('brewed-snapshot-banner')
    expect(wrapper.text()).toContain('This is the recipe as brewed in batch')
    expect(wrapper.text()).toContain('It is a record of that brew, so it cannot be edited.')
    const links = wrapper.findAll('a')
    expect(links.map((a) => a.attributes('href'))).toEqual(['/batches/31', '/recipes/9'])
    expect(links[0].text()).toBe('#3 Citrus IPA - Batch 1')
    expect(links[1].text()).toBe('the original recipe')
  })

  it('says it is the plan while the batch is in planning', () => {
    const wrapper = mountBanner({ brewed_batch: { id: 31 }, origin_recipe_id: null }, '#31', true)
    expect(wrapper.text()).toContain('This is the recipe as planned for batch')
    expect(wrapper.text()).toContain('On brew day it is taken again from the batch\'s ingredients')
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual(['/batches/31'])
  })

  it('has a sentence for a snapshot whose batch is not known', () => {
    const wrapper = mountBanner({ brewed_batch: null, origin_recipe_id: null }, null, false)
    expect(wrapper.text()).toContain('This is the recipe as brewed in a batch')
    expect(wrapper.findAll('a')).toHaveLength(0)
  })
})

describe('RecipeDetailDeleteDialog', () => {
  it('asks about the recipe by name, confirms, and closes on Cancel', async () => {
    const wrapper = mount(RecipeDetailDeleteDialog, {
      props: { open: true, recipeName: 'Citrus IPA' },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Are you sure you want to delete "Citrus IPA"? This action cannot be undone.')
    await buttonWith(wrapper, 'Delete').trigger('click')
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel').trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })
})

describe('RecipeDetailImage', () => {
  const mountImage = (props: Record<string, unknown> = {}) =>
    mount(RecipeDetailImage, {
      props: {
        recipe: RECIPE,
        hasCustomImage: false,
        hasStoredImageUrl: false,
        isSnapshot: false,
        canWrite: true,
        imageSaving: false,
        open: true,
        imageUrl: '',
        ...props,
      },
      global: { stubs },
    })

  it('shows the colour glass and "Add Image" when the recipe has no picture', () => {
    const wrapper = mountImage()
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('.glass').attributes('data-fill')).toBe(recipeDetailSrmColor(9))
    expect(wrapper.find('[data-testid="recipe-image-action"]').text()).toBe('Add Image')
    expect(buttonWith(wrapper, 'Remove Image')).toBeUndefined()
  })

  it('shows the photo, reports a failed load, and offers Change and Remove', async () => {
    const wrapper = mountImage({
      recipe: { ...RECIPE, image_url: '/uploads/recipes/42/a.jpg' },
      hasCustomImage: true,
      hasStoredImageUrl: true,
    })
    const img = wrapper.find('img')
    expect(img.attributes('src')).toBe('/uploads/recipes/42/a.jpg')
    expect(img.attributes('alt')).toBe('Recipe image')
    expect(wrapper.find('.glass').exists()).toBe(false)
    await img.trigger('error')
    expect(wrapper.emitted('image-error')).toHaveLength(1)
    expect(wrapper.find('[data-testid="recipe-image-action"]').text()).toBe('Change')
    await buttonWith(wrapper, 'Remove Image').trigger('click')
    expect(wrapper.emitted('remove')).toHaveLength(1)
  })

  it('writes the URL box to the page, sends Save and hands a chosen file over', async () => {
    const wrapper = mountImage()
    const url = wrapper.find('input[placeholder="https://example.com/image.jpg"]')
    await url.setValue('https://example.com/a.jpg')
    expect(wrapper.emitted('update:imageUrl')).toEqual([['https://example.com/a.jpg']])
    await buttonWith(wrapper, 'Save').trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    const file = wrapper.find('input[type="file"]')
    expect(file.attributes('accept')).toBe('image/*')
    await file.trigger('change')
    expect(wrapper.emitted('file-selected')).toHaveLength(1)
    expect(wrapper.emitted('file-selected')![0][0]).toBeInstanceOf(Event)
  })

  it('disables Save while a save is running', () => {
    const wrapper = mountImage({ imageSaving: true })
    expect(buttonWith(wrapper, 'Save').attributes('disabled')).toBeDefined()
  })

  it('has no image control on a brewed snapshot', () => {
    const wrapper = mountImage({ isSnapshot: true })
    expect(wrapper.find('[data-testid="recipe-image-action"]').exists()).toBe(false)
    expect(wrapper.find('.glass').exists()).toBe(true)
  })

  it('has no image control for a viewer, but still shows the picture (#638)', () => {
    const wrapper = mountImage({
      canWrite: false,
      recipe: { ...RECIPE, image_url: '/uploads/recipes/42/a.jpg' },
      hasCustomImage: true,
      hasStoredImageUrl: true,
    })
    expect(wrapper.find('[data-testid="recipe-image-action"]').exists()).toBe(false)
    expect(wrapper.find('img').attributes('src')).toBe('/uploads/recipes/42/a.jpg')
  })

  it('falls back to the stored colour, then to a neutral glass rather than amber', () => {
    const noEst = mountImage({ recipe: { ...RECIPE, est_color: undefined, color: 14 } })
    expect(noEst.find('.glass').attributes('data-fill')).toBe(recipeDetailSrmColor(14))
    const none = mountImage({ recipe: { ...RECIPE, est_color: undefined, color: undefined } })
    expect(none.find('.glass').attributes('data-fill')).toBe(RECIPE_NO_COLOUR_HEX)
  })
})

describe('RecipeDetailHeading', () => {
  const mountHeading = (props: Record<string, unknown> = {}) => {
    const calls: Array<number | null> = []
    const wrapper = mount(RecipeDetailHeading, {
      props: {
        recipe: RECIPE,
        isEditMode: false,
        isSnapshot: false,
        isAdmin: false,
        form: reactive(recipeEditFormFrom(RECIPE)),
        styleId: '3',
        assignOwner: async (ownerId: number | null) => { calls.push(ownerId) },
        ...props,
      },
      global: { stubs },
    })
    return { wrapper, calls }
  }

  it('shows the name, the type, the style and the owner', () => {
    const { wrapper } = mountHeading()
    expect(wrapper.find('h1').text()).toBe('Citrus IPA')
    expect(wrapper.text()).toContain('All Grain')
    expect(wrapper.find('p').text()).toBe('American IPA')
    expect(wrapper.find('.owner-badge').text()).toBe('Bo Tester')
    expect(wrapper.find('.owner-reassign').exists()).toBe(false)
  })

  it('prints a style that is only a string, and nothing when there is none', () => {
    expect(mountHeading({ recipe: { ...RECIPE, style: 'Stout' } }).wrapper.find('p').text()).toBe('Stout')
    expect(mountHeading({ recipe: { ...RECIPE, style: undefined } }).wrapper.find('p').exists()).toBe(false)
  })

  it('lets an admin reassign the owner of an ordinary recipe, not of a snapshot', async () => {
    const { wrapper, calls } = mountHeading({ isAdmin: true })
    const control = wrapper.find('.owner-reassign')
    expect(control.attributes('data-kind')).toBe('recipe')
    expect(control.attributes('data-owner')).toBe('2')
    await control.trigger('click')
    expect(calls).toEqual([5])
    expect(mountHeading({ isAdmin: true, isSnapshot: true }).wrapper.find('.owner-reassign').exists()).toBe(false)
  })

  it('edits the name straight into the page\'s form and the style through its model', async () => {
    const form = reactive(recipeEditFormFrom(RECIPE))
    const { wrapper } = mountHeading({ isEditMode: true, form })
    expect(wrapper.find('h1').exists()).toBe(false)
    const name = wrapper.find('#recipe-name')
    expect((name.element as HTMLInputElement).value).toBe('Citrus IPA')
    expect(name.attributes('placeholder')).toBe('Recipe Name')
    await name.setValue('Citrus IPA v2')
    expect(form.name).toBe('Citrus IPA v2')

    const picker = wrapper.find('#recipe-style')
    expect((picker.element as HTMLInputElement).value).toBe('3')
    await picker.setValue('7')
    expect(wrapper.emitted('update:styleId')).toEqual([['7']])
    expect(texts(wrapper, '.option')).toEqual(['All Grain', 'Partial Mash', 'Extract', 'BIAB'])
    expect(wrapper.findAll('label').map((l) => l.attributes('for'))).toEqual([
      'recipe-name', 'recipe-type', 'recipe-style',
    ])
  })
})

describe('RecipeDetailParametersCard', () => {
  it('prints the parameters, the gravities and the colour in EBC', () => {
    const wrapper = mount(RecipeDetailParametersCard, {
      props: { recipe: RECIPE, isEditMode: false, form: recipeEditFormFrom(RECIPE) },
      global: { stubs },
    })
    const text = wrapper.text().replace(/\s+/g, ' ')
    expect(text).toContain('Brew Parameters')
    expect(text).toContain('Batch Size21.5 L')
    expect(text).toContain('Boil Time60 min')
    expect(text).toContain('Efficiency72 %')
    expect(text).toContain('OG1.062')
    // No stated FG, so the estimate, marked as one; the stated OG is not.
    expect(text).toContain('FG (est.)1.012')
    expect(text).not.toContain('OG (est.)')
    expect(text).toContain('Color 18 EBC')
    // The glass's shade at SRM 9 (#eaaf0f), not a second table's.
    expect(wrapper.find('span.rounded-full').attributes('style')).toContain('background-color: rgb(234, 175, 15)')
  })

  it('prints a dash for what is not recorded, and a grey swatch', () => {
    const bare = { id: '1', name: 'Bare', type: 'All Grain' } as Recipe
    const wrapper = mount(RecipeDetailParametersCard, {
      props: { recipe: bare, isEditMode: false, form: recipeEditFormFrom(bare) },
      global: { stubs },
    })
    const text = wrapper.text().replace(/\s+/g, ' ')
    expect(text).toContain('OG--')
    expect(text).toContain('FG--')
    // An empty value is a plain "--", with no unit after it.
    for (const unit of ['L', 'min', '%', 'EBC']) expect(text).not.toContain(`-- ${unit}`)
    expect(text).not.toContain('NaN')
    expect(text).not.toContain('undefined')
    expect(wrapper.find('span.rounded-full').attributes('style')).toContain('background-color: rgb(163, 163, 163)')
  })

  it('edits size, time, efficiency, OG, FG and notes straight into the page\'s form', async () => {
    const form = reactive(recipeEditFormFrom(RECIPE))
    const wrapper = mount(RecipeDetailParametersCard, {
      props: { recipe: RECIPE, isEditMode: true, form },
      global: { stubs },
    })
    // The FG box shows the estimate it would leave in place when empty.
    expect(wrapper.findAll('input').map((i) => i.attributes('placeholder'))).toEqual([
      '25', '60', '75', '1.050', '1.012 (est.)',
    ])
    expect((wrapper.find('#recipe-og').element as HTMLInputElement).value).toBe('1.062')
    expect((wrapper.find('#recipe-fg').element as HTMLInputElement).value).toBe('')
    await wrapper.find('#recipe-og').setValue('1.058')
    await wrapper.find('#recipe-fg').setValue('1.011')
    await wrapper.find('input[placeholder="25"]').setValue('30')
    await wrapper.find('input[placeholder="60"]').setValue('90')
    await wrapper.find('input[placeholder="75"]').setValue('68')
    const notes = wrapper.find('#recipe-notes')
    expect(notes.attributes('placeholder')).toBe('Brew notes...')
    await notes.setValue('New notes')
    expect(form).toMatchObject({
      batchSize: 30, boilTime: 90, efficiency: 68, og: '1.058', fg: '1.011', notes: 'New notes',
    })
  })
})

describe('colour follows the EBC/SRM setting', () => {
  afterEach(() => {
    useUserPreferences().preferences.value.colorUnit = 'ebc'
  })

  it('shows the stored SRM figure as SRM on both cards', () => {
    useUserPreferences().preferences.value.colorUnit = 'srm'
    const vitals = mount(RecipeDetailVitalsCard, { props: { recipe: RECIPE }, global: { stubs } })
    expect(vitals.find('[data-testid="vital-colour"]').text().replace(/\s+/g, '')).toBe('9SRM')
    const params = mount(RecipeDetailParametersCard, {
      props: { recipe: RECIPE, isEditMode: false, form: recipeEditFormFrom(RECIPE) },
      global: { stubs },
    })
    expect(params.find('[data-testid="parameters-colour"]').text().replace(/\s+/g, ' ')).toBe('9 SRM')
  })
})

describe('RecipeDetailVitalsCard', () => {
  it('shows the estimated OG, FG and ABV of a recipe built in the app, marked as estimates', () => {
    const built = {
      id: '7', name: 'From scratch', type: 'All Grain',
      est_og: 1.0579, est_fg: 1.0146, est_abv: 5.7, ibu: 34.2, est_color: 2.6,
    } as unknown as Recipe
    const wrapper = mount(RecipeDetailVitalsCard, { props: { recipe: built }, global: { stubs } })
    const tile = (id: string) => wrapper.find(`[data-testid="vital-${id}"]`).text().replace(/\s+/g, ' ')
    expect(tile('og')).toBe('1.058OG (est.)')
    expect(tile('fg')).toBe('1.015FG (est.)')
    expect(tile('abv')).toBe('5.7%ABV (est.)')
    expect(tile('ibu')).toBe('34IBU')
  })

  it('shows an imported recipe\'s own figures unmarked, as before', () => {
    const imported = { ...RECIPE, fg: 1.011, est_og: 1.06 } as unknown as Recipe
    const wrapper = mount(RecipeDetailVitalsCard, { props: { recipe: imported }, global: { stubs } })
    expect(wrapper.text()).not.toContain('(est.)')
    expect(wrapper.find('[data-testid="vital-og"]').text()).toContain('1.062')
    expect(wrapper.find('[data-testid="vital-abv"]').text()).toContain('6.6')
  })

  it('prints the stated ABV, the IBU, the colour in EBC and the glass', () => {
    const wrapper = mount(RecipeDetailVitalsCard, { props: { recipe: RECIPE }, global: { stubs } })
    const text = wrapper.text().replace(/\s+/g, ' ')
    expect(text).toContain('Vital Statistics')
    expect(text).toContain('6.6%ABV')
    expect(text).toContain('58IBU')
    expect(text).toContain('18EBC')
    expect(wrapper.find('.glass').attributes()).toMatchObject({
      'data-fill': recipeDetailSrmColor(9), 'data-size': '48',
    })
  })

  it('falls back to the estimated ABV, and to dashes when nothing is recorded', () => {
    const estimated = mount(RecipeDetailVitalsCard, {
      props: { recipe: { ...RECIPE, abv: undefined } as Recipe },
      global: { stubs },
    })
    expect(estimated.text().replace(/\s+/g, ' ')).toContain('5.9%ABV')
    const bare = mount(RecipeDetailVitalsCard, {
      props: { recipe: { id: '1', name: 'Bare', type: 'All Grain' } as Recipe },
      global: { stubs },
    })
    expect(bare.text()).not.toContain('NaN')
    expect(bare.find('.glass').attributes('data-fill')).toBe(RECIPE_NO_COLOUR_HEX)
  })

  it('shows an empty recipe as "--" with no "%", and a neutral glass', () => {
    const bare = mount(RecipeDetailVitalsCard, {
      props: { recipe: { id: '1', name: 'Bare', type: 'All Grain' } as Recipe },
      global: { stubs },
    })
    expect(bare.find('[data-testid="vital-abv"]').text().replace(/\s+/g, '')).toBe('--ABV')
    expect(bare.find('[data-testid="vital-glass"]').attributes('data-fill')).toBe(RECIPE_NO_COLOUR_HEX)
  })

  it('gives the glass and the parameters dot one colour', () => {
    const vitals = mount(RecipeDetailVitalsCard, { props: { recipe: RECIPE }, global: { stubs } })
    const params = mount(RecipeDetailParametersCard, {
      props: { recipe: RECIPE, isEditMode: false, form: recipeEditFormFrom(RECIPE) },
      global: { stubs },
    })
    const hex = recipeDetailSrmColor(9)
    const rgb = `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(', ')})`
    expect(vitals.find('[data-testid="vital-glass"]').attributes('data-fill')).toBe(hex)
    expect(params.find('span.rounded-full').attributes('style')).toContain(rgb)
  })

  it('keeps the colour figure in the text colour, for contrast, at any colour', () => {
    // A pale beer's light yellow as text on a light card fails contrast; only
    // the dot and the glass show the beer colour.
    for (const est_color of [2, 9, 40, undefined]) {
      const vitals = mount(RecipeDetailVitalsCard, {
        props: { recipe: { ...RECIPE, est_color } as Recipe },
        global: { stubs },
      })
      const figure = vitals.find('[data-testid="vital-colour-figure"]')
      expect(figure.exists()).toBe(true)
      expect(figure.attributes('style')).toBeUndefined()
      expect(figure.html()).not.toMatch(/style=/)
    }
  })
})
