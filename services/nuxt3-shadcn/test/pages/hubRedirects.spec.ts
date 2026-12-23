/**
 * The low-value hub pages are gone, and their addresses still lead somewhere
 * (#122, #130, #177).
 *
 * /inventory and /library were removed earlier; /profiles goes the same way
 * here, with the Custom Styles stub that only it linked to. An old link or
 * bookmark lands on the page that replaced the hub, and the sidebar no longer
 * offers an "Overview" that only repeated its own group.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'

import InventoryHub from '@/pages/inventory/index.vue'
import LibraryHub from '@/pages/library/index.vue'
import ProfilesHub from '@/pages/profiles/index.vue'
import CustomStyles from '@/pages/profiles/customStyles/index.vue'
import SidebarMenu from '@/components/Sidebar/Menu.vue'
import SidebarNavGroup from '@/components/Sidebar/NavGroup.vue'
import SidebarNavItem from '@/components/Sidebar/NavItem.vue'
import { specGlobals } from '../utils/specGlobals'

let meta: { middleware?: () => unknown } = {}
const navigateTo = vi.fn()

beforeEach(() => {
  meta = {}
  navigateTo.mockReset()
  vi.stubGlobal('definePageMeta', (m: typeof meta) => {
    meta = m
  })
  vi.stubGlobal('navigateTo', navigateTo)
})
afterEach(() => vi.unstubAllGlobals())

describe.each<[string, Component, string]>([
  ['/inventory', InventoryHub, '/inventory/manage'],
  // The Recipe Collection and Articles pages held invented content and are
  // gone until there is real content; Videos is what the library has.
  ['/library', LibraryHub, '/library/videos'],
  ['/profiles', ProfilesHub, '/profiles/equipment'],
  ['/profiles/customStyles', CustomStyles, '/beer-styles'],
])('%s', (_path, page, target) => {
  it(`redirects to ${target}, replacing the history entry`, () => {
    mount(page)
    expect(meta.middleware, 'the page has no redirect').toBeTypeOf('function')
    meta.middleware!()
    expect(navigateTo).toHaveBeenCalledWith(target, { replace: true })
  })

  it('renders no hub content of its own', () => {
    expect(mount(page).text()).toBe('')
  })
})

describe('the sidebar', () => {
  const passThrough = { template: '<div><slot /></div>' }

  it('has no Overview entry and still opens every profile list', async () => {
    specGlobals.clearNuxtState?.()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) }))
    vi.stubGlobal('useAuth', () => ({ logout: vi.fn() }))
    vi.stubGlobal('useRuntimeConfig', () => ({ public: { appVersion: '1.0.0', gitSha: '', buildDate: '' } }))
    const menu = mount(SidebarMenu, {
      global: {
        stubs: {
          SidebarNavGroup,
          SidebarNavItem,
          NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
          Logo: true,
          ScrollArea: passThrough,
          Collapsible: passThrough,
          CollapsibleTrigger: { template: '<button type="button"><slot /></button>' },
          CollapsibleContent: passThrough,
          CheckDatabaseConnection: true,
          Icon: true,
        },
      },
    })
    await flushPromises()

    const hrefs = menu.findAll('a').map((a) => a.attributes('href'))
    expect(hrefs).not.toContain('/profiles')
    expect(hrefs).not.toContain('/inventory')
    expect(hrefs).not.toContain('/library')
    // Shared Recipes is back with real content; Articles was a placeholder
    // page and is not offered until it has some.
    expect(hrefs).toContain('/library/recipes')
    expect(hrefs).not.toContain('/library/articles')
    expect(hrefs).toContain('/library/videos')
    for (const list of ['/profiles/equipment', '/profiles/mash', '/profiles/water', '/profiles/fermentation']) {
      expect(hrefs).toContain(list)
    }
    expect(menu.text()).not.toContain('Overview')
  })
})

describe('the library', () => {
  it('has only the pages with real content behind them', () => {
    // Recipe Collection and Articles were cards of invented recipes, authors
    // and awards ("2023 NHA Gold Winner"). Removed rather than hidden. The
    // recipes are back as the shared recipes (docs/shared-recipes.md).
    const pages = Object.keys(import.meta.glob('/pages/library/**/*.vue')).sort()
    expect(pages).toEqual([
      '/pages/library/flavours.vue',
      '/pages/library/index.vue',
      '/pages/library/journal/index.vue',
      '/pages/library/recipes/[slug].vue',
      '/pages/library/recipes/index.vue',
      '/pages/library/videos/[id].vue',
      '/pages/library/videos/index.vue',
    ])
  })
})
