/**
 * The scraper types come from the server (GET /suppliers/scraper-types), so a
 * plugin's scraper appears in the Configure Scraper list without a frontend
 * build. The helpers match a website to its type and label a type the server
 * does not have.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  scraperTypeForUrl,
  scraperTypeLabel,
  useScraperTypes,
  type ScraperTypeOption,
} from '@/composables/useScraperTypes'

const TYPES: ScraperTypeOption[] = [
  {
    name: 'example_shop',
    label: 'Example Homebrew Shop',
    kind: 'catalogue',
    default_config: { base_url: 'https://shop.example.com', rate_limit_seconds: 2 },
    hosts: ['shop.example.com'],
    source: 'built-in',
  },
  {
    name: 'made_up',
    label: 'Made-up Plugin Shop',
    kind: 'catalogue',
    default_config: { base_url: 'https://made-up.example.org', rate_limit_seconds: 9 },
    hosts: ['made-up.example.org'],
    source: 'a_plugin',
  },
]

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useScraperTypes', () => {
  it('loads the list from the server', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(TYPES), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const { scraperTypes, error, loadScraperTypes } = useScraperTypes()
    await loadScraperTypes()
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/suppliers/scraper-types',
      expect.objectContaining({ headers: { Accept: 'application/json' } })
    )
    expect(scraperTypes.value.map(t => t.name)).toEqual(['example_shop', 'made_up'])
    expect(error.value).toBeNull()
  })

  it('says so when the server refuses', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{"detail":"no"}', { status: 403 })))
    const { scraperTypes, error, loadScraperTypes } = useScraperTypes()
    await loadScraperTypes()
    expect(scraperTypes.value).toEqual([])
    expect(error.value).toBe('Could not load the scraper types (403)')
  })
})

describe('scraperTypeForUrl', () => {
  it('matches the host, with or without www. or a subdomain', () => {
    expect(scraperTypeForUrl(TYPES, 'https://shop.example.com/cat')?.name).toBe('example_shop')
    expect(scraperTypeForUrl(TYPES, 'https://www.made-up.example.org')?.name).toBe('made_up')
    expect(scraperTypeForUrl(TYPES, 'eu.shop.example.com')?.name).toBe('example_shop')
  })

  it('matches nothing for another host or no URL', () => {
    expect(scraperTypeForUrl(TYPES, 'https://notshop.example.com')).toBeUndefined()
    expect(scraperTypeForUrl(TYPES, '')).toBeUndefined()
    expect(scraperTypeForUrl(TYPES, undefined)).toBeUndefined()
  })
})

describe('scraperTypeLabel', () => {
  it('uses the server label, and says when the server lacks the type', () => {
    expect(scraperTypeLabel(TYPES, 'made_up')).toBe('Made-up Plugin Shop')
    expect(scraperTypeLabel(TYPES, 'gone')).toBe('gone (not available on this server)')
    expect(scraperTypeLabel(TYPES, '')).toBe('')
  })
})
