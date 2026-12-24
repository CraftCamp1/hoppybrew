/**
 * The recipe and batch lists and the beverage type (docs/beverage-types.md).
 *
 * With nothing but beer in the list, both pages are what they were: no
 * filter, no badge. With a second type in it, each row says what it is and
 * the list can be narrowed to one type; the choice is remembered.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'

import BatchCard from '@/components/BatchCard.vue'
import ListStatCard from '@/components/list/ListStatCard.vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBatches } from '@/composables/useBatches'
import { useRecipes } from '@/composables/useRecipes'
import { useViewMode } from '@/composables/useViewMode'
import BatchesPage from '@/pages/batches/index.vue'
import RecipesPage from '@/pages/recipes/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useBatches = useBatches
specGlobals.useRecipes = useRecipes
specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

// A plain <select> in place of the radix one, whose options are teleported
// and only exist while it is open: the test is which options the page offers
// and what choosing one does.
const Select = {
  name: 'Select',
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template:
    '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><slot /></select>',
}
const SelectTrigger = {
  name: 'SelectTrigger',
  inheritAttrs: false,
  template: '<option hidden disabled :data-testid="$attrs[\'data-testid\']" />',
}
const SelectItem = {
  name: 'SelectItem',
  props: ['value'],
  template: '<option :value="value"><slot /></option>',
}
const Passthrough = { template: '<slot />' }

const selects = {
  Select, SelectTrigger, SelectItem, SelectContent: Passthrough, SelectValue: { template: '<span />' },
}
// The batch list leans on Nuxt's component auto-import (registered by hand
// here); the recipe list imports its own (stubbed by name).
const components = {
  BatchCard, Badge, Button, Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle,
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
  ...selects,
}
const stubs = {
  ...selects,
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  OwnerBadge: true,
  BeerGlass: true,
  DropdownMenu: true,
}

let rows: Record<string, unknown[]> = {}
let wrapper: VueWrapper | null = null

beforeEach(() => {
  rows = {}
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  // `useViewMode` keeps one ref per key for the life of the module.
  useViewMode('recipes-beverage-type', 'all').value = 'all'
  useViewMode('batches-beverage-type', 'all').value = 'all'
  useViewMode('recipes', 'table').value = 'table'
  useViewMode<'table' | 'cards'>('batches', 'cards').value = 'table'
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
  vi.stubGlobal('useRoute', () => ({ path: '/', params: {}, query: {}, fullPath: '/' }))
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const url = String(input)
      const key = Object.keys(rows).find((path) => url.includes(path))
      const body = key ? rows[key] : []
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => body,
        text: async () => JSON.stringify(body),
      } as unknown as Response
    })
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

async function open(page: Component) {
  wrapper = mount(page, { global: { components, stubs } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

const filterOf = (page: VueWrapper) => page.find('select:has([data-testid="beverage-type-filter"])')
const badges = (page: VueWrapper) =>
  page.findAll('[data-testid^="beverage-type-badge-"]').map((badge) => badge.text())
const count = (page: VueWrapper) => page.get('[data-testid="list-page-count"]').text()
const choose = async (page: VueWrapper, value: string) => {
  await filterOf(page).setValue(value)
  await flushPromises()
}

const recipe = (id: number, name: string, beverage_type?: string) => ({
  id,
  name,
  type: 'All Grain',
  batch_size: 20,
  est_abv: 5,
  ...(beverage_type ? { beverage_type } : {}),
})
const batch = (id: string, batch_name: string, beverage_type?: string) => ({
  id,
  batch_name,
  status: 'fermenting',
  batch_size: 20,
  brew_date: '2026-11-10',
  created_at: '2026-11-10T00:00:00Z',
  ...(beverage_type ? { beverage_type } : {}),
})

const PAGES = [
  {
    name: '/recipes',
    page: RecipesPage,
    path: '/recipes',
    storage: 'hoppybrew_viewmode_recipes-beverage-type',
    noun: 'recipes',
    beerOnly: [recipe(1, 'Pale Ale', 'beer'), recipe(2, 'Old Stout')],
    mixed: [recipe(1, 'Pale Ale', 'beer'), recipe(2, 'Old Stout'), recipe(3, 'Dry Cider', 'cider')],
  },
  {
    name: '/batches',
    page: BatchesPage,
    path: '/batches',
    storage: 'hoppybrew_viewmode_batches-beverage-type',
    noun: 'batches',
    beerOnly: [batch('1', 'Pale Ale #1', 'beer'), batch('2', 'Old Stout #1')],
    mixed: [batch('1', 'Pale Ale #1', 'beer'), batch('2', 'Old Stout #1'), batch('3', 'Dry Cider #1', 'cider')],
  },
]

describe.each(PAGES)('$name', ({ page, path, storage, noun, beerOnly, mixed }) => {
  it('shows no beverage filter and no badge while everything is beer', async () => {
    rows[path] = beerOnly
    const list = await open(page)

    expect(count(list)).toBe(`2 of 2 ${noun}`)
    expect(filterOf(list).exists()).toBe(false)
    expect(badges(list)).toEqual([])
    expect(list.text()).not.toContain('Beer')
    expect(list.text()).not.toContain('All beverages')
  })

  it('shows neither while everything is cider', async () => {
    rows[path] = mixed.slice(2)
    const list = await open(page)

    expect(filterOf(list).exists()).toBe(false)
    expect(badges(list)).toEqual([])
  })

  it('offers the types in use and badges every row once there are two', async () => {
    rows[path] = mixed
    const list = await open(page)

    expect(filterOf(list).findAll('option:not([hidden])').map((o) => o.text())).toEqual([
      'All beverages',
      'Beer',
      'Cider',
    ])
    expect(count(list)).toBe(`3 of 3 ${noun}`)
    expect(badges(list).sort()).toEqual(['Beer', 'Beer', 'Cider'])
  })

  it('narrows the list to one type, and remembers it', async () => {
    rows[path] = mixed
    const list = await open(page)

    await choose(list, 'cider')

    expect(count(list)).toBe(`1 of 3 ${noun}`)
    expect(badges(list)).toEqual(['Cider'])
    expect(list.text()).toContain('Dry Cider')
    expect(list.text()).not.toContain('Pale Ale')
    expect(localStorage.getItem(storage)).toBe('cider')

    await choose(list, 'beer')
    expect(count(list)).toBe(`2 of 3 ${noun}`)
    expect(badges(list)).toEqual(['Beer', 'Beer'])
  })

  it('is cleared by the page\'s Clear filters', async () => {
    rows[path] = mixed
    const list = await open(page)
    await choose(list, 'cider')

    await list.get('[data-testid="list-search"]').setValue('nothing is called this')
    await flushPromises()
    await list.get('[data-testid="list-clear-filters"]').trigger('click')
    await flushPromises()

    expect(count(list)).toBe(`3 of 3 ${noun}`)
    expect((filterOf(list).element as HTMLSelectElement).value).toBe('all')
  })
})

describe('/batches in card view', () => {
  it('passes the cards whether to show the type', async () => {
    rows['/batches'] = PAGES[1].mixed
    useViewMode('batches', 'cards').value = 'cards'
    const list = await open(BatchesPage)

    expect(list.findAllComponents(BatchCard)).toHaveLength(3)
    expect(badges(list).sort()).toEqual(['Beer', 'Beer', 'Cider'])
  })

  it('shows no type on the cards of a beer-only list', async () => {
    rows['/batches'] = PAGES[1].beerOnly
    useViewMode('batches', 'cards').value = 'cards'
    const list = await open(BatchesPage)

    expect(list.findAllComponents(BatchCard)).toHaveLength(2)
    expect(badges(list)).toEqual([])
  })
})

describe('the tiles above /batches', () => {
  it('count what the list below them holds', async () => {
    rows['/batches'] = PAGES[1].mixed
    const list = await open(BatchesPage)
    const tiles = () =>
      Object.fromEntries(list.findAllComponents(ListStatCard).map((tile) => [tile.props('label'), tile.props('value')]))

    expect(tiles()).toMatchObject({ Fermenting: 3, Total: 3 })
    await choose(list, 'cider')
    expect(tiles()).toMatchObject({ Fermenting: 1, Total: 1 })
  })
})
