/**
 * The shared list-page scaffold (#122): one header, one search/filter bar and
 * one set of loading / error / empty / no-match states for every list page.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { h } from 'vue'

import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import ListStatCard from '@/components/list/ListStatCard.vue'
import ListEmptyState from '@/components/list/ListEmptyState.vue'
import ListTotalCard from '@/components/list/ListTotalCard.vue'

const stubs = { Icon: { props: ['name'], template: '<i :data-icon="name" />' } }

const mountPage = (props: Record<string, unknown> = {}) =>
  mount(ListPage, {
    props: { title: 'Recipes', icon: 'lucide:book-open', ...props },
    slots: {
      actions: () => h('button', { 'data-testid': 'new' }, 'New Recipe'),
      stats: () => h('div', { 'data-testid': 'stats' }, 'stats'),
      toolbar: () => h('div', { 'data-testid': 'toolbar' }, 'toolbar'),
      default: () => h('div', { 'data-testid': 'results' }, 'rows'),
      dialogs: () => h('div', { 'data-testid': 'dialogs' }),
      'empty-action': () => h('a', { 'data-testid': 'first' }, 'Create first'),
    },
    global: { stubs },
  })

describe('ListPage header', () => {
  it('shows the title as the page heading, the count and the actions', () => {
    const page = mountPage({ count: '2 of 5 recipes', description: 'Your recipes' })

    expect(page.get('h1').text()).toBe('Recipes')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 of 5 recipes')
    expect(page.text()).toContain('Your recipes')
    expect(page.get('[data-testid="list-page-actions"]').find('[data-testid="new"]').exists()).toBe(true)
  })

  it('leaves out the count line and the action area when there are none', () => {
    const page = mount(ListPage, { props: { title: 'Mash' }, global: { stubs } })

    expect(page.find('[data-testid="list-page-count"]').exists()).toBe(false)
    expect(page.find('[data-testid="list-page-actions"]').exists()).toBe(false)
  })
})

describe('ListPage states', () => {
  it('shows the results, stats, toolbar and dialogs when loaded', () => {
    const page = mountPage()

    for (const id of ['results', 'stats', 'toolbar', 'dialogs']) {
      expect(page.find(`[data-testid="${id}"]`).exists(), id).toBe(true)
    }
    for (const id of ['list-loading', 'list-error', 'list-empty', 'list-no-matches']) {
      expect(page.find(`[data-testid="${id}"]`).exists(), id).toBe(false)
    }
  })

  it('shows only a spinner, announced to screen readers, while loading', () => {
    const page = mountPage({ loading: true, loadingLabel: 'Loading recipes…' })

    const status = page.get('[data-testid="list-loading"]')
    expect(status.attributes('role')).toBe('status')
    expect(status.text()).toBe('Loading recipes…')
    expect(page.find('[data-testid="results"]').exists()).toBe(false)
    // Stats would read 0 before anything is loaded.
    expect(page.find('[data-testid="stats"]').exists()).toBe(false)
    // The toolbar and dialogs stay, so a search typed early is not lost.
    expect(page.find('[data-testid="toolbar"]').exists()).toBe(true)
    expect(page.find('[data-testid="dialogs"]').exists()).toBe(true)
  })

  it('shows the error instead of the results', () => {
    const page = mountPage({ error: 'Failed to fetch recipes' })

    expect(page.get('[data-testid="list-error"]').text()).toContain('Failed to fetch recipes')
    expect(page.find('[data-testid="results"]').exists()).toBe(false)
    expect(page.find('[data-testid="stats"]').exists()).toBe(false)
  })

  it('puts the page’s retry action in the error', async () => {
    const page = mount(ListPage, {
      props: { title: 'Equipment', error: 'Failed to load equipment profiles' },
      slots: { 'error-action': () => h('button', { 'data-testid': 'retry' }, 'Try Again') },
      global: { stubs },
    })

    expect(page.get('[data-testid="list-error"]').find('[data-testid="retry"]').exists()).toBe(true)
    // No error, no retry.
    await page.setProps({ error: null })
    expect(page.find('[data-testid="retry"]').exists()).toBe(false)
  })

  it('shows the empty state with the first-item action for an empty collection', () => {
    const page = mountPage({
      empty: true,
      emptyTitle: 'No recipes yet',
      emptyDescription: 'Create your first recipe',
    })

    const empty = page.get('[data-testid="list-empty"]')
    expect(empty.text()).toContain('No recipes yet')
    expect(empty.text()).toContain('Create your first recipe')
    expect(empty.find('[data-testid="first"]').exists()).toBe(true)
    expect(page.find('[data-testid="results"]').exists()).toBe(false)
    expect(page.find('[data-testid="list-clear-filters"]').exists()).toBe(false)
  })

  it('offers Clear filters when the filters hide everything', async () => {
    const page = mountPage({ noMatches: true, noMatchesTitle: 'No recipes match' })

    expect(page.get('[data-testid="list-no-matches"]').text()).toContain('No recipes match')
    expect(page.find('[data-testid="results"]').exists()).toBe(false)
    await page.get('[data-testid="list-clear-filters"]').trigger('click')
    expect(page.emitted('clear-filters')).toHaveLength(1)
  })

  it('puts loading before error before empty before no-match', () => {
    const all = { loading: true, error: 'x', empty: true, noMatches: true }
    expect(mountPage(all).find('[data-testid="list-loading"]').exists()).toBe(true)
    expect(mountPage({ ...all, loading: false }).find('[data-testid="list-error"]').exists()).toBe(true)
    expect(
      mountPage({ ...all, loading: false, error: null }).find('[data-testid="list-empty"]').exists()
    ).toBe(true)
  })
})

describe('ListToolbar', () => {
  it('binds the search box both ways and names it', async () => {
    const toolbar = mount(ListToolbar, {
      props: {
        search: 'ip',
        placeholder: 'Search recipes…',
        'onUpdate:search': (v: string) => toolbar.setProps({ search: v }),
      },
      global: { stubs },
    })
    const input = toolbar.get('input')

    expect((input.element as HTMLInputElement).value).toBe('ip')
    expect(input.attributes('aria-label')).toBe('Search recipes…')
    await input.setValue('ipa')
    expect(toolbar.emitted('update:search')?.at(-1)).toEqual(['ipa'])
  })

  it('renders the filters and the trailing controls', () => {
    const toolbar = mount(ListToolbar, {
      slots: { default: '<select data-testid="f" />', end: '<button data-testid="e" />' },
      global: { stubs },
    })

    expect(toolbar.get('[data-testid="list-filters"]').find('[data-testid="f"]').exists()).toBe(true)
    expect(toolbar.find('[data-testid="e"]').exists()).toBe(true)
  })

  it('has no search box on a page that only filters', () => {
    const toolbar = mount(ListToolbar, { props: { searchable: false }, global: { stubs } })
    expect(toolbar.find('input').exists()).toBe(false)
  })
})

describe('ListViewToggle', () => {
  it('names each view and marks the current one pressed', async () => {
    const toggle = mount(ListViewToggle, {
      props: { modelValue: 'table', 'onUpdate:modelValue': (v: string) => toggle.setProps({ modelValue: v }) },
      global: { stubs },
    })

    const table = toggle.get('[data-testid="list-view-table"]')
    const cards = toggle.get('[data-testid="list-view-cards"]')
    expect(table.attributes('aria-label')).toBe('Table view')
    expect(table.attributes('aria-pressed')).toBe('true')
    expect(cards.attributes('aria-pressed')).toBe('false')

    await cards.trigger('click')
    expect(toggle.emitted('update:modelValue')?.at(-1)).toEqual(['cards'])
  })

  it('takes a page’s own view names', () => {
    const toggle = mount(ListViewToggle, {
      props: {
        modelValue: 'grid',
        options: [
          { value: 'grid', icon: 'lucide:grid-3x3', label: 'Grid view' },
          { value: 'table', icon: 'lucide:list', label: 'Table view' },
        ],
      },
      global: { stubs },
    })
    expect(toggle.get('[data-testid="list-view-grid"]').attributes('aria-pressed')).toBe('true')
  })
})

describe('ListStatCard', () => {
  it('is a button that selects its filter when interactive', async () => {
    const card = mount(ListStatCard, {
      props: { label: 'All Grain', value: 4, icon: 'lucide:wheat', interactive: true, active: true },
      global: { stubs },
    })

    expect(card.element.tagName).toBe('BUTTON')
    expect(card.attributes('aria-pressed')).toBe('true')
    expect(card.text()).toContain('4')
    expect(card.text()).toContain('All Grain')
    await card.trigger('click')
    expect(card.emitted('select')).toHaveLength(1)
  })

  it('is a plain box when it only informs', async () => {
    const card = mount(ListStatCard, {
      props: { label: 'Avg. ABV', value: '5.1%', icon: 'lucide:percent' },
      global: { stubs },
    })

    expect(card.element.tagName).toBe('DIV')
    await card.trigger('click')
    expect(card.emitted('select')).toBeUndefined()
  })
})

describe('ListEmptyState', () => {
  it('shows the title, help and action', () => {
    const empty = mount(ListEmptyState, {
      props: { title: 'No batches yet', description: 'Start a batch from a recipe' },
      slots: { default: '<button>New Batch</button>' },
      global: { stubs },
    })
    expect(empty.get('h2').text()).toBe('No batches yet')
    expect(empty.text()).toContain('Start a batch from a recipe')
    expect(empty.find('button').text()).toBe('New Batch')
  })
})

describe('ListTotalCard', () => {
  const props = {
    label: 'Pending',
    icon: 'lucide:clock',
    count: 2,
    total: '48,00 €',
    lines: ['excl. VAT: 40,00 €', 'VAT 20%: 8,00 €'],
  }

  it('shows the label, the count, the total and its breakdown', () => {
    const card = mount(ListTotalCard, { props, global: { stubs } })

    expect(card.get('[data-testid="list-total-count"]').text()).toBe('2')
    expect(card.get('[data-testid="list-total-value"]').text()).toBe('48,00 €')
    expect(card.text()).toContain('excl. VAT: 40,00 €')
    expect(card.text()).toContain('VAT 20%: 8,00 €')
    expect(card.element.tagName).toBe('DIV')
  })

  it('is a button that selects its filter when interactive', async () => {
    const card = mount(ListTotalCard, { props: { ...props, interactive: true, active: false }, global: { stubs } })

    expect(card.element.tagName).toBe('BUTTON')
    expect(card.attributes('aria-pressed')).toBe('false')
    await card.trigger('click')
    expect(card.emitted('select')).toHaveLength(1)
    await card.setProps({ active: true })
    expect(card.attributes('aria-pressed')).toBe('true')
  })
})
