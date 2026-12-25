/**
 * The beer-style list's composables (#66), split out of
 * pages/beer-styles/index.vue: the list and its filters, the selection and
 * CSV export, the CSV import and the scraper refresh. Each runs inside a tiny
 * host component with `fetch` stubbed, so the requests are the real ones.
 */
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

import { useBeerStyleBrowser } from '@/composables/useBeerStyleBrowser'
import { useBeerStyleImport } from '@/composables/useBeerStyleImport'
import { useBeerStyleRefresh } from '@/composables/useBeerStyleRefresh'
import { useBeerStyleSelection } from '@/composables/useBeerStyleSelection'
import { useToast } from '@/composables/useToast'
import { TOO_LARGE_MESSAGE } from '@/composables/useApi'
import {
  fileTooLargeMessage,
  requestTooLargeMessage,
  resetUploadLimits,
} from '@/composables/useUploadLimits'
import { beerStylesCsv, styleSourceNameFor } from '@/composables/beerStyleList'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: any }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>

const STYLES = [
  { id: 1, name: 'American IPA', subcategory: 'IPA', guideline_source_id: 1, abv_min: 5.5 },
  { id: 2, name: 'Irish Stout', subcategory: 'Irish Beer', guideline_source_id: 2, abv_min: 4 },
]
const SOURCES = [{ id: 1, name: 'BJCP 2021', abbreviation: 'BJCP' }, { id: 2, name: 'Brewers Association', abbreviation: 'BA' }]

beforeEach(() => {
  sent = []
  replies = []
  resetUploadLimits()
  useToast().clear()
  specGlobals.fetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: [] as unknown[] }
    // The upload-limits lookup is not a request the tests count.
    if (!url.endsWith('/upload-limits')) {
      sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    }
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: '',
      json: async () => {
        // `body: undefined` is a reply that is not JSON (a proxy's HTML page).
        if (i >= 0 && reply.body === undefined) throw new SyntaxError('Unexpected token <')
        return reply.body ?? null
      },
    }
  })
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  useToast().clear()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('useBeerStyleBrowser', () => {
  it('loads the styles and sources and filters them', async () => {
    replies.push({ method: 'GET', path: '/beer-styles', status: 200, body: STYLES })
    replies.push({ method: 'GET', path: '/style-guideline-sources', status: 200, body: SOURCES })
    const b = withSetup(() => useBeerStyleBrowser())
    await Promise.all([b.fetchBeerStyles(), b.fetchGuidelineSources()])
    expect(b.loading.value).toBe(false)
    expect(b.filteredStyles.value.map((s) => s.id)).toEqual([1, 2])
    expect(b.uniqueCategories.value).toEqual(['IPA', 'Irish Beer'])
    expect(b.getSourceName(2)).toBe('Brewers Association')
    expect(b.getSourceAbbr(2)).toBe('BA')

    b.filterBySource(2)
    expect(b.filteredStyles.value.map((s) => s.id)).toEqual([2])
    b.filterBySource(null)
    expect(b.selectedSource.value).toBe(2)

    b.toggleSort('abv')
    expect([b.sortBy.value, b.sortOrder.value]).toEqual(['abv', 'asc'])
    b.toggleSort('abv')
    expect(b.sortOrder.value).toBe('desc')
    b.clearFilters()
    expect([b.selectedSource.value, b.sortBy.value, b.sortOrder.value]).toEqual(['all', 'name', 'asc'])
  })

  it('shows why the styles did not load', async () => {
    replies.push({ method: 'GET', path: '/beer-styles', status: 500, body: {} })
    const b = withSetup(() => useBeerStyleBrowser())
    await b.fetchBeerStyles()
    expect(b.error.value).toBe('Failed to fetch styles')
  })
})

describe('useBeerStyleSelection', () => {
  it('selects, selects all, and clears when the list changes', async () => {
    const list = ref<any[]>(STYLES)
    const s = withSetup(() => useBeerStyleSelection(list, () => 'BJCP'))
    s.toggleStyleSelection(1)
    expect(s.isStyleSelected(1)).toBe(true)
    expect(s.selectAll.value).toBe(false)
    s.toggleStyleSelection(2)
    expect(s.selectAll.value).toBe(true)
    s.toggleSelectAll()
    expect(s.selectedStyles.value.size).toBe(0)
    s.toggleSelectAll()
    expect(s.selectedStyles.value.size).toBe(2)
    list.value = [STYLES[0]]
    await nextTick()
    expect(s.selectedStyles.value.size).toBe(0)
    expect(s.selectAll.value).toBe(false)
  })

  it('downloads the selected styles as CSV', async () => {
    const clicks: Array<{ download: string; href: string }> = []
    const blobs: string[] = []
    // jsdom's Blob cannot be read back; this one keeps what it was given.
    vi.stubGlobal('Blob', class { constructor(parts: string[]) { blobs.push(parts.join('')) } })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push({ download: this.download, href: this.href })
    })
    ;(URL as any).createObjectURL = vi.fn(() => 'blob:x')
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-10T08:00:00Z'))
    const s = withSetup(() => useBeerStyleSelection(ref<any[]>(STYLES), (id) => (id === 2 ? 'BA' : 'BJCP')))
    s.exportSelectedToCsv()
    expect(clicks).toEqual([])
    s.toggleStyleSelection(2)
    s.exportSelectedToCsv()
    expect(clicks[0].download).toBe('styles_selected_2026-12-10.csv')
    // Quoted only when a field needs it; no description is an empty field (#548).
    // Then the category, the drink (none on this row) and the link.
    expect(blobs[0].split('\n')[1]).toBe('2,Irish Stout,,BA,4,,,,,,,,,,,,,Irish Beer,,')
    s.exportToCsv()
    expect(clicks[1].download).toBe('styles_2026-12-10.csv')
    expect(s.exporting.value).toBe(false)
  })
})

describe('useBeerStyleImport', () => {
  const file = (text: string) => ({ name: 'styles.csv', text: async () => text }) as unknown as File

  it('asks for a file first', async () => {
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    expect(i.showImportDialog.value).toBe(true)
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('Please select a CSV file')
    expect(sent).toEqual([])
  })

  it('imports, closes, reloads and says how many', async () => {
    const reloaded = vi.fn(async () => {})
    const i = withSetup(() => useBeerStyleImport(reloaded))
    i.handleImportClick()
    i.importFile.value = file('name,abv_min\nAgent Lager,4.5\n')
    await i.handleImportConfirm()
    expect(sent[0].url).toContain('/beer-styles/bulk-import')
    expect(sent[0].body).toEqual({ styles: [{ name: 'Agent Lager', abv_min: 4.5 }], source_name: 'CSV Import' })
    expect(i.showImportDialog.value).toBe(false)
    expect(reloaded).toHaveBeenCalledOnce()
    expect(useToast().toasts.value.map((t) => t.message)).toEqual(['Imported 1 style.'])
    expect(i.importing.value).toBe(false)
  })

  it('re-imports its own export without adding a single style (#550)', async () => {
    // The server's side of POST /beer-styles/bulk-import, as the backend does
    // it: find or create the source by name, then match a style in it by name
    // (case and spacing ignored) and update it, else add one.
    const sources = [...SOURCES]
    const db = [
      { ...STYLES[0], style_code: '21A', ibu_min: 40, ibu_max: 70 },
      { ...STYLES[1], style_code: null, ibu_min: 25, ibu_max: 45 },
      { id: 3, name: 'Gose', guideline_source_id: 2, ibu_min: 7.5, ibu_max: 12 },
    ]
    const key = (name: string) => name.toLowerCase().split(/\s+/).filter(Boolean).join(' ')
    specGlobals.fetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const body = JSON.parse(String(init.body))
      sent.push({ method: String(init.method), url: String(input), body })
      let source = sources.find((s) => s.name === body.source_name)
      if (!source) {
        source = { id: sources.length + 1, name: body.source_name, abbreviation: '' }
        sources.push(source)
      }
      for (const item of body.styles) {
        const existing = db.find((s) => s.guideline_source_id === source!.id && key(s.name) === key(item.name))
        if (existing) Object.assign(existing, item)
        else db.push({ ...item, id: db.length + 1, guideline_source_id: source.id })
      }
      return { ok: true, status: 200, statusText: 'OK', json: async () => ({}) }
    })

    const exported = beerStylesCsv(db, (id) => styleSourceNameFor(sources, id))
    const before = db.map((s) => s.id)

    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = file(exported)
    await i.handleImportConfirm()

    expect(i.importError.value).toBeNull()
    expect(sent.map((s) => s.body.source_name)).toEqual(['BJCP 2021', 'Brewers Association'])
    expect(db.map((s) => s.id)).toEqual(before)
    expect(sources.map((s) => s.name)).toEqual(['BJCP 2021', 'Brewers Association'])
    expect(db.find((s) => s.name === 'Gose')).toMatchObject({ ibu_min: 7.5, ibu_max: 12 })
  })

  it('says which sources were imported when a later one is refused (#550)', async () => {
    const reloaded = vi.fn(async () => {})
    replies.push({ method: 'POST', path: '/beer-styles/bulk-import', status: 200, body: {} })
    replies.push({ method: 'POST', path: '/beer-styles/bulk-import', status: 422, body: { detail: 'No.' } })
    const i = withSetup(() => useBeerStyleImport(reloaded))
    i.handleImportClick()
    i.importFile.value = file('Name,Source\nA,BJCP 2021\nB,Brewers Association\n')
    await i.handleImportConfirm()

    expect(sent).toHaveLength(2)
    expect(i.importError.value).toBe('No. Imported: BJCP 2021. Not imported: Brewers Association.')
    expect(i.showImportDialog.value).toBe(true)
    expect(reloaded).toHaveBeenCalledOnce()
  })

  const MB = 1024 * 1024
  const LIMITS = {
    attachment: 20 * MB,
    xml_import: 10 * MB,
    brewfather_import: 20 * MB,
    supplier_import: 5 * MB,
    supplier_import_rows: 10000,
    json_body: MB,
    bulk_import_json: 10 * MB,
  }
  const sized = (text: string, size: number) =>
    ({ name: 'styles.csv', size, text: async () => text }) as unknown as File

  it('refuses a file past the bulk import cap without reading or sending it (#554)', async () => {
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: { ...LIMITS, bulk_import_json: 64 } })
    const text = vi.fn(async () => 'name\nA\n')
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = { name: 'styles.csv', size: 65, text } as unknown as File
    await i.handleImportConfirm()

    expect(i.importError.value).toBe(fileTooLargeMessage(64))
    expect(text).not.toHaveBeenCalled()
    expect(sent).toEqual([])
    expect(i.showImportDialog.value).toBe(true)
    expect(i.importing.value).toBe(false)
  })

  it('refuses before sending anything when the JSON for one source is past the cap (#554)', async () => {
    // The file fits, but the JSON sent for it repeats every column name; the
    // first source fits and must not be sent on its own either.
    const csv = 'Name,Source,Description\nA,BJCP 2021,x\n' + `B,Brewers Association,${'d'.repeat(200)}\n`
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: { ...LIMITS, bulk_import_json: 150 } })
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = sized(csv, 120)
    await i.handleImportConfirm()

    expect(i.importError.value).toBe(requestTooLargeMessage(150))
    expect(sent).toEqual([])
  })

  it('imports a file that fits the cap', async () => {
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: LIMITS })
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = sized('name\nAgent Lager\n', 18)
    await i.handleImportConfirm()

    expect(sent.map((s) => s.url)).toEqual([expect.stringContaining('/beer-styles/bulk-import')])
    expect(i.importError.value).toBeNull()
    expect(i.showImportDialog.value).toBe(false)
  })

  it("shows the server's 413 sentence", async () => {
    replies.push({
      method: 'POST',
      path: '/beer-styles/bulk-import',
      status: 413,
      body: { detail: 'Request too large. The maximum size is 10 MB.' },
    })
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = file('name\nA\n')
    await i.handleImportConfirm()

    expect(i.importError.value).toBe('Request too large. The maximum size is 10 MB.')
  })

  it('says the file is too large for a proxy 413 with no sentence, not "Import failed" (#554)', async () => {
    replies.push({ method: 'POST', path: '/beer-styles/bulk-import', status: 413, body: undefined })
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = file('name\nA\n')
    await i.handleImportConfirm()

    expect(i.importError.value).toBe(TOO_LARGE_MESSAGE)
    expect(i.showImportDialog.value).toBe(true)
  })

  it('keeps "Import failed" for other refusals with no sentence', async () => {
    replies.push({ method: 'POST', path: '/beer-styles/bulk-import', status: 500, body: undefined })
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = file('name\nA\n')
    await i.handleImportConfirm()

    expect(i.importError.value).toBe('Import failed')
  })

  it('keeps the dialog open with the reason when the file is no good', async () => {
    const i = withSetup(() => useBeerStyleImport(async () => {}))
    i.handleImportClick()
    i.importFile.value = file('name\n')
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('CSV file must have at least a header and one data row')
    expect(i.showImportDialog.value).toBe(true)
    i.closeImportDialog()
    expect([i.showImportDialog.value, i.importFile.value, i.importError.value]).toEqual([false, null, null])
  })
})

describe('useBeerStyleRefresh', () => {
  it('queues a run, polls every 3 s until it succeeds, then reloads', async () => {
    vi.useFakeTimers()
    const reloaded = vi.fn(async () => {})
    replies.push({ method: 'POST', path: '/refresh-beer-styles', status: 202, body: { id: 7, status: 'queued' } })
    replies.push({ method: 'GET', path: '/refresh-beer-styles/status', status: 200, body: { id: 7, status: 'queued' } })
    replies.push({ method: 'GET', path: '/refresh-beer-styles/status', status: 200, body: { id: 7, status: 'running' } })
    replies.push({
      method: 'GET', path: '/refresh-beer-styles/status', status: 200,
      body: { id: 7, status: 'success', imported_count: 1, total_count: 3 },
    })
    const r = withSetup(() => useBeerStyleRefresh(reloaded))
    await r.triggerRefresh()
    expect(r.refreshInProgress.value).toBe(true)
    await vi.advanceTimersByTimeAsync(3000)
    expect(r.refreshRun.value?.status).toBe('running')
    expect(reloaded).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(3000)
    expect(r.refreshRun.value?.status).toBe('success')
    expect(r.refreshSummary.value).toBe('1 added · 3 styles in total')
    expect(r.refreshInProgress.value).toBe(false)
    expect(reloaded).toHaveBeenCalledOnce()
    await vi.advanceTimersByTimeAsync(9000)
    expect(sent.filter((s) => s.url.includes('/status'))).toHaveLength(3)
  })

  it('reloads after a failed run too: it may have loaded what needs no download', async () => {
    vi.useFakeTimers()
    const reloaded = vi.fn(async () => {})
    replies.push({ method: 'POST', path: '/refresh-beer-styles', status: 202, body: { id: 8, status: 'queued' } })
    replies.push({ method: 'GET', path: '/refresh-beer-styles/status', status: 200, body: { id: 8, status: 'queued' } })
    replies.push({
      method: 'GET', path: '/refresh-beer-styles/status', status: 200,
      body: { id: 8, status: 'failed', imported_count: 16, total_count: 16, error_message: 'Max retries exceeded' },
    })
    const r = withSetup(() => useBeerStyleRefresh(reloaded))
    await r.triggerRefresh()
    await vi.advanceTimersByTimeAsync(3000)
    expect(r.refreshRun.value?.status).toBe('failed')
    expect(r.refreshInProgress.value).toBe(false)
    expect(reloaded).toHaveBeenCalledOnce()
  })

  it('says so when the refresh cannot be queued', async () => {
    replies.push({ method: 'POST', path: '/refresh-beer-styles', status: 409, body: {} })
    const r = withSetup(() => useBeerStyleRefresh(async () => {}))
    await r.triggerRefresh()
    expect(r.refreshInProgress.value).toBe(false)
    expect(useToast().toasts.value.map((t) => t.message)).toEqual(['Failed to start the style refresh'])
  })
})
