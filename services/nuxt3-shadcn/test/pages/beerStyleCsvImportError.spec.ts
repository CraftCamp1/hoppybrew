/**
 * The beer-style CSV import's refusal message (#528).
 *
 * The bulk-import endpoint answers a refused style (422) with `detail` as a
 * list of per-field objects. The page put `detail` straight into
 * `new Error(...)`, so the import dialog read "[object Object]". It now reads
 * it through `errorMessageFrom`, as the Brewfather import does since #521.
 *
 * The page is mounted shallow: what is checked is the dialog's error state
 * (`importError`, the text its Alert shows), not the dialog itself.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'

import { useUserPreferences } from '@/composables/useUserPreferences'
import { useViewMode } from '@/composables/useViewMode'
import BeerStylesPage from '@/pages/beer-styles/index.vue'

const CSV = 'name,style_code,abv_min,abv_max\nAmerican IPA,21A,5.5,7.5\n'

let wrapper: VueWrapper<any> | null = null

/** Every read answers an empty list; the bulk import answers `reply`. */
const importAnswers = (status: number, body: unknown) =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const isImport = String(input).includes('/beer-styles/bulk-import')
      const reply = isImport ? { status, body } : { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: '',
        json: async () => reply.body,
      }
    })
  )

async function importCsv() {
  // The page's auto-imported components (Card, Dialog, ...) are not
  // registered here; they do not matter to the import, so quiet their warnings.
  wrapper = shallowMount(BeerStylesPage, { global: { config: { warnHandler: () => {} } } })
  await flushPromises()
  // jsdom's File has no `text()`; this is the part of one the page reads.
  wrapper.vm.importFile = { name: 'styles.csv', text: async () => CSV }
  await wrapper.vm.handleImportConfirm()
  await flushPromises()
  return wrapper.vm.importError as string | null
}

beforeEach(() => {
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useUserPreferences', useUserPreferences)
  vi.stubGlobal('useViewMode', useViewMode)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the beer-style CSV import when the import is refused', () => {
  it('shows a 422 field error as a sentence, not "[object Object]"', async () => {
    importAnswers(422, {
      detail: [
        {
          loc: ['body', 'styles', 0, 'abv_max'],
          msg: 'Input should be less than or equal to 20',
          type: 'less_than_equal',
        },
      ],
    })

    const message = await importCsv()

    expect(message).toContain('Input should be less than or equal to 20')
    expect(message).not.toContain('[object Object]')
  })

  it('shows a 400 sentence as it came', async () => {
    importAnswers(400, { detail: 'Source "CSV Import" is read-only' })

    expect(await importCsv()).toBe('Source "CSV Import" is read-only')
  })

  it('falls back to its own sentence when the refusal says nothing', async () => {
    importAnswers(500, {})

    expect(await importCsv()).toBe('Import failed')
  })

  it('sends the parsed styles to the bulk-import endpoint', async () => {
    importAnswers(200, { created: 1 })

    expect(await importCsv()).toBeNull()
    const [url, init] = (globalThis.fetch as any).mock.calls.find(([u]: [string]) =>
      String(u).includes('/beer-styles/bulk-import')
    )
    expect(url).toContain('/beer-styles/bulk-import')
    expect(JSON.parse(init.body)).toMatchObject({
      source_name: 'CSV Import',
      styles: [{ name: 'American IPA', style_code: '21A', abv_min: 5.5, abv_max: 7.5 }],
    })
  })
})
