/**
 * The list pages on the shared scaffold (#122).
 *
 * Each page keeps its own data and markup for the results, and now shows the
 * same header, search bar and loading / error / empty / no-match states as
 * the others. Pinned here per page: the heading and count, the state the page
 * is in for a given answer, and that a filter that hides everything offers to
 * clear itself. Plus the behaviour each page had before and must keep.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBatches } from '@/composables/useBatches'
import { useViewMode } from '@/composables/useViewMode'

import BatchesPage from '@/pages/batches/index.vue'
import MashPage from '@/pages/profiles/mash/index.vue'
import FermentationPage from '@/pages/profiles/fermentation/index.vue'
import ReferencesPage from '@/pages/references/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useBatches = useBatches
specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

// The pages lean on Nuxt's component auto-import; registered by hand here.
const components = {
  Badge, Button, Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle,
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
}
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to', 'href'], template: '<a :href="to || href"><slot /></a>' },
  BatchCard: { props: ['batch'], template: '<div class="batch-card">{{ batch.batch_name }}</div>' },
  OwnerBadge: true,
  BeerGlass: true,
  XMLImportReferenceDialog: true,
  XMLExportReferenceDialog: true,
}

type Answer = { status?: number; body: unknown }
let answers: Record<string, Answer> = {}
let requests: { url: string; method: string }[] = []

function answerWith(map: Record<string, unknown | Answer>) {
  answers = Object.fromEntries(
    Object.entries(map).map(([k, v]) => [
      k,
      v && typeof v === 'object' && 'body' in (v as object) ? (v as Answer) : { body: v },
    ])
  )
}

beforeEach(() => {
  requests = []
  answers = {}
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  vi.stubGlobal('confirm', () => true)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      requests.push({ url, method })
      const key = Object.keys(answers)
        .sort((a, b) => b.length - a.length)
        .find((k) => {
          const [m, path] = k.includes(' ') ? k.split(' ') : ['GET', k]
          return m === method && url.endsWith(path)
        })
      const answer = key ? answers[key] : { body: [] }
      const status = answer.status ?? 200
      return {
        ok: status < 400,
        status,
        statusText: status < 400 ? 'OK' : 'Error',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => answer.body,
        text: async () => JSON.stringify(answer.body),
      } as unknown as Response
    })
  )
})

let wrapper: VueWrapper | null = null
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

const has = (w: VueWrapper, id: string) => w.find(`[data-testid="${id}"]`).exists()
const search = async (w: VueWrapper, text: string) => {
  await w.get('[data-testid="list-search"]').setValue(text)
  await flushPromises()
}

const BATCHES = [
  { id: '1', batch_name: 'Citrus IPA #1', status: 'fermenting', batch_size: 20, brew_date: '2026-11-10' },
  { id: '2', batch_name: 'Garden Pils #1', status: 'planning', batch_size: 20, brew_date: '2026-11-12' },
  { id: '3', batch_name: 'Night Stout #1', status: 'fermenting', batch_size: 20, brew_date: '2026-11-14' },
]

describe('/batches', () => {
  it('has the shared header with the count and the two actions', async () => {
    answerWith({ '/batches': BATCHES })
    const page = await open(BatchesPage)

    expect(has(page, 'list-page')).toBe(true)
    expect(page.get('h1').text()).toBe('Batches')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('3 of 3 batches')
    const actions = page.get('[data-testid="list-page-actions"]').text()
    expect(actions).toContain('Timeline')
    expect(actions).toContain('New Batch')
  })

  it('filters by a status tile, and the same tile clears it again', async () => {
    answerWith({ '/batches': BATCHES })
    const page = await open(BatchesPage)
    const tile = () =>
      page.findAll('[data-testid="list-stat"]').find((t) => t.text().includes('Fermenting'))!

    expect(tile().element.tagName).toBe('BUTTON')
    await tile().trigger('click')
    expect(page.findAll('.batch-card').map((c) => c.text())).toEqual(['Night Stout #1', 'Citrus IPA #1'])
    expect(tile().attributes('aria-pressed')).toBe('true')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 of 3 batches')

    await tile().trigger('click')
    expect(page.findAll('.batch-card')).toHaveLength(3)
  })

  it('offers Clear filters when the search matches nothing', async () => {
    answerWith({ '/batches': BATCHES })
    const page = await open(BatchesPage)

    await search(page, 'porter')
    expect(has(page, 'list-no-matches')).toBe(true)
    expect(page.findAll('.batch-card')).toHaveLength(0)

    await page.get('[data-testid="list-clear-filters"]').trigger('click')
    await flushPromises()
    expect(page.findAll('.batch-card')).toHaveLength(3)
  })

  it('shows the empty state, with Create First Batch, when there are none', async () => {
    answerWith({ '/batches': [] })
    const page = await open(BatchesPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No batches yet')
    expect(page.get('[data-testid="list-empty"]').text()).toContain('Create First Batch')
    expect(has(page, 'list-no-matches')).toBe(false)
  })

  it('shows the error, and no stats, when the list cannot be read', async () => {
    answerWith({ '/batches': { status: 500, body: { detail: 'Database down' } } })
    const page = await open(BatchesPage)

    expect(has(page, 'list-error')).toBe(true)
    expect(has(page, 'list-stat')).toBe(false)
  })

  it('keeps the table view with every row', async () => {
    answerWith({ '/batches': BATCHES })
    const page = await open(BatchesPage)
    await page.get('[data-testid="list-view-table"]').trigger('click')

    expect(page.findAll('tbody tr')).toHaveLength(3)
  })
})

const MASH = [
  { id: '1', name: 'Single Infusion 66C', grain_temp: 20, sparge_temp: 76, ph: 5.4, notes: 'Pale ales' },
  { id: '2', name: 'Step Mash Lager', grain_temp: 18, sparge_temp: 77, ph: 5.3, notes: '' },
]

/** Radix opens and closes a dialog on timers. */
const settleDialog = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

describe('/profiles/mash', () => {
  it('lists the profiles under the shared header', async () => {
    answerWith({ '/mash': MASH })
    const page = await open(MashPage)

    expect(page.get('h1').text()).toBe('Mash Profiles')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 of 2 profiles')
    expect(page.findAll('tbody tr')).toHaveLength(2)
  })

  it('searches by name and notes', async () => {
    answerWith({ '/mash': MASH })
    const page = await open(MashPage)

    await search(page, 'pale')
    expect(page.findAll('tbody tr').map((r) => r.text())).toEqual([expect.stringContaining('Single Infusion')])
  })

  it('keeps the list on screen when a delete fails, with the reason above it', async () => {
    answerWith({ '/mash': MASH, 'DELETE /mash/1': { status: 409, body: { detail: 'Used by a recipe' } } })
    const page = await open(MashPage)

    const del = page.findAll('button').find((b) => b.text() === 'Delete')!
    await del.trigger('click')
    await settleDialog()
    // Asked in the app's own dialog (#709).
    const asked = document.body.querySelector<HTMLElement>('[role="alertdialog"]')!
    ;[...asked.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Delete')!.click()
    await settleDialog()

    expect(page.get('[role="alert"]').text()).toContain('Used by a recipe')
    expect(page.findAll('tbody tr')).toHaveLength(2)
    expect(has(page, 'list-error')).toBe(false)
  })

  it('shows the empty state with its first-profile link', async () => {
    answerWith({ '/mash': [] })
    const page = await open(MashPage)

    const empty = page.get('[data-testid="list-empty"]')
    expect(empty.text()).toContain('No Mash Profiles Yet')
    expect(empty.get('a').attributes('href')).toBe('/profiles/mash/newMash')
  })
})

describe('/profiles/fermentation', () => {
  const PROFILES = [
    { id: 1, name: 'Ale 18C', description: 'Standard ale', is_pressurized: false, is_template: false, steps: [{ duration_days: 10 }] },
    { id: 2, name: 'Lager Pressure', description: 'Pressurised lager', is_pressurized: true, is_template: true, steps: [] },
  ]

  it('lists the profiles under the shared header', async () => {
    answerWith({ '/fermentation-profiles': PROFILES })
    const page = await open(FermentationPage)

    expect(page.get('h1').text()).toBe('Fermentation Profiles')
    expect(page.findAll('tbody tr')).toHaveLength(2)
    expect(page.text()).toContain('10 days')
  })

  it('shows the empty state rather than an empty table', async () => {
    answerWith({ '/fermentation-profiles': [] })
    const page = await open(FermentationPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No fermentation profiles found')
    expect(page.find('table').exists()).toBe(false)
  })
})

describe('/references', () => {
  const REFS = [
    { id: 1, name: 'BJCP', url: 'https://bjcp.example', description: 'Styles', category: 'Styles', favicon_url: '' },
    { id: 2, name: 'How to Brew', url: 'https://htb.example', description: 'Learning', category: 'Learning', favicon_url: '' },
  ]

  it('filters by a category chip, and offers Clear filters when nothing matches', async () => {
    answerWith({ '/references': REFS })
    const page = await open(ReferencesPage)
    expect(page.get('h1').text()).toBe('References')

    const chip = page.findAll('button').find((b) => b.text() === 'Learning')!
    await chip.trigger('click')
    expect(chip.attributes('aria-pressed')).toBe('true')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('1 of 2 references')

    await search(page, 'bjcp')
    expect(has(page, 'list-no-matches')).toBe(true)
    await page.get('[data-testid="list-clear-filters"]').trigger('click')
    await flushPromises()
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 of 2 references')
  })

  it('keeps the link to the substitution table', async () => {
    answerWith({ '/references': REFS })
    const page = await open(ReferencesPage)
    expect(page.find('a[href="/references/substitutes"]').exists()).toBe(true)
  })
})

