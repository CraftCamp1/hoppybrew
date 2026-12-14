/**
 * Links to the inventory go to the page itself, not through the old hub (#634).
 *
 * `/inventory` is no longer a page: it redirects to `/inventory/manage`
 * (#130, see `hubRedirects.spec.ts`). The shopping list's Inventory button and
 * the stock item page's Back button (for an item that is not a hop, yeast,
 * fermentable or misc) still sent the brewer to `/inventory`, which worked only
 * through that redirect: an extra navigation, and a dead link the day the
 * redirect goes.
 */
import { readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import ShoppingListHeader from '@/components/inventory/shopping-list/ShoppingListHeader.vue'
import InventoryItemDetail from '@/components/inventory/InventoryItemDetail.vue'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

afterEach(() => vi.unstubAllGlobals())

describe('the shopping list header', () => {
  it('sends the Inventory button to /inventory/manage', async () => {
    const wrapper = mount(ShoppingListHeader, { global: { stubs: { Icon: true } } })
    const inventory = wrapper.findAll('button').find((b) => b.text() === 'Inventory')
    expect(inventory, 'no Inventory button').toBeDefined()

    await inventory!.trigger('click')

    expect(wrapper.emitted('go')).toEqual([['/inventory/manage']])
  })
})

describe('the stock item page', () => {
  async function backTarget(category: string) {
    const push = vi.fn()
    vi.stubGlobal('useRouter', () => ({ push }))
    vi.stubGlobal('useFormatters', () => ({ formatDate: (d: string) => d }))
    vi.stubGlobal('useInventoryLedger', () => ({
      fetchStockItem: vi.fn(async () => ({ id: 4, name: 'Star San', category, product_id: 1 })),
      fetchTransactions: vi.fn(async () => []),
    }))
    const wrapper = mount(InventoryItemDetail, {
      props: { itemId: 4 },
      global: { stubs: { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
    })
    await flushPromises()
    const back = wrapper.findAll('button').find((b) => b.text() === 'Back')
    expect(back, 'no Back button').toBeDefined()
    await back!.trigger('click')
    return push.mock.calls[0]?.[0]
  }

  it('goes back to /inventory/manage for an item with no list of its own', async () => {
    expect(await backTarget('consumable')).toBe('/inventory/manage')
  })

  it('still goes back to the hop list for a hop', async () => {
    expect(await backTarget('hop')).toBe('/inventory/hops')
  })
})

describe('the app', () => {
  // Source scan: a quoted '/inventory' (or "/inventory", or `/inventory`) on
  // its own is a link to the redirect. The redirect page itself is the only
  // file allowed to name it, because it is that address.
  const ALLOWED = new Set(['pages/inventory/index.vue'])
  const BARE = /(['"`])\/inventory\1/

  function* sources(dir: string): Generator<string> {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name)
      if (entry.isDirectory()) yield* sources(path)
      else if (/\.(vue|ts)$/.test(entry.name)) yield path
    }
  }

  it('links to no bare /inventory outside the redirect page', () => {
    const offenders: string[] = []
    for (const top of ['pages', 'components', 'composables', 'layouts', 'lib']) {
      for (const file of sources(join(ROOT, top))) {
        const rel = relative(ROOT, file)
        if (ALLOWED.has(rel)) continue
        if (BARE.test(readFileSync(file, 'utf-8'))) offenders.push(rel)
      }
    }
    expect(offenders).toEqual([])
  })
})
