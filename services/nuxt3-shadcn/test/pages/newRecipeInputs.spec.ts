/**
 * The new-recipe form stops accepting input it throws away (#371, T8).
 *
 * `pages/recipes/newRecipe.vue` rendered four free-text boxes bound to
 * `recipe.style`, `recipe.mash`, `recipe.fermentation` and `recipe.water`.
 * None of those is a field on `RecipeBase` -- `style` is the relationship
 * resolved from `style_id`, and mash/fermentation/water are their own models --
 * so pydantic ignored all four and whatever was typed in them was accepted,
 * sent, and dropped without a word.
 *
 * Style is now a picker writing the real `style_id`. The other three are gone:
 * nothing in the schema links a recipe to a mash or fermentation profile at
 * all, and `WaterProfiles.recipe_id` is the reverse side of "a recipe owns
 * water-profile rows" rather than a field a picker could write.
 *
 * What is asserted is the body that actually reaches `fetch`, and the inputs
 * that are actually in the DOM.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import NewRecipe from '@/pages/recipes/newRecipe.vue'
import { specGlobals } from '../utils/specGlobals'

const routerBack = vi.fn()
const routerReplace = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: routerBack, replace: routerReplace }),
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

const STYLES = [
  { id: 42, name: 'American IPA', style_code: '21A' },
  { id: 7, name: 'Czech Pale Lager', style_code: '3A' },
  // No code, to prove the label falls back to the bare name rather than
  // printing "undefined - ".
  { id: 99, name: 'House Saison' },
]

interface Recorded {
  url: string
  method: string
  body: any
}

/** Record every request and answer `/beer-styles` with `STYLES`. */
function installFetch(options: { styles?: unknown; stylesStatus?: number } = {}) {
  const recorded: Recorded[] = []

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

      if (url.includes('/beer-styles')) {
        const status = options.stylesStatus ?? 200
        return {
          ok: status >= 200 && status < 300,
          status,
          statusText: 'OK',
          json: async () => options.styles ?? STYLES,
        } as unknown as Response
      }
      return {
        ok: true,
        status: 201,
        statusText: 'Created',
        json: async () => ({ id: 1 }),
      } as unknown as Response
    })
  )

  return recorded
}

const mountOptions = {
  global: {
    stubs: {
      Loading: {
        props: ['title'],
        template: '<div class="loading">{{ title }}</div>',
      },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
      NuxtLink: { template: '<a><slot /></a>' },
    },
  },
}

async function fillRequired(wrapper: VueWrapper) {
  await wrapper.find('input#name').setValue('Test IPA')
  await wrapper.find('select#type').setValue('All Grain')
  await wrapper.find('input#batch_size').setValue('20')
  await wrapper.find('input#boil_time').setValue('60')
}

async function save(wrapper: VueWrapper) {
  const button = wrapper
    .findAll('button')
    .find((b) => /Save Recipe/.test(b.text()))
  if (!button) throw new Error('no Save Recipe button')
  await button.trigger('click')
  await flushPromises()
}

const postBody = (recorded: Recorded[]) =>
  recorded.find((r) => r.method === 'POST')?.body

beforeEach(() => {
  routerBack.mockClear()
  routerReplace.mockClear()
  // `useApi` destructures `normalizePath` from `useApiConfig`; the global
  // setup mock omits it, so without this every request throws before it
  // reaches the stubbed `fetch`. '/api' is the real same-origin base the
  // frontend ships -- same override `writeFlowsAuth.spec.ts` installs.
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => {
      const withSlash = p.startsWith('/') ? p : `/${p}`
      return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
    },
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('the four inert inputs', () => {
  it('no longer renders a free-text style, mash, fermentation or water box', async () => {
    installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    for (const id of ['style', 'mash', 'fermentation', 'water']) {
      expect(
        wrapper.find(`input#${id}`).exists(),
        `input#${id} is still on the form`
      ).toBe(false)
    }
  })

  it('sends no style, mash, fermentation or water key at all', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillRequired(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    expect(body).toBeTruthy()
    for (const key of ['style', 'mash', 'fermentation', 'water']) {
      expect(body, `${key} is still in the payload`).not.toHaveProperty(key)
    }
  })
})

describe('the style picker', () => {
  it('offers every style, labelled with its code where it has one', async () => {
    installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    const labels = wrapper
      .findAll('select#style_id option')
      .map((o) => o.text())

    // Sorted by label, with the "no style" option first.
    expect(labels).toEqual([
      'No style',
      '21A - American IPA',
      '3A - Czech Pale Lager',
      'House Saison',
    ])
  })

  it('sends style_id as a number when a style is picked', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillRequired(wrapper)
    await wrapper.find('select#style_id').setValue('42')
    await save(wrapper)

    const body = postBody(recorded)
    // A number, not the string the <select> binds: `style_id` is an integer FK
    // and `RecipeBase` declares it as `Optional[int]`.
    expect(body.style_id).toBe(42)
  })

  it('omits style_id entirely when no style is picked', async () => {
    // Left out rather than sent as null, so the key means "chosen" and
    // nothing else.
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillRequired(wrapper)
    await save(wrapper)

    expect(postBody(recorded)).not.toHaveProperty('style_id')
  })

  it('still saves when the styles cannot be loaded', async () => {
    // A recipe without a style is a valid recipe, so a failed style fetch
    // degrades the picker rather than blocking the form.
    const recorded = installFetch({ stylesStatus: 500 })
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    expect(wrapper.find('select#style_id option').text()).toBe(
      'Styles unavailable'
    )

    await fillRequired(wrapper)
    await save(wrapper)

    expect(postBody(recorded)).toBeTruthy()
    // On to the new recipe (the stub answers the POST with id 1).
    expect(routerReplace).toHaveBeenCalledWith('/recipes/1')
  })

  it('survives a styles response that is not a list', async () => {
    // `[...data.value]` on an object throws inside `onMounted`, which takes
    // the whole page down rather than one picker.
    const recorded = installFetch({ styles: { detail: 'nope' } })
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    expect(wrapper.find('select#style_id').exists()).toBe(true)

    await fillRequired(wrapper)
    await save(wrapper)

    expect(postBody(recorded)).toBeTruthy()
  })
})

describe('the form at 390x844', () => {
  it('stacks to one column on a phone instead of a hard grid-cols-3', async () => {
    // The whole form was `grid-cols-3` with no breakpoint, so three columns of
    // inputs were squeezed into 390px (epic #180).
    installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    const grids = wrapper
      .findAll('div')
      .map((d) => d.classes().join(' '))
      .filter((c) => c.includes('grid-cols-'))

    expect(grids.length).toBeGreaterThan(0)
    for (const classes of grids) {
      // Every multi-column grid is behind a breakpoint, and every grid starts
      // at one column.
      expect(classes, classes).toContain('grid-cols-1')
      for (const unbreakpointed of ['grid-cols-2', 'grid-cols-3']) {
        expect(
          classes.split(/\s+/),
          `${unbreakpointed} applies at every width in "${classes}"`
        ).not.toContain(unbreakpointed)
      }
    }
  })

  it('gives every field a 44px touch target and a 16px font', async () => {
    // Under 16px, iOS Safari zooms the page in on focus; under 44px, the
    // target is smaller than a fingertip (#303).
    installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    const fields = [
      ...wrapper.findAll('input'),
      ...wrapper.findAll('select'),
      ...wrapper.findAll('textarea'),
    ]
    expect(fields.length).toBeGreaterThan(5)
    for (const field of fields) {
      const classes = field.classes()
      expect(classes, field.attributes('id')).toContain('min-h-11')
      expect(classes, field.attributes('id')).toContain('text-base')
    }
  })
})
