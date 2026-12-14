/**
 * Upload screens check the file size before sending, and word a 413 (#554).
 *
 * Each screen asks `useUploadLimits` for its cap and refuses a file past it
 * with the backend's own sentence, without uploading it. The BeerXML and the
 * references imports also read a refused upload through
 * `uploadRefusalMessage`: they used to show "Import failed (HTTP 413)." and
 * "Failed to import references: {...}" (the raw JSON body).
 *
 * The Brewfather page has its own spec (brewfatherImportError.spec.ts).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import ImportReferenceDialog from '@/components/XML/ImportReferenceDialog.vue'
import XMLBeerCard from '@/components/XMLBeerCard.vue'
import { TOO_LARGE_MESSAGE } from '@/composables/useApi'
import { useProductCsvImport } from '@/composables/useProductCsv'
import { fileTooLargeMessage, resetUploadLimits } from '@/composables/useUploadLimits'
import ImportXML from '@/pages/ImportXML.vue'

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

/** `/upload-limits` answers `limits`; every other URL `status` and `body`. */
const answerWith = (status: number, body: unknown, limits: unknown = LIMITS) => {
  const fetch = vi.fn(async (url: string) =>
    String(url).endsWith('/upload-limits')
      ? { ok: true, status: 200, statusText: '', json: async () => limits }
      : {
          ok: status >= 200 && status < 300,
          status,
          statusText: '',
          json: async () => {
            if (body === undefined) throw new SyntaxError('Unexpected token <')
            return body
          },
        }
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

/** The requests that were not the limits lookup. */
const uploads = (fetch: ReturnType<typeof answerWith>) =>
  fetch.mock.calls.filter(([url]) => !String(url).endsWith('/upload-limits'))

let wrapper: VueWrapper | null = null

beforeEach(() => {
  resetUploadLimits()
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// --------------------------------------------------------------------------
// BeerXML import (pages/ImportXML.vue)
// --------------------------------------------------------------------------

const RECIPE_XML = `<?xml version="1.0"?>
<RECIPES><RECIPE><NAME>Capped Ale</NAME><NOTES>${'n'.repeat(500)}</NOTES></RECIPE></RECIPES>`

async function importBeerXml() {
  wrapper = mount(ImportXML, {
    global: {
      components: { XMLBeerCard },
      stubs: {
        Button: { template: '<button><slot /></button>' },
        NuxtLink: true,
        Icon: true,
      },
    },
  })
  const input = wrapper.get('input[type="file"]')
  const file = new File([RECIPE_XML], 'recipes.xml', { type: 'text/xml' })
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await vi.waitFor(() => expect(wrapper!.text()).toContain('Capped Ale'))
  await wrapper
    .findAll('label')
    .find((label) => label.text() === 'Capped Ale')!
    .get('input[type="checkbox"]')
    .setValue(true)
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('Import'))!
    .trigger('click')
  await flushPromises()
  return wrapper
}

describe('the BeerXML import page', () => {
  it('refuses ticked recipes past the XML cap without sending them', async () => {
    const fetch = answerWith(200, { imported_count: 1 }, { ...LIMITS, xml_import: 256 })
    const page = await importBeerXml()

    expect(page.text()).toContain(fileTooLargeMessage(256))
    expect(uploads(fetch)).toHaveLength(0)
  })

  it('sends them when they fit', async () => {
    const fetch = answerWith(200, { imported_count: 1, skipped_count: 0, errors: [] })
    const page = await importBeerXml()

    expect(uploads(fetch)).toHaveLength(1)
    expect(page.text()).toContain('Imported 1 recipe')
  })

  it("shows the server's 413 sentence", async () => {
    answerWith(413, { detail: 'File too large. The maximum size is 10 MB.' })
    const page = await importBeerXml()

    expect(page.text()).toContain('File too large. The maximum size is 10 MB.')
  })

  it('says the file is too large for a 413 without a sentence, not "HTTP 413"', async () => {
    answerWith(413, undefined)
    const page = await importBeerXml()

    expect(page.text()).toContain(TOO_LARGE_MESSAGE)
    expect(page.text()).not.toContain('HTTP 413')
  })

  it('keeps its own wording for other bodiless refusals', async () => {
    answerWith(500, undefined)
    const page = await importBeerXml()

    expect(page.text()).toContain('Import failed (HTTP 500).')
  })
})

// --------------------------------------------------------------------------
// references import (components/XML/ImportReferenceDialog.vue)
// --------------------------------------------------------------------------

const REFERENCES_XML = `<references><reference><name>Capped</name><url>http://x</url></reference></references>`

const DIALOG_STUBS = {
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogTrigger: { template: '<div><slot /></div>' },
  AlertDialogContent: { template: '<div><slot /></div>' },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<div><slot /></div>' },
  AlertDialogDescription: { template: '<div><slot /></div>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  AlertDialogCancel: { template: '<button data-cancel><slot /></button>' },
}

async function importReferences(content = REFERENCES_XML) {
  wrapper = mount(ImportReferenceDialog, { global: { stubs: DIALOG_STUBS } })
  const input = wrapper.get('input[type="file"]')
  const file = new File([content], 'refs.xml', { type: 'application/xml' })
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await wrapper.get('[data-testid="references-import"]').trigger('click')
  await flushPromises()
  return wrapper
}

describe('the references import dialog', () => {
  it('refuses a file past the XML cap without sending it', async () => {
    const fetch = answerWith(200, {}, { ...LIMITS, xml_import: 16 })
    const dialog = await importReferences()

    expect(dialog.get('[role="status"]').text()).toBe(fileTooLargeMessage(16))
    expect(uploads(fetch)).toHaveLength(0)
    expect(dialog.emitted('imported')).toBeUndefined()
  })

  it('sends a file that fits', async () => {
    const fetch = answerWith(200, {})
    const dialog = await importReferences()

    expect(uploads(fetch)).toHaveLength(1)
    expect(dialog.emitted('imported')).toHaveLength(1)
  })

  it("shows the server's 413 sentence, not its JSON body", async () => {
    answerWith(413, { detail: 'File too large. The maximum size is 10 MB.' })
    const dialog = await importReferences()

    expect(dialog.get('[role="status"]').text()).toBe(
      'File too large. The maximum size is 10 MB.'
    )
  })

  it('says the file is too large for a 413 without a sentence', async () => {
    answerWith(413, undefined)
    const dialog = await importReferences()

    expect(dialog.get('[role="status"]').text()).toBe(TOO_LARGE_MESSAGE)
  })
})

// --------------------------------------------------------------------------
// product CSV import dialog (pages/products, useProductCsvImport)
// --------------------------------------------------------------------------

describe('the product CSV import dialog', () => {
  it('refuses a file past the supplier import cap without sending it', async () => {
    answerWith(200, {}, { ...LIMITS, supplier_import: 8 })
    const importCsv = vi.fn()
    const dialog = useProductCsvImport({ importCsv, reloadProducts: vi.fn() })
    dialog.handleImportClick()
    dialog.importSupplierId.value = 2
    dialog.importFile.value = new File(['name,url\nMalt,x\n'], 'p.csv')

    await dialog.handleImportConfirm()

    expect(importCsv).not.toHaveBeenCalled()
    expect(dialog.importError.value).toBe(fileTooLargeMessage(8))
    expect(dialog.showImportDialog.value).toBe(true)
    expect(dialog.importing.value).toBe(false)
  })

  it('sends a file that fits', async () => {
    answerWith(200, {})
    const importCsv = vi.fn().mockResolvedValue({ imported: 1 })
    const dialog = useProductCsvImport({ importCsv, reloadProducts: vi.fn() })
    dialog.handleImportClick()
    dialog.importSupplierId.value = 2
    dialog.importFile.value = new File(['name,url\n'], 'p.csv')

    await dialog.handleImportConfirm()

    expect(importCsv).toHaveBeenCalledOnce()
    expect(dialog.showImportDialog.value).toBe(false)
  })
})
