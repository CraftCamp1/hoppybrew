/**
 * The references list asks no third party for anything (#372).
 *
 * Each row used to render `favicon_url` in an `<img>`. For most rows that is
 * Google's favicon service with the reference's own address in the query
 * string -- so opening `/references` told Google, from the brewer's browser,
 * every link in a self-hosted reference list. The rest pointed at the saved
 * sites themselves. The list now shows the bundled globe glyph and renders no
 * remote image at all.
 *
 * jsdom does not load images, so what is checkable here is what would have
 * caused the request: an element with a remote `src`. There must be none, in
 * either view, whatever the stored `favicon_url` says.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useViewMode } from '@/composables/useViewMode'
import References from '@/pages/references/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

const REFERENCES = [
  {
    id: 1,
    name: 'Brewers Friend',
    url: 'https://www.brewersfriend.com/brewing-calculators/',
    description: 'Calculators',
    category: 'Tools',
    // What `fetch_favicon` stores when the site has no icon of its own; the
    // browser is redirected from here to t0.gstatic.com/faviconV2?...&url=...
    favicon_url: 'http://www.google.com/s2/favicons?domain=www.brewersfriend.com',
  },
  {
    id: 2,
    name: 'A private wiki',
    url: 'https://wiki.example.org/brewing/water',
    description: 'Water notes',
    category: 'Notes',
    favicon_url:
      'https://t0.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&url=https://wiki.example.org&size=16',
  },
  {
    id: 3,
    name: 'BJCP',
    url: 'https://www.bjcp.org/style/2021/beer/',
    description: 'Style guidelines',
    category: 'Styles',
    // The site's own icon: still somebody else's server.
    favicon_url: 'https://www.bjcp.org/favicon.ico',
  },
  {
    id: 4,
    name: 'No icon stored',
    url: 'https://example.com/',
    description: '',
    category: '',
    favicon_url: '',
  },
]

const STUBS: Record<string, any> = {
  Icon: {
    name: 'Icon',
    props: ['name'],
    template: '<span class="icon" :data-icon="name" />',
  },
  NuxtLink: { name: 'NuxtLink', template: '<a><slot /></a>' },
  XMLImportReferenceDialog: { template: '<div />' },
  XMLExportReferenceDialog: { template: '<div />' },
}

let wrapper: VueWrapper<any> | null = null
let fetched: string[] = []

async function mountList(mode: 'table' | 'cards') {
  wrapper = mount(References, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  wrapper.vm.viewMode = mode
  await flushPromises()
  return wrapper
}

/** Every address the rendered page would make the browser load. */
const remoteAddresses = (page: VueWrapper<any>) =>
  page
    .findAll('[src], [srcset], link[href], [style*="url("]')
    .map((el) => el.attributes('src') || el.attributes('srcset') || el.attributes('href') || el.attributes('style') || '')
    .filter((value) => /^(https?:)?\/\//.test(value) || /url\(/.test(value))

beforeEach(() => {
  fetched = []
  localStorage.clear()
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn() }))
  // The same shape the recipe page specs give `useApi`: a relative /api base.
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => {
      const withSlash = p.startsWith('/') ? p : `/${p}`
      return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
    },
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      fetched.push(typeof input === 'string' ? input : String(input))
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => REFERENCES,
      } as unknown as Response
    })
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe.each(['table', 'cards'] as const)('the references list, %s view', (mode) => {
  it('lists every reference', async () => {
    const page = await mountList(mode)
    for (const reference of REFERENCES) {
      expect(page.text()).toContain(reference.name)
    }
  })

  it('renders no image and no remote address for any row', async () => {
    const page = await mountList(mode)

    expect(page.findAll('img')).toHaveLength(0)
    expect(remoteAddresses(page)).toEqual([])
    expect(page.html()).not.toMatch(/gstatic|google\.com|favicon/i)
  })

  it('shows the same bundled glyph on every row instead', async () => {
    const page = await mountList(mode)
    const icons = page.findAll('[data-testid="reference-icon"]')

    expect(icons).toHaveLength(REFERENCES.length)
    for (const icon of icons) {
      expect(icon.attributes('data-icon')).toBe('lucide:globe')
    }
  })

  it('talks to the app API and to nothing else', async () => {
    await mountList(mode)

    expect(fetched.length).toBeGreaterThan(0)
    for (const url of fetched) {
      expect(url, 'a request left for another host').toMatch(
        /^\/api\//
      )
    }
  })
})

/**
 * The list was not the only place: an unused `ReferenceCard` component still
 * put `favicon_url` in an `<img>`, one import away from sending the same
 * requests. It is gone; this keeps any template from doing it again.
 */
describe('every template in the app', () => {
  const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

  const vueFiles = (directory: string): string[] =>
    readdirSync(join(frontendRoot, directory), { withFileTypes: true }).flatMap(
      (entry) => {
        const path = join(directory, entry.name)
        if (entry.isDirectory()) return vueFiles(path)
        return entry.name.endsWith('.vue') ? [path] : []
      }
    )

  const files = ['components', 'pages', 'layouts'].flatMap(vueFiles)

  it('is scanned (the file list is not empty)', () => {
    expect(files.length).toBeGreaterThan(50)
  })

  it('never uses a stored favicon address as an image source', () => {
    const offenders = files.filter((file) =>
      /\bsrc(set)?="[^"]*favicon_url/.test(
        readFileSync(join(frontendRoot, file), 'utf8')
      )
    )
    expect(offenders).toEqual([])
  })
})

// Release phase 4 (M1): a reference's address can come from an imported XML
// file. Only a web address may become a link, or be opened by "Visit".
describe.each(['table', 'cards'] as const)('a reference whose address is a script, %s view', (mode) => {
  const PLANTED = {
    id: 9,
    name: 'Planted',
    url: 'javascript:alert(document.cookie)',
    description: '',
    category: '',
    favicon_url: '',
  }

  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => [REFERENCES[0], PLANTED],
      }) as unknown as Response),
    )
  })

  it('is never put into an href', async () => {
    const page = await mountList(mode)
    expect(page.text()).toContain('Planted')
    expect(page.html()).not.toContain('href="javascript:')
  })

  it('is never opened', async () => {
    const open = vi.fn()
    vi.stubGlobal('open', open)
    const page = await mountList(mode)
    page.vm.openUrl(PLANTED.url)
    expect(open).not.toHaveBeenCalled()
    page.vm.openUrl(REFERENCES[0].url)
    expect(open).toHaveBeenCalledWith(REFERENCES[0].url, '_blank', 'noopener,noreferrer')
  })
})

