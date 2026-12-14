/**
 * A new recipe stores "not recorded", not 0, for a box nobody filled in
 * (#414, T10).
 *
 * `pages/recipes/newRecipe.vue` declared ~40 keys of `RecipeBase` with `0` in
 * every numeric one and `''` in every string one, and spread the lot into the
 * POST. Fifteen of those numbers had no box on the form at all and existed
 * only to be posted as 0. Every one of those columns is nullable, so a field
 * the brewer never touched was stored as a measured 0 and the recipe page then
 * read it back as FG 0.000, 0 EBC, ABV 0.0%.
 *
 * Since release 13 it is worse than untrue: `og`, `fg`, `est_og` and `est_fg`
 * carry the `Gravity` input bound (`ge=0.9`), so posting 0 for an untouched
 * gravity is a **422** and the form could not save a recipe at all. The payload
 * the form used to build was checked against `RecipeBase` on `c70a8db1` and
 * refused with three errors (`fg`, `est_og`, `est_fg`).
 *
 * So what is asserted here is the body that actually reaches `fetch`: an
 * untouched box contributes no key, and a filled one is sent as a number.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import NewRecipe from '@/pages/recipes/newRecipe.vue'
import { EBC_PER_SRM } from '@/lib/colour'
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
      recorded.push({
        url,
        method: (init.method || 'GET').toUpperCase(),
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      return {
        ok: true,
        status: 201,
        statusText: 'Created',
        json: async (): Promise<unknown> => (url.includes('/beer-styles') ? [] : { id: 1 }),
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

async function save(wrapper: VueWrapper) {
  const button = wrapper
    .findAll('button')
    .find((b) => /Save Recipe/.test(b.text()))
  if (!button) throw new Error('no Save Recipe button')
  await button.trigger('click')
  await flushPromises()
}

const postBody = (recorded: Recorded[]) => {
  const call = recorded.find((r) => r.method === 'POST')
  expect(call, 'no POST request was made').toBeTruthy()
  return call!.body
}

/** The five boxes the task's acceptance check fills in, and nothing else. */
async function fillTheMinimum(wrapper: VueWrapper) {
  await wrapper.find('input#name').setValue('Only What Was Entered')
  await wrapper.find('input#type').setValue('All Grain')
  await wrapper.find('input#batch_size').setValue('20')
  await wrapper.find('input#boil_time').setValue('60')
  await wrapper.find('input#og').setValue('1.05')
}

/** Every numeric box on the form, with a distinct value each. */
const EVERY_NUMBER: Record<string, string> = {
  batch_size: '20',
  boil_size: '26',
  boil_time: '60',
  efficiency: '72',
  abv: '6.4',
  og: '1.058',
  fg: '1.011',
  ibu: '55',
  est_color: '18',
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

describe('an untouched box contributes nothing', () => {
  it('starts every numeric box empty, not showing a literal 0', async () => {
    // A `0` sitting in the box means typing a batch size is
    // select-and-replace first -- the second half of #414.
    installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    for (const id of Object.keys(EVERY_NUMBER)) {
      const input = wrapper.find(`input#${id}`)
      expect(input.exists(), `input#${id} is missing`).toBe(true)
      expect(
        (input.element as HTMLInputElement).value,
        `input#${id} starts with a value in it`
      ).toBe('')
    }
  })

  it('sends no key at all for a box left empty', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    // The gravity keys first: these are the ones a 0 turns into a 422.
    for (const key of ['fg', 'est_og', 'est_fg']) {
      expect(body, `${key} is still in the payload`).not.toHaveProperty(key)
    }
    // Then the rest of the untouched boxes.
    for (const key of ['boil_size', 'efficiency', 'abv', 'ibu', 'est_color']) {
      expect(body, `${key} is still in the payload`).not.toHaveProperty(key)
    }
  })

  it('sends nothing for the fifteen numbers that have no box', async () => {
    // These were posted as 0 on every save and were never collected anywhere.
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    for (const key of [
      'taste_rating',
      'fermentation_stages',
      'primary_age',
      'primary_temp',
      'secondary_age',
      'secondary_temp',
      'tertiary_age',
      'age',
      'age_temp',
      'est_abv',
      'actual_efficiency',
      'calories',
    ]) {
      expect(body, `${key} is still in the payload`).not.toHaveProperty(key)
    }
  })

  it('sends nothing for the strings that have no box either', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    for (const key of [
      'brewer',
      'asst_brewer',
      'taste_notes',
      'carbonation_used',
      'ibu_method',
      'display_batch_size',
      'display_boil_size',
      'display_og',
      'display_fg',
      'display_primary_temp',
      'display_secondary_temp',
      'display_tertiary_temp',
      'display_age_temp',
      // Posted on every save to a column that does not exist.
      'carbonation_date',
    ]) {
      expect(body, `${key} is still in the payload`).not.toHaveProperty(key)
    }
  })

  it('carries no zero and no empty string anywhere in the body', async () => {
    // The general form of the rule, so a key added later cannot reintroduce it.
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    for (const [key, value] of Object.entries(body)) {
      expect(value, `${key} is sent as an invented zero`).not.toBe(0)
      expect(value, `${key} is sent as an empty string`).not.toBe('')
    }
  })

  it('sends exactly the five boxes that were filled in', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await save(wrapper)

    const body = postBody(recorded)
    expect(body).toEqual({
      name: 'Only What Was Entered',
      type: 'All Grain',
      batch_size: 20,
      boil_time: 60,
      og: 1.05,
      // A newly created recipe really is its first version; that is a known
      // fact rather than an unfilled box, so it is sent.
      version: 1,
    })
  })
})

describe('a box that was filled in is still saved', () => {
  it('sends every number when every number is entered', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await wrapper.find('input#name').setValue('Everything Filled In')
    await wrapper.find('input#type').setValue('All Grain')
    for (const [id, value] of Object.entries(EVERY_NUMBER)) {
      await wrapper.find(`input#${id}`).setValue(value)
    }
    await wrapper.find('textarea#notes').setValue('As brewed in March.')
    await save(wrapper)

    const body = postBody(recorded)
    for (const [key, value] of Object.entries(EVERY_NUMBER)) {
      // A number, not the string the input binds: these are float and integer
      // columns, and `RecipeBase` declares them as such.
      // The colour box is EBC and `est_color` is stored in SRM (#427).
      const expected = key === 'est_color' ? Number(value) / EBC_PER_SRM : Number(value)
      expect(body[key], `${key} did not reach the request`).toBeCloseTo(expected, 10)
      expect(typeof body[key], `${key} was sent as a string`).toBe('number')
    }
    expect(body.notes).toBe('As brewed in March.')
  })

  it('sends a real zero the brewer actually typed', async () => {
    // "Not recorded" and "measured 0" are different claims. Typing 0 into the
    // IBU box of a no-hop recipe means the second one, and it has to survive.
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await fillTheMinimum(wrapper)
    await wrapper.find('input#ibu').setValue('0')
    await save(wrapper)

    expect(postBody(recorded).ibu).toBe(0)
  })

  it('still refuses to save without the required boxes', async () => {
    const recorded = installFetch()
    const wrapper = mount(NewRecipe, mountOptions)
    await flushPromises()

    await wrapper.find('input#name').setValue('No batch size')
    await wrapper.find('input#type').setValue('All Grain')
    await save(wrapper)

    expect(recorded.some((r) => r.method === 'POST')).toBe(false)
    expect(wrapper.text()).toContain('Required fields are missing')
  })
})
