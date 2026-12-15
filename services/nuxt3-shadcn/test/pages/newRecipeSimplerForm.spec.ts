/**
 * The create form after a fresh-install test (2.1.1).
 *
 * - "Recipe Type" is the edit card's select, with the same four values, not a
 *   free-text box that a typed "all grain" never matched the list filter with.
 * - No ABV, IBU or EBC box: the server estimates those from the ingredients,
 *   and a figure typed here outranked every estimate after it. OG and FG stay
 *   as optional targets, because a typed one takes precedence over the
 *   estimate on the edit card too; blank means "estimate it".
 * - The number boxes show their unit: L, min, %.
 */
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import NewRecipe from '@/pages/recipes/newRecipe.vue'
import { RECIPE_DETAIL_TYPES } from '@/composables/recipeDetail'
import { specGlobals } from '../utils/specGlobals'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

interface Recorded {
  url: string
  method: string
  body: any
}

function installFetch() {
  const recorded: Recorded[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      const method = (init.method || 'GET').toUpperCase()
      recorded.push({ url, method, body: init.body ? JSON.parse(String(init.body)) : undefined })
      return {
        ok: true,
        status: method === 'POST' ? 201 : 200,
        statusText: 'OK',
        json: async () => (url.includes('/beer-styles') ? [] : { id: 1 }),
      } as unknown as Response
    })
  )
  return recorded
}

const mountOptions = {
  global: {
    stubs: {
      Loading: { props: ['title'], template: '<div />' },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
      NuxtLink: { template: '<a><slot /></a>' },
    },
  },
}

async function mountForm() {
  const wrapper = mount(NewRecipe, mountOptions)
  await flushPromises()
  return wrapper
}

async function save(wrapper: Awaited<ReturnType<typeof mountForm>>) {
  const button = wrapper.findAll('button').find((b) => /Save Recipe/.test(b.text()))
  await button!.trigger('click')
  await flushPromises()
}

beforeEach(() => {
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

describe('Recipe Type', () => {
  it('is a select of the edit card\'s four types, not a text box', async () => {
    installFetch()
    const wrapper = await mountForm()
    expect(wrapper.find('input#type').exists()).toBe(false)
    const select = wrapper.find('select#type')
    expect(select.exists()).toBe(true)
    expect(select.findAll('option').map((o) => o.text())).toEqual(RECIPE_DETAIL_TYPES)
    expect(RECIPE_DETAIL_TYPES).toEqual(['All Grain', 'Partial Mash', 'Extract', 'BIAB'])
    expect(wrapper.find('label[for="type"]').text()).toBe('Recipe Type')
  })

  it('starts on All Grain, as the edit card does, and sends the one picked', async () => {
    const recorded = installFetch()
    const wrapper = await mountForm()
    expect((wrapper.find('select#type').element as HTMLSelectElement).value).toBe('All Grain')
    await wrapper.find('input#name').setValue('In a bag')
    await wrapper.find('select#type').setValue('BIAB')
    await wrapper.find('input#batch_size').setValue('20')
    await wrapper.find('input#boil_time').setValue('60')
    await save(wrapper)
    expect(recorded.find((r) => r.method === 'POST')!.body.type).toBe('BIAB')
  })
})

describe('the estimated figures', () => {
  it('has no ABV, IBU or colour box', async () => {
    installFetch()
    const wrapper = await mountForm()
    for (const id of ['abv', 'ibu', 'est_color']) {
      expect(wrapper.find(`#${id}`).exists(), `#${id} is still on the form`).toBe(false)
    }
    const labels = wrapper.findAll('label').map((l) => l.text())
    expect(labels).not.toContain('ABV')
    expect(labels).not.toContain('IBU')
    expect(labels).not.toContain('EBC')
  })

  it('offers OG and FG as optional targets, to be left blank for the estimate', async () => {
    installFetch()
    const wrapper = await mountForm()
    expect(wrapper.find('label[for="og"]').text()).toBe('Target OG')
    expect(wrapper.find('label[for="fg"]').text()).toBe('Target FG')
    for (const id of ['og', 'fg']) {
      const box = wrapper.find(`input#${id}`)
      expect(box.attributes('required')).toBeUndefined()
      expect(box.attributes('step')).toBe('0.001')
      expect(box.attributes('aria-describedby')).toBe('gravity-hint')
    }
    expect(wrapper.find('#gravity-hint').text()).toBe('Leave blank to estimate from the ingredients.')
  })

  it('sends no gravity when the targets are left blank, and a typed one as a number', async () => {
    const recorded = installFetch()
    const wrapper = await mountForm()
    await wrapper.find('input#name').setValue('Estimated')
    await wrapper.find('input#batch_size').setValue('20')
    await wrapper.find('input#boil_time').setValue('60')
    await save(wrapper)
    const blank = recorded.find((r) => r.method === 'POST')!.body
    for (const key of ['og', 'fg', 'abv', 'ibu', 'est_color']) expect(blank).not.toHaveProperty(key)

    const again = installFetch()
    const typed = await mountForm()
    await typed.find('input#name').setValue('Targeted')
    await typed.find('input#batch_size').setValue('20')
    await typed.find('input#boil_time').setValue('60')
    await typed.find('input#og').setValue('1.048')
    await save(typed)
    expect(again.find((r) => r.method === 'POST')!.body.og).toBe(1.048)
  })
})

describe('units', () => {
  it('shows L, L, min and % in the size, time and efficiency boxes', async () => {
    installFetch()
    const wrapper = await mountForm()
    const unit = (id: string) => wrapper.find(`[data-testid="unit-${id}"]`)
    expect(unit('batch_size').text()).toBe('L')
    expect(unit('boil_size').text()).toBe('L')
    expect(unit('boil_time').text()).toBe('min')
    expect(unit('efficiency').text()).toBe('%')
    // The unit is read out with the box, not as a stray letter after it.
    expect(unit('batch_size').attributes('aria-hidden')).toBe('true')
    expect(wrapper.find('input#batch_size').attributes('aria-label')).toBe('Batch Size in litres')
    expect(wrapper.find('input#boil_time').attributes('aria-label')).toBe('Boil Time in minutes')
    expect(wrapper.find('input#efficiency').attributes('aria-label')).toBe('Efficiency in percent')
  })
})
