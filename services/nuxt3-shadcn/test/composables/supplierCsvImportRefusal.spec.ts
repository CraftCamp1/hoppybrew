/**
 * A refused supplier CSV import says why (upload caps).
 *
 * The backend caps the file (MAX_SUPPLIER_IMPORT_SIZE) and its row count
 * (MAX_SUPPLIER_IMPORT_ROWS) with a 413 whose `detail` is a sentence. The
 * composable used to swallow every failure into the page-wide `error` and
 * resolve `null`, so the product page's import dialog closed as if it had
 * worked. It now rejects with the server's sentence, and a 413 with no
 * sentence (a proxy's HTML page) still says the file is too large.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { TOO_LARGE_MESSAGE, uploadRefusalMessage } from '@/composables/useApi'
import { useProductCsvImport } from '@/composables/useProductCsv'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

const file = new File(['name,url\n'], 'products.csv', { type: 'text/csv' })

const answerWith = (status: number, body?: unknown) =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({
      ok: status >= 200 && status < 300,
      status,
      statusText: '',
      json: async () => {
        if (body === undefined) throw new SyntaxError('Unexpected token <')
        return body
      },
    }))
  )

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useSupplierScraper().importCsv when the import is refused', () => {
  it("rejects with the server's 413 sentence and leaves the page error alone", async () => {
    const detail = 'File too large. The maximum size is 5 MB.'
    answerWith(413, { detail })
    const scraper = useSupplierScraper()

    await expect(scraper.importCsv(2, file)).rejects.toThrow(detail)
    expect(scraper.error.value).toBeNull()
    expect(scraper.loading.value).toBe(false)
  })

  it('says the file is too large when a 413 has no JSON body', async () => {
    answerWith(413)
    await expect(useSupplierScraper().importCsv(2, file)).rejects.toThrow(
      TOO_LARGE_MESSAGE
    )
  })

  it('reads a 422 field list as a sentence', async () => {
    answerWith(422, {
      detail: [{ loc: ['body', 'file'], msg: 'Field required', type: 'missing' }],
    })
    await expect(useSupplierScraper().importCsv(2, file)).rejects.toThrow(
      'File: Field required'
    )
  })

  it('falls back to its own sentence for a bodyless failure that is not a 413', async () => {
    answerWith(500)
    await expect(useSupplierScraper().importCsv(2, file)).rejects.toThrow(
      'Failed to import CSV'
    )
  })

  it("keeps the product page's import dialog open with the reason", async () => {
    const detail =
      'Too many rows. One import takes at most 10,000 products; split the file and import the parts one at a time.'
    answerWith(413, { detail })
    const { importCsv } = useSupplierScraper()
    const dialog = useProductCsvImport({ importCsv, reloadProducts: vi.fn() })
    dialog.handleImportClick()
    dialog.importSupplierId.value = 2
    dialog.importFile.value = file

    await dialog.handleImportConfirm()

    expect(dialog.showImportDialog.value).toBe(true)
    expect(dialog.importError.value).toBe(detail)
  })
})

describe('uploadRefusalMessage', () => {
  it("prefers the server's sentence, then a 413's own wording, then the fallback", () => {
    expect(uploadRefusalMessage(413, { detail: 'Too big' }, 'x')).toBe('Too big')
    expect(uploadRefusalMessage(413, {}, 'x')).toBe(TOO_LARGE_MESSAGE)
    expect(uploadRefusalMessage(400, {}, 'x')).toBe('x')
  })
})
