/**
 * The control-room dashboard's tiles (7 Dec 2026, batch 34 in two FermZillas).
 *
 * - Needs attention: every line links to where it is fixed and says its
 *   severity in words, not colour alone; the section is absent when empty.
 * - A vessel tile reads "Primary · day 1 of 4", shows on-plan / off-plan
 *   against the target, and flags a quiet sensor.
 * - The pipeline lists what it is given, by phase, with litres.
 * - Figures with nothing behind them say "no data yet", never 0, and averages
 *   state their sample size.
 * - A new install gets the Getting started card (writers only, until hidden)
 *   and "Welcome" instead of "Welcome back"; once the card is hidden an empty
 *   install still gets the Brewfather import prompt; a full one gets neither.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import AttentionList from '@/components/dashboard/AttentionList.vue'
import VesselTile from '@/components/dashboard/VesselTile.vue'
import PipelineBoard from '@/components/dashboard/PipelineBoard.vue'
import KeyFigures from '@/components/dashboard/KeyFigures.vue'
import Sparkline from '@/components/dashboard/Sparkline.vue'
import SystemHealthFooter from '@/components/dashboard/SystemHealthFooter.vue'
import UpcomingStrip from '@/components/dashboard/UpcomingStrip.vue'
import Dashboard from '@/pages/dashboard.vue'
import GettingStartedCard from '@/components/dashboard/GettingStartedCard.vue'
import { GETTING_STARTED_DISMISSED_KEY, isNewInstall } from '@/lib/gettingStarted'
import { specGlobals } from '../utils/specGlobals'
import type {
  DashboardFigures,
  DashboardSummary,
  DashboardVessel,
} from '@/composables/useDashboardSummary'

const global = { stubs: { Icon: true } }

const linkTargets = (wrapper: any) =>
  wrapper.findAll('nuxtlink').map((link: any) => link.attributes('to'))

const vessel = (overrides: Partial<DashboardVessel> = {}): DashboardVessel => ({
  device_id: 1,
  device_name: 'iSpindel 1 · FermZilla A',
  device_type: 'ispindel',
  batch_id: 34,
  batch_name: "Autumn's Amber",
  batch_status: 'fermenting',
  plan_status: 'in_progress',
  step: {
    index: 0, count: 5, name: 'Primary', phase: 'hold', day: 1, days: 4,
    target_temperature_c: 18, target_pressure_bar: 0.69, ends_at: null,
  },
  next_step: { name: 'Free rise / clean-up', starts_at: '2026-12-11T17:45:00Z', target_temperature_c: 20 },
  gravity: 1.051,
  gravity_at: '2026-12-08T11:55:00Z',
  temperature_c: 18.2,
  temperature_at: '2026-12-08T11:55:00Z',
  pressure_bar: null,
  target_temperature_c: 18,
  temperature_delta_c: 0.2,
  og: 1.06,
  og_source: 'measured',
  attenuation_pct: 15,
  abv_pct: 1.18,
  battery_v: 4.1,
  battery_low: false,
  last_seen_at: '2026-12-08T11:55:00Z',
  interval_s: 900,
  quiet: false,
  series: [
    { time: '2026-12-08T11:40:00Z', gravity: 1.052, temperature: 18.1, target_temperature_c: 18 },
    { time: '2026-12-08T11:55:00Z', gravity: 1.051, temperature: 18.2, target_temperature_c: 18 },
  ],
  ...overrides,
})

const empty = { sample_size: 0, mean_delta: null, last_planned: null, last_actual: null }
const figures = (overrides: Partial<DashboardFigures> = {}): DashboardFigures => ({
  year: 2026,
  litres_ytd: 50,
  batches_ytd: 1,
  litres_by_month: Array(12).fill(0).map((_, i) => (i === 11 ? 50 : 0)),
  next_ready: null,
  og: { sample_size: 1, mean_delta: -0.002, last_planned: 1.062, last_actual: 1.06 },
  fg: empty,
  volume: empty,
  attenuation: { sample_size: 0, mean_pct: null },
  efficiency: { sample_size: 0, mean_pct: null },
  stock: {
    total_items: 53, total_value: 120.5, low_stock_count: 1, expiring_soon_count: 0,
    shopping_count: 0, shopping_estimated_cost: null,
  },
  ...overrides,
})

describe('Needs attention', () => {
  it('links every item to its fix and names the severity in words', () => {
    const wrapper = mount(AttentionList, {
      props: {
        items: [
          { kind: 'temperature_off_plan', severity: 'critical', title: 'iSpindel 1: 3.5 °C above plan', detail: '21.5 °C measured', link: '/batches/34' },
          { kind: 'device_quiet', severity: 'warning', title: 'iSpindel 2 has stopped reporting', detail: 'Last reading 50 min ago.', link: '/batches/34' },
          { kind: 'stock_expiring', severity: 'info', title: '1 stock item expiring', detail: 'Use it.', link: '/inventory/manage' },
        ],
      },
      global,
    })
    expect(wrapper.findAll('[data-testid="attention-item"]')).toHaveLength(3)
    expect(linkTargets(wrapper)).toEqual(['/batches/34', '/batches/34', '/inventory/manage'])
    const text = wrapper.text()
    expect(text).toContain('Critical')
    expect(text).toContain('Warning')
    expect(text).toContain('Note')
  })
})

describe('Vessel tile', () => {
  it('shows the plan step, the beer and on-plan temperature', () => {
    const wrapper = mount(VesselTile, { props: { vessel: vessel(), now: Date.parse('2026-12-08T12:00:00Z') }, global })
    expect(wrapper.find('[data-testid="vessel-step"]').text()).toBe('Primary · day 1 of 4')
    expect(wrapper.find('[data-testid="vessel-gravity"]').text()).toBe('1.051')
    expect(wrapper.find('[data-testid="vessel-delta"]').text()).toContain('on plan')
    expect(wrapper.text()).toContain('15% of the sugar gone')
    expect(wrapper.text()).toContain('Seen 5 min ago')
    expect(linkTargets(wrapper)).toContain('/batches/34')
    expect(wrapper.findAll('[data-testid="sparkline"]')).toHaveLength(2)
    expect(wrapper.text()).not.toContain('Not reporting')
  })

  it('says "No drop yet" instead of "-0%" when the gravity is at or above the OG', () => {
    for (const pct of [-0.3, -2, 0, 0.4]) {
      const wrapper = mount(VesselTile, { props: { vessel: vessel({ attenuation_pct: pct, abv_pct: null }) }, global })
      expect(wrapper.text(), String(pct)).toContain('No drop yet')
      expect(wrapper.text(), String(pct)).not.toMatch(/-?0% of the sugar gone/)
    }
  })

  it('keeps a space between the next step and its date', () => {
    const wrapper = mount(VesselTile, { props: { vessel: vessel() }, global })
    const next = wrapper.find('[data-testid="vessel-next"]').text()
    expect(next).toMatch(/^Next: Free rise \/ clean-up · \S/)
    expect(next).not.toMatch(/clean-up\d/)
  })

  it('says how far off plan, and flags a quiet sensor', () => {
    const wrapper = mount(VesselTile, {
      props: { vessel: vessel({ temperature_c: 20.1, temperature_delta_c: 2.1, quiet: true }) },
      global,
    })
    expect(wrapper.find('[data-testid="vessel-delta"]').text()).toContain('+2.1 °C vs plan')
    expect(wrapper.text()).toContain('Not reporting')
  })

  it('draws gravity in the fermenter colour the batch chart uses, and temperature in its own', () => {
    const first = mount(VesselTile, { props: { vessel: vessel(), colorIndex: 0 }, global })
    const second = mount(VesselTile, { props: { vessel: vessel(), colorIndex: 1 }, global })
    expect(first.html()).toContain('text-[hsl(var(--malt))]')
    expect(first.html()).not.toContain('text-[hsl(var(--water))]')
    expect(second.html()).toContain('text-[hsl(var(--water))]')
    for (const tile of [first, second]) {
      expect(tile.findAll('[data-testid="sparkline"]')[1].html()).toContain('text-[hsl(var(--temperature))]')
    }
  })

  it('without a plan or OG it says so instead of showing zeros', () => {
    const wrapper = mount(VesselTile, {
      props: {
        vessel: vessel({
          plan_status: 'no_profile', step: null, next_step: null, target_temperature_c: null,
          temperature_delta_c: null, og: null, og_source: null, attenuation_pct: null, abv_pct: null,
        }),
      },
      global,
    })
    expect(wrapper.find('[data-testid="vessel-step"]').text()).toBe('No fermentation plan')
    expect(wrapper.text()).toContain('No OG recorded')
    expect(wrapper.find('[data-testid="vessel-delta"]').text()).toBe('no target')
  })
})

describe('Sparkline', () => {
  it('draws a line and breaks it at missing values', () => {
    const wrapper = mount(Sparkline, {
      props: {
        label: 'Gravity',
        points: [
          { time: 1, value: 1.06 },
          { time: 2, value: null },
          { time: 3, value: 1.05 },
        ],
      },
    })
    const paths = wrapper.findAll('path')
    expect(paths).toHaveLength(1)
    // Two separate "M" moves: the gap is not bridged.
    expect((paths[0].attributes('d') || '').match(/M/g)).toHaveLength(2)
  })

  // #695: the read-out sat above the box (-top-6) and covered the line of
  // text over the sparkline once that wrapped. It is inside the box now, on
  // the side away from the hovered point.
  it('shows the hovered reading inside its own box, away from the point', async () => {
    const wrapper = mount(Sparkline, {
      props: {
        label: 'Gravity',
        decimals: 3,
        points: [
          { time: 0, value: 1.06 },
          { time: 50, value: 1.04 },
          { time: 100, value: 1.02 },
        ],
      },
    })
    const svg = wrapper.get('svg')
    vi.spyOn(svg.element, 'getBoundingClientRect').mockReturnValue({
      left: 0, top: 0, width: 160, height: 40, right: 160, bottom: 40, x: 0, y: 0, toJSON: () => ({}),
    } as DOMRect)
    await svg.trigger('pointermove', { clientX: 155 })
    const right = wrapper.get('[data-testid="sparkline-readout"]')
    expect(right.text()).toContain('1.020')
    expect(right.classes()).toEqual(expect.arrayContaining(['top-0', 'left-0', 'max-w-full']))
    expect(right.classes().some((c) => c.startsWith('-top-'))).toBe(false)

    await svg.trigger('pointermove', { clientX: 5 })
    const left = wrapper.get('[data-testid="sparkline-readout"]')
    expect(left.text()).toContain('1.060')
    expect(left.classes()).toEqual(expect.arrayContaining(['top-0', 'right-0']))
  })

  it('says so when there is nothing to draw', () => {
    const wrapper = mount(Sparkline, { props: { label: 'Gravity', points: [] } })
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.text()).toContain('No readings in the last 48 h')
  })
})

describe('Pipeline, next up, figures, health', () => {
  it('lists batches by phase with litres', () => {
    const wrapper = mount(PipelineBoard, {
      props: {
        lanes: [
          { status: 'planning', label: 'Planning', litres: 0, batches: [] },
          { status: 'fermenting', label: 'Fermenting', litres: 50, batches: [{ id: 34, name: "Autumn's Amber", batch_number: 1, litres: 50, brew_date: '2026-12-06' }] },
        ],
      },
      global,
    })
    expect(wrapper.find('[data-testid="lane-fermenting"]').text()).toContain('50 L')
    expect(wrapper.find('[data-testid="lane-planning"]').text()).toContain('—')
    expect(linkTargets(wrapper)).toEqual(['/batches/34'])
    expect(wrapper.text()).toContain('1 batch · 50 L')
  })

  it('marks what each batch makes once the board holds more than one drink', () => {
    const lane = (batches: Array<Record<string, unknown>>) => ({
      lanes: [{ status: 'fermenting', label: 'Fermenting', litres: 40, batches }],
    })
    const pale = { id: 1, name: 'Pale Ale', batch_number: 1, litres: 20, brew_date: '2026-12-06', beverage_type: 'beer' }
    const cider = { id: 2, name: 'House Cider', batch_number: 1, litres: 20, brew_date: '2026-12-06', beverage_type: 'cider' }
    const marks = (wrapper: ReturnType<typeof mount>) =>
      wrapper.findAll('[data-testid^="pipeline-type-"]').map((mark) => [
        mark.attributes('data-testid'), mark.attributes('aria-label'),
      ])

    const mixed = mount(PipelineBoard, { props: lane([pale, cider]) as never, global })
    expect(marks(mixed)).toEqual([
      ['pipeline-type-beer', 'Beer'],
      ['pipeline-type-cider', 'Cider'],
    ])
    // Beer alone, or an answer from before the field: the board as it was.
    const old = { id: 3, name: 'Old Ale', batch_number: 1, litres: 20, brew_date: '2026-12-06' }
    expect(marks(mount(PipelineBoard, { props: lane([pale]) as never, global }))).toEqual([])
    expect(marks(mount(PipelineBoard, { props: lane([old, pale]) as never, global }))).toEqual([])
  })

  it('shows a beer with a colour as a glass, and a phase in the colour of its stage', () => {
    const batch = { batch_number: 1, litres: 20, brew_date: '2026-12-06' }
    const wrapper = mount(PipelineBoard, {
      props: {
        lanes: [
          {
            status: 'fermenting', label: 'Fermenting', litres: 40,
            batches: [
              { ...batch, id: 1, name: 'Stout', beverage_type: 'beer', est_color: 36 },
              { ...batch, id: 2, name: 'House Cider', beverage_type: 'cider', est_color: null },
            ],
          },
        ],
      } as never,
      global,
    })
    expect(wrapper.findAll('[data-testid="pipeline-glass"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="pipeline-type-cider"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="lane-fermenting"]').classes()).toContain('border-t-stage-fermenting')
  })

  it('does not repeat a batch number the name already ends with (2.1.1)', () => {
    const wrapper = mount(PipelineBoard, {
      props: {
        lanes: [
          {
            status: 'fermenting', label: 'Fermenting', litres: 40,
            batches: [
              { id: 1, name: '[Demo] German Pilsner #1', batch_number: 1, litres: 20, brew_date: '2026-12-06' },
              { id: 2, name: 'Pale Ale', batch_number: 11, litres: 20, brew_date: '2026-12-06' },
            ],
          },
        ],
      },
      global,
    })
    const links = wrapper.findAll('a, [to]').map((a) => a.text().replace(/\s+/g, ' ').trim())
    expect(wrapper.text()).toContain('[Demo] German Pilsner #1')
    expect(wrapper.text()).not.toContain('#1 #1')
    expect(wrapper.text()).toContain('Pale Ale #11')
    expect(links.length).toBeGreaterThan(0)
  })

  it('counts down the next 14 days', () => {
    const wrapper = mount(UpcomingStrip, {
      props: {
        items: [
          { task_id: 13, batch_id: 34, batch_name: "Autumn's Amber", title: 'Dry Hop', date: '2026-12-13', days_until: 5, is_milestone: true, milestone_type: 'dry_hop' },
          { task_id: 9, batch_id: 34, batch_name: "Autumn's Amber", title: 'Check gravity', date: '2026-12-09', days_until: 1, is_milestone: false, milestone_type: null },
        ],
      },
      global,
    })
    const text = wrapper.text()
    expect(text).toContain('in 5 days')
    expect(text).toContain('tomorrow')
  })

  it('figures say "no data yet" and give sample sizes', () => {
    const wrapper = mount(KeyFigures, { props: { figures: figures() }, global })
    const targets = wrapper.find('[data-testid="figure-targets"]').text()
    expect(targets).toContain('−0.002 vs plan')
    expect(targets).toContain('1 batch')
    expect(targets).toContain('no data yet')
    expect(wrapper.find('[data-testid="figure-next-ready"]').text()).toContain('No ready date planned')
    expect(wrapper.find('[data-testid="figure-litres"]').text()).toBe('50 L')
  })

  it('efficiency is the measured brewhouse figure, labelled like the equipment card', () => {
    const one = mount(KeyFigures, {
      props: { figures: figures({ efficiency: { sample_size: 1, mean_pct: 74.2, source: 'measured' } }) },
      global,
    })
    expect(one.find('[data-testid="figure-efficiency"]').text()).toBe('74% · measured over 1 brew')
    const three = mount(KeyFigures, {
      props: { figures: figures({ efficiency: { sample_size: 3, mean_pct: 71.6, source: 'measured' } }) },
      global,
    })
    expect(three.find('[data-testid="figure-efficiency"]').text()).toBe('72% · measured over 3 brews')
  })

  it('with no brew measured, efficiency keeps "no data yet" and says what it needs', () => {
    const wrapper = mount(KeyFigures, {
      props: { figures: figures({ efficiency: { sample_size: 0, mean_pct: null, source: 'none' } }) },
      global,
    })
    const text = wrapper.find('[data-testid="figure-efficiency"]').text()
    expect(text).toContain('no data yet')
    expect(text).toContain('not measured yet')
    expect(text).not.toContain('%')
  })

  it('health footer reports sensors and phone alerts', () => {
    const wrapper = mount(SystemHealthFooter, {
      props: {
        system: {
          devices_assigned: 2, devices_reporting: 1,
          ntfy: { configured: false, enabled: false, last_status: null, last_sent_at: null },
          app_version: '1.1.1',
        },
      },
      global,
    })
    expect(wrapper.text()).toContain('1 of 2 sensors reporting')
    expect(wrapper.text()).toContain('Phone alerts not set up')
    expect(wrapper.text()).toContain('HoppyBrew 1.1.1')
  })
})

describe('the page', () => {
  const base = (overrides: Partial<DashboardSummary> = {}): DashboardSummary => ({
    generated_at: '2026-12-08T12:00:00Z',
    today: '2026-12-08',
    attention: [],
    vessels: [],
    upcoming: [],
    pipeline: [],
    figures: figures(),
    system: {
      devices_assigned: 0, devices_reporting: 0,
      ntfy: { configured: false, enabled: false, last_status: null, last_sent_at: null },
      app_version: '1.1.1',
    },
    counts: { recipes: 3, batches: 2 },
    ...overrides,
  })

  let originalFetch: typeof fetch
  beforeEach(() => {
    originalFetch = window.fetch
    // A fresh identity and a fresh browser for every test.
    specGlobals.clearNuxtState?.()
    localStorage.clear()
    ;(globalThis as any).definePageMeta = () => undefined
    ;(globalThis as any).useApiConfig = () => ({ buildUrl: (p: string) => `/api${p}` })
  })
  afterEach(() => {
    window.fetch = originalFetch
    vi.restoreAllMocks()
  })

  const json = (body: unknown) =>
    new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
  const account = (role: 'admin' | 'brewer' | 'viewer', id = 1) => ({
    id, username: role, email: `${role}@example.com`, full_name: role, role,
    is_active: true, is_verified: true, created_at: '2026-12-01T00:00:00Z',
  })

  const mountWith = async (
    summary: DashboardSummary,
    who: ReturnType<typeof account> = account('admin')
  ) => {
    window.fetch = vi.fn(async (input: RequestInfo | URL) =>
      String(input).includes('/auth/me') ? json(who) : json(summary)
    ) as unknown as typeof fetch
    const wrapper = mount(Dashboard, { global })
    await flushPromises()
    return wrapper
  }
  const newInstall = () => base({ counts: { recipes: 0, batches: 0 } })

  it('leaves out "Needs attention" and the vessels when there are none', async () => {
    const wrapper = await mountWith(base())
    expect(wrapper.find('[data-testid="attention"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="vessels"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Import Existing Brewfather Data')
    wrapper.unmount()
  })

  it('offers the Brewfather import on an empty install once Getting started is hidden', async () => {
    localStorage.setItem(`${GETTING_STARTED_DISMISSED_KEY}:1`, '1')
    const wrapper = await mountWith(newInstall())
    expect(wrapper.find('[data-testid="getting-started"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Import Existing Brewfather Data')
    wrapper.unmount()
  })

  describe('Getting started', () => {
    it('shows on a new install for an admin, with the four steps as links', async () => {
      const wrapper = await mountWith(newInstall())
      const card = wrapper.find('[data-testid="getting-started"]')
      expect(card.exists()).toBe(true)
      expect(card.findAll('[data-testid="getting-started-step"]')).toHaveLength(4)
      expect(linkTargets(card)).toEqual([
        '/account',
        '/profiles/equipment',
        '/recipes',
        '/imports/brewfather',
        '/ImportXML',
        '/batches/newBatch',
        '/beer-styles',
      ])
      expect(card.find('a[href*="#try-it-with-demo-data"]').exists()).toBe(true)
      // Words between the links keep their spaces.
      expect(card.text()).toContain('Create a recipe, or import yours from Brewfather or BeerXML.')
      // Step 3 carries the import, so the separate prompt is not shown too.
      expect(wrapper.text()).not.toContain('Import Existing Brewfather Data')
      expect(wrapper.get('[data-testid="dashboard-welcome"]').text()).toBe('Welcome to HoppyBrew!')
      wrapper.unmount()
    })

    it('shows for a brewer with a couple of recipes and no batch yet', async () => {
      const wrapper = await mountWith(base({ counts: { recipes: 2, batches: 0 } }), account('brewer', 7))
      expect(wrapper.find('[data-testid="getting-started"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it('hides after dismiss, and stays hidden for that account after a reload', async () => {
      const wrapper = await mountWith(newInstall())
      await wrapper.get('[data-testid="getting-started-dismiss"]').trigger('click')
      expect(wrapper.find('[data-testid="getting-started"]').exists()).toBe(false)
      expect(localStorage.getItem(`${GETTING_STARTED_DISMISSED_KEY}:1`)).toBe('1')
      wrapper.unmount()

      specGlobals.clearNuxtState?.()
      const again = await mountWith(newInstall())
      expect(again.find('[data-testid="getting-started"]').exists()).toBe(false)
      again.unmount()

      // Another account in the same browser still gets it.
      specGlobals.clearNuxtState?.()
      const other = await mountWith(newInstall(), account('brewer', 2))
      expect(other.find('[data-testid="getting-started"]').exists()).toBe(true)
      other.unmount()
    })

    it('is hidden for a viewer, who gets no import prompt either', async () => {
      const wrapper = await mountWith(newInstall(), account('viewer', 3))
      expect(wrapper.find('[data-testid="getting-started"]').exists()).toBe(false)
      expect(wrapper.text()).not.toContain('Import Existing Brewfather Data')
      // A viewer on a new install is still welcomed, not welcomed back.
      expect(wrapper.get('[data-testid="dashboard-welcome"]').text()).toBe('Welcome to HoppyBrew!')
      wrapper.unmount()
    })

    it('is gone once the install is not new: a batch, or enough recipes', async () => {
      for (const counts of [{ recipes: 1, batches: 1 }, { recipes: 5, batches: 0 }]) {
        specGlobals.clearNuxtState?.()
        const wrapper = await mountWith(base({ counts }))
        expect(wrapper.find('[data-testid="getting-started"]').exists()).toBe(false)
        expect(wrapper.get('[data-testid="dashboard-welcome"]').text()).toBe('Welcome back to HoppyBrew!')
        wrapper.unmount()
      }
    })

    it('defines a new install as no batches and fewer than five recipes', () => {
      expect(isNewInstall({ recipes: 0, batches: 0 })).toBe(true)
      expect(isNewInstall({ recipes: 4, batches: 0 })).toBe(true)
      expect(isNewInstall({ recipes: 5, batches: 0 })).toBe(false)
      expect(isNewInstall({ recipes: 0, batches: 1 })).toBe(false)
      expect(isNewInstall(null)).toBe(false)
    })

    it('emits dismiss from its Hide button', async () => {
      const card = mount(GettingStartedCard, { global })
      await card.get('[data-testid="getting-started-dismiss"]').trigger('click')
      expect(card.emitted('dismiss')).toHaveLength(1)
      card.unmount()
    })
  })

  it('a failed refresh keeps the last good summary on screen', async () => {
    const wrapper = await mountWith(base({ vessels: [vessel()] }))
    expect(wrapper.findAll('[data-testid="vessel-tile"]')).toHaveLength(1)
    window.fetch = vi.fn(async () => new Response('nope', { status: 500 })) as unknown as typeof fetch
    vi.spyOn(console, 'error').mockImplementation(() => {})
    await wrapper.find('[data-testid="dashboard-refresh"]').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('[data-testid="vessel-tile"]')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('HTTP 500')
    wrapper.unmount()
  })
})
