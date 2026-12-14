/**
 * The Brewfather import page's refusal message (#5).
 *
 * FastAPI answers a refused file (400) with `detail` as a sentence, but a
 * refused value (422) with `detail` as a list of per-field objects. The page
 * used to put `detail` straight into `new Error(...)`, so a 422 read
 * "[object Object]". It now reads both through `errorMessageFrom`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'

import BrewfatherImportPage from '@/pages/imports/brewfather.vue'
import { resetUploadLimits } from '@/composables/useUploadLimits'

let wrapper: VueWrapper | null = null

/** The server's caps (#554); the Brewfather one is what the page checks. */
const LIMITS = {
  attachment: 20 * 1024 * 1024,
  xml_import: 10 * 1024 * 1024,
  brewfather_import: 20 * 1024 * 1024,
  supplier_import: 5 * 1024 * 1024,
  supplier_import_rows: 10000,
  json_body: 1024 * 1024,
  bulk_import_json: 10 * 1024 * 1024,
}

/** Answer the import with `status`/`body`; `/upload-limits` with `limits`. */
const answerWith = (status: number, body: unknown, limits: unknown = LIMITS) =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      String(url).endsWith('/upload-limits')
        ? { ok: true, status: 200, statusText: '', json: async () => limits }
        : {
            ok: status >= 200 && status < 300,
            status,
            statusText: '',
            json: async () => body,
          }
    )
  )

const importCalls = () =>
  (globalThis.fetch as any).mock.calls.filter(([url]: [string]) =>
    String(url).endsWith('/api/imports/brewfather')
  )

async function importFile(content = '{}') {
  wrapper = mount(BrewfatherImportPage, {
    global: { stubs: { Icon: { template: '<i />' } } },
  })
  const input = wrapper.find('#brewfather-file')
  const file = new File([content], 'export.json', { type: 'application/json' })
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  const button = wrapper
    .findAll('button')
    .find((b) => b.text().includes('Import Brewfather Export'))!
  await button.trigger('click')
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  resetUploadLimits()
  vi.stubGlobal('definePageMeta', () => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the Brewfather import page when the import is refused', () => {
  it('shows a 422 field error as a sentence, not "[object Object]"', async () => {
    answerWith(422, {
      detail: [{ loc: ['body', 'file'], msg: 'Field required', type: 'missing' }],
    })
    const page = await importFile()

    expect(page.text()).toContain('Import failed')
    expect(page.text()).toContain('File: Field required')
    expect(page.text()).not.toContain('[object Object]')
  })

  it('shows a 400 sentence as it came', async () => {
    answerWith(400, { detail: 'Not a Brewfather export' })
    const page = await importFile()

    expect(page.text()).toContain('Not a Brewfather export')
  })

  it("shows the server's 413 sentence about the size limit", async () => {
    answerWith(413, { detail: 'File too large. The maximum size is 20 MB.' })
    const page = await importFile()

    expect(page.text()).toContain('File too large. The maximum size is 20 MB.')
  })

  it('says the file is too large when a 413 comes without a sentence', async () => {
    // A reverse proxy's 413 is an HTML page: nothing for errorMessageFrom.
    answerWith(413, {})
    const page = await importFile()

    expect(page.text()).toContain('The file is too large for the server to accept.')
    expect(page.text()).not.toContain('Failed to import Brewfather export')
  })

  it('falls back to its own sentence when the refusal says nothing', async () => {
    answerWith(500, {})
    const page = await importFile()

    expect(page.text()).toContain('Failed to import Brewfather export')
  })

  it('posts the file to the Brewfather import endpoint', async () => {
    answerWith(200, { message: 'Imported', stats: { recipes: 2 } })
    const page = await importFile()

    const [[url, init]] = importCalls()
    expect(url).toBe('http://localhost:8000/api/imports/brewfather')
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)
    expect(page.text()).toContain('Imported')
  })
})

describe('the Brewfather import page before it uploads (#554)', () => {
  it('refuses a file past the server cap without sending it', async () => {
    answerWith(200, { message: 'Imported' }, { ...LIMITS, brewfather_import: 1024 * 1024 })
    const page = await importFile('x'.repeat(1024 * 1024 + 1))

    expect(page.text()).toContain('File too large. The maximum size is 1 MB.')
    expect(importCalls()).toHaveLength(0)
  })

  it('sends a file right at the cap', async () => {
    answerWith(200, { message: 'Imported' }, { ...LIMITS, brewfather_import: 64 })
    const page = await importFile('x'.repeat(64))

    expect(importCalls()).toHaveLength(1)
    expect(page.text()).toContain('Imported')
  })

  it('still sends the file when the limits cannot be read', async () => {
    answerWith(200, { message: 'Imported' }, { detail: 'Not Found' })
    const page = await importFile('x'.repeat(4096))

    expect(importCalls()).toHaveLength(1)
    expect(page.text()).toContain('Imported')
  })
})
