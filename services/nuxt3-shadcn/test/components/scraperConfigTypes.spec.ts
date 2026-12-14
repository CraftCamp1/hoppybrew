/**
 * The Configure Scraper dialog lists the scraper types the server has
 * (GET /suppliers/scraper-types): built-in and plugin ones, and the
 * configuration's own type even when the server lacks it. A new
 * configuration starts on the type whose shop the website is, and picking a
 * type takes its rate limit.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'

import SupplierScraperConfigDialog from '@/components/suppliers/SupplierScraperConfigDialog.vue'
import { defaultScraperConfig } from '@/composables/supplierPage'

const TYPES = [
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

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Switch: true,
  Dialog: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Select: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: '<div class="select" :data-value="modelValue"><slot /></div>',
  },
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}

const mountDialog = async (config: ReturnType<typeof defaultScraperConfig>, configExists: boolean) => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(TYPES), { status: 200 })))
  const wrapper = mount(SupplierScraperConfigDialog, {
    props: { open: true, config, configExists, supplierName: 'A shop', loading: false },
    global: { stubs },
  })
  await flushPromises()
  return wrapper
}

const typeOptions = (wrapper: Awaited<ReturnType<typeof mountDialog>>) =>
  wrapper
    .get('.select')
    .findAll('.option')
    .map(o => [o.attributes('data-value'), o.text()])

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Configure Scraper: the scraper types', () => {
  it('lists the server types, and keeps a type the server lacks', async () => {
    const config = reactive({ ...defaultScraperConfig('https://elsewhere.example.net'), scraper_type: 'gone_shop' })
    const wrapper = await mountDialog(config, true)
    expect(typeOptions(wrapper)).toEqual([
      ['example_shop', 'Example Homebrew Shop'],
      ['made_up', 'Made-up Plugin Shop'],
      ['gone_shop', 'gone_shop (not available on this server)'],
    ])
    // An existing configuration keeps its type.
    expect(config.scraper_type).toBe('gone_shop')
  })

  it('starts a new configuration on the type of its website, with its rate limit', async () => {
    const config = reactive(defaultScraperConfig('https://www.made-up.example.org'))
    await mountDialog(config, false)
    expect(config.scraper_type).toBe('made_up')
    expect(config.rate_limit_seconds).toBe(9)
    expect(config.base_url).toBe('https://www.made-up.example.org')
  })

  it('starts a new configuration for an unknown website on the first server type', async () => {
    // On a plain install that is the generic sitemap scraper, not the old
    // frontend-only "generic" type no server runs.
    const config = reactive(defaultScraperConfig('https://elsewhere.example.net'))
    await mountDialog(config, false)
    expect(config.scraper_type).toBe('example_shop')
    expect(config.rate_limit_seconds).toBe(2)
    expect(config.base_url).toBe('https://elsewhere.example.net')
  })

  it('picking a type for a new configuration takes its rate limit', async () => {
    const config = reactive(defaultScraperConfig(''))
    const wrapper = await mountDialog(config, false)
    wrapper.getComponent(stubs.Select).vm.$emit('update:modelValue', 'example_shop')
    await flushPromises()
    expect(config.scraper_type).toBe('example_shop')
    expect(config.rate_limit_seconds).toBe(2)
    expect(config.base_url).toBe('https://shop.example.com')
  })

  it('picking a type for an existing configuration changes only the type', async () => {
    const config = reactive({ ...defaultScraperConfig('https://keep.example.net'), scraper_type: 'example_shop', rate_limit_seconds: 15 })
    const wrapper = await mountDialog(config, true)
    wrapper.getComponent(stubs.Select).vm.$emit('update:modelValue', 'made_up')
    await flushPromises()
    expect(config).toMatchObject({ scraper_type: 'made_up', rate_limit_seconds: 15, base_url: 'https://keep.example.net' })
  })
})
