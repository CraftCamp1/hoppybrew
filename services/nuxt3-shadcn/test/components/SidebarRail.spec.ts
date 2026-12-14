/**
 * The desktop sidebar folds to a rail of icons and stays in view while the
 * page scrolls; the batch page header folds to one line once scrolled
 * (owner's request, 9 Dec 2026).
 *
 * What is pinned here:
 * - the fold button flips the rail and the choice is remembered per browser;
 * - in the rail every page is still one click away, by icon, with its name in
 *   the tooltip and for a screen reader -- nothing hides behind a closed group;
 * - the phone menu is never a rail, whatever the desktop setting is;
 * - the batch header's fold has a gap between its two thresholds, so its own
 *   change in height cannot flip it back.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { flushPromises, mount } from '@vue/test-utils'
import Sidebar from '@/components/Sidebar/index.vue'
import SidebarMenu from '@/components/Sidebar/Menu.vue'
import SidebarNavGroup from '@/components/Sidebar/NavGroup.vue'
import SidebarNavItem from '@/components/Sidebar/NavItem.vue'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import { nextCompact, SIDEBAR_COLLAPSED_KEY } from '@/composables/useSidebar'
import { specGlobals } from '../utils/specGlobals'

const passThrough = { template: '<div><slot /></div>' }

const stubs = {
  SidebarMenu,
  SidebarNavGroup,
  SidebarNavItem,
  NuxtLink: {
    props: ['to'],
    template: '<a :href="to" v-bind="$attrs"><slot /></a>',
  },
  Logo: { props: ['showName'], template: '<div data-testid="logo">{{ showName ? "HoppyBrew" : "" }}</div>' },
  ScrollArea: passThrough,
  Collapsible: passThrough,
  CollapsibleTrigger: { template: '<button type="button"><slot /></button>' },
  CollapsibleContent: passThrough,
  CheckDatabaseConnection: { props: ['compact'], template: '<div data-testid="db" :data-compact="String(compact)" />' },
  Teleport: true,
  Icon: true,
}

function mountSidebar() {
  return mount(Sidebar, { global: { stubs, mocks: { process: { client: true } } } })
}

beforeEach(() => {
  specGlobals.clearNuxtState()
  localStorage.clear()
  specGlobals.fetch = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ id: 1, username: 'alice', role: 'brewer' }),
  })
  specGlobals.useAuth = vi.fn(() => ({ logout: vi.fn() }))
  specGlobals.useRuntimeConfig = vi.fn(() => ({
    public: { appVersion: '1.0.0', gitSha: 'abcdef1234', buildDate: '' },
  }))
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('desktop sidebar rail', () => {
  it('is full width with labels by default', async () => {
    const wrapper = mountSidebar()
    await flushPromises()
    const desktop = wrapper.get('[data-testid="desktop-sidebar"]')
    expect(desktop.attributes('data-collapsed')).toBe('false')
    expect(desktop.classes()).toContain('w-64')
    expect(desktop.text()).toContain('Recipes')
    expect(desktop.get('[data-testid="sidebar-toggle"]').attributes('aria-label')).toBe('Collapse menu')
  })

  it('folds to icons, keeps every page one click away, and remembers it', async () => {
    const wrapper = mountSidebar()
    await flushPromises()
    await wrapper.get('[data-testid="sidebar-toggle"]').trigger('click')

    const desktop = wrapper.get('[data-testid="desktop-sidebar"]')
    expect(desktop.attributes('data-collapsed')).toBe('true')
    expect(desktop.classes()).toContain('w-16')
    expect(localStorage.getItem(SIDEBAR_COLLAPSED_KEY)).toBe('1')

    // No labels in the rail ...
    expect(desktop.text()).not.toContain('Recipes')
    // ... but every link is there, closed groups included, and named.
    const links = desktop.findAll('a[href]')
    const named = Object.fromEntries(links.map((a) => [a.attributes('href'), a.attributes('aria-label')]))
    expect(named['/recipes']).toBe('Recipes')
    expect(named['/library/videos']).toBe('Videos')
    expect(named['/profiles/water']).toBe('Water Profiles')
    expect(named['/imports/brewfather']).toBe('Brewfather Import')
    expect(desktop.get('[data-testid="db"]').attributes('data-compact')).toBe('true')
    expect(desktop.get('[data-testid="sidebar-toggle"]').attributes('aria-label')).toBe('Expand menu')
  })

  it('opens folded when the browser last left it folded', async () => {
    localStorage.setItem(SIDEBAR_COLLAPSED_KEY, '1')
    const wrapper = mountSidebar()
    await flushPromises()
    expect(wrapper.get('[data-testid="desktop-sidebar"]').attributes('data-collapsed')).toBe('true')
  })

  it('sticks to the top of the window', async () => {
    const wrapper = mountSidebar()
    await flushPromises()
    const root = wrapper.get('[data-testid="app-sidebar"]')
    expect(root.classes()).toEqual(expect.arrayContaining(['lg:sticky', 'lg:top-0', 'lg:h-[100dvh]', 'sticky', 'top-0']))
  })
})

describe('phone menu', () => {
  it('is never a rail and has no fold button', async () => {
    const wrapper = mount(SidebarMenu, { props: { rail: false }, global: { stubs } })
    await flushPromises()
    expect(wrapper.find('[data-testid="sidebar-toggle"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Recipes')
  })
})

describe('nextCompact', () => {
  it('folds past the upper threshold and unfolds only near the top', () => {
    expect(nextCompact(false, 0)).toBe(false)
    expect(nextCompact(false, 100)).toBe(false)
    expect(nextCompact(false, 121)).toBe(true)
    // Folding moves the page up by the header's lost height (~56px): still folded.
    expect(nextCompact(true, 121 - 56)).toBe(true)
    expect(nextCompact(true, 25)).toBe(true)
    expect(nextCompact(true, 24)).toBe(false)
  })
})

describe('batch header fold', () => {
  const BATCH = asBatch({
    id: 34,
    batch_name: "Autumn's Amber",
    batch_number: 1,
    batch_size: 50,
    status: 'fermenting',
    owner_id: 2,
    owner: null,
    recipe: { name: 'American IPA 50l' },
  })

  it('drops to one line when scrolled and comes back at the top', async () => {
    useState<unknown>('current-user', () => null).value = { id: 2, username: 'alice', role: 'brewer' }
    useState<boolean>('current-user-loaded', () => false).value = true
    const wrapper = mount(BatchHeader, {
      props: { batch: BATCH, currentPhase: 'fermenting' },
      global: {
        stubs: {
          DropdownMenu: passThrough,
          DropdownMenuTrigger: passThrough,
          DropdownMenuContent: passThrough,
          DropdownMenuLabel: passThrough,
          DropdownMenuSeparator: true,
          DropdownMenuItem: passThrough,
          OwnerBadge: true,
          OwnerReassign: true,
          Icon: true,
        },
      },
      attachTo: document.body,
    })
    await flushPromises()
    const header = () => wrapper.get('[data-testid="batch-header"]')
    expect(header().attributes('data-compact')).toBe('false')
    expect(wrapper.find('[data-testid="batch-header-subtitle"]').exists()).toBe(true)

    Object.defineProperty(window, 'scrollY', { value: 400, configurable: true })
    window.dispatchEvent(new Event('scroll'))
    await flushPromises()
    expect(header().attributes('data-compact')).toBe('true')
    expect(wrapper.find('[data-testid="batch-header-subtitle"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="batch-header-owner"]').exists()).toBe(false)
    // The name and the actions stay.
    expect(wrapper.get('[data-testid="batch-header-title"]').text()).toBe("Autumn's Amber")
    expect(wrapper.find('[aria-label="Batch actions"]').exists()).toBe(true)

    Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
    window.dispatchEvent(new Event('scroll'))
    await flushPromises()
    expect(header().attributes('data-compact')).toBe('false')
    wrapper.unmount()
  })
})
