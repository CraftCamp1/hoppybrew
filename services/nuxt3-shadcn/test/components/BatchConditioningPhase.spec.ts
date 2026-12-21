/**
 * The conditioning phase card (T7b2 and T7c).
 *
 * Two things are held in place here. The T7b2 rule: no status leaves this
 * component by any route -- "Package Beer" opens the sheet, and a batch
 * reaches `packaging` only as the result of a successful
 * `POST /batches/{id}/package`. And the T7c rules: the card shows what was
 * recorded, shows "not recorded" where nothing was, never counts days from a
 * date that does not exist, and surfaces the cold-crash and dry-hop
 * milestones it reads out of `batch_tasks` without owning them.
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'
import type { BatchTask } from '@/composables/useBatches'

const task = (over: Partial<BatchTask>): BatchTask =>
  ({
    id: 1,
    batch_id: 1,
    parent_id: null,
    title: 'Cold Crash',
    is_milestone: true,
    milestone_type: 'cold_crash',
    scheduled_date: null,
    duration_days: null,
    completed_at: null,
    notes: null,
    sort_order: 0,
    ...over,
  }) as BatchTask

const mountPhase = (batch: any, tasks: BatchTask[] = []) =>
  mount(BatchConditioningPhase, {
    props: { batch, tasks },
    global: {
      stubs: {
        Icon: true,
        // Both sheets have their own specs; here they only have to report
        // whether they were opened.
        BatchPackagingSheet: {
          props: ['open', 'batch'],
          template: '<div data-testid="sheet" :data-open="String(open)" />',
        },
        BatchConditioningSheet: {
          props: ['open', 'batch', 'tasks'],
          template:
            '<div data-testid="cond-sheet" :data-open="String(open)" />',
        },
        // Their own specs; here only whether, and with what, they are shown.
        BatchCarbonationGuide: {
          props: ['batch'],
          template: '<div data-testid="guide-stub" />',
        },
        FermentationTracker: {
          props: ['batchId', 'phase', 'conditioningStart', 'packagedOn', 'asBrewed'],
          template:
            '<div data-testid="tracker-stub" :data-phase="phase" :data-start="conditioningStart" :data-packaged="packagedOn" />',
        },
      },
    },
  })

const sheetOpen = (wrapper: ReturnType<typeof mountPhase>) =>
  wrapper.find('[data-testid="sheet"]').attributes('data-open')

/** Today, minus `days`, as a date column reads. */
const daysAgo = (days: number) => {
  const d = new Date()
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() - days)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

describe('BatchConditioningPhase: packaging (T7b2)', () => {
  it('opens the packaging sheet rather than changing the status', async () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' })

    expect(sheetOpen(wrapper)).toBe('false')

    await wrapper.find('[data-testid="open-packaging-sheet"]').trigger('click')

    expect(sheetOpen(wrapper)).toBe('true')
    // No status, by any route.
    expect(wrapper.emitted('package-batch')).toBeUndefined()
    const payloads = (wrapper.emitted('update-batch') ?? []).flat()
    expect(
      payloads.some(
        (p) => typeof p === 'object' && p !== null && 'status' in p
      )
    ).toBe(false)
  })

  it('refuses to open on a batch that is not conditioning', async () => {
    // Viewing a phase is not being in it: the phase icons reach this card on
    // an archived batch too, and the endpoint would refuse that save (#399).
    // Saying so beats opening a form that cannot be saved.
    const wrapper = mountPhase({ id: 4, status: 'archived' })
    const button = wrapper.find('[data-testid="open-packaging-sheet"]')

    expect(button.attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Move it back to conditioning')
  })

  it('passes a packaged run up to the page', async () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' })

    // `findComponent` with a selector is typed as a `WrapperLike`, which has
    // no `vm`; the stub is a component and does.
    await (wrapper.findComponent('[data-testid="sheet"]') as any).vm.$emit(
      'packaged',
      { batch: { id: 11, status: 'packaging' } }
    )

    expect(wrapper.emitted('packaged')).toHaveLength(1)
  })
})

describe('BatchConditioningPhase: the record (T7c)', () => {
  it('reads an empty record as "not recorded", never as 0', () => {
    // Live's batch 4 on the day this ships: `0066` adds the columns and
    // backfills nothing, so every one of the four is null.
    const wrapper = mountPhase({ id: 4, status: 'conditioning' })

    const record = wrapper.find('[data-testid="conditioning-record"]')
    expect(record.text()).toContain('not recorded')
    expect(record.text()).not.toContain('0')
    // No start date means no day count at all -- not day zero.
    expect(wrapper.find('[data-testid="conditioning-days"]').exists()).toBe(
      false
    )
    expect(wrapper.find('[data-testid="conditioning-notes-text"]').exists()).toBe(
      false
    )
  })

  it('shows the four recorded values', () => {
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: '2026-10-10',
      conditioning_temp_c: 2.5,
      planned_packaging_date: '2026-10-24',
      conditioning_notes: 'Gelatine on the 12th.',
    })

    const text = wrapper.text()
    expect(text).toContain('10 Oct 2026')
    expect(text).toContain('2.5 C')
    expect(text).toContain('24 Oct 2026')
    expect(
      wrapper.find('[data-testid="conditioning-notes-text"]').text()
    ).toBe('Gelatine on the 12th.')
  })

  it('counts the day it went in as day 1', () => {
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: daysAgo(0),
    })

    const panel = wrapper.find('[data-testid="conditioning-days"]')
    expect(panel.text()).toContain('1')
    expect(panel.text()).toContain('day')
    expect(panel.text()).not.toContain('days')
  })

  it('counts whole days from the start date', () => {
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: daysAgo(13),
    })

    expect(wrapper.find('[data-testid="conditioning-days"]').text()).toContain(
      '14 days'
    )
  })

  it('shows no count for a start date in the future', () => {
    // A correction in progress, not a beer that has been conditioning for
    // minus three days.
    const d = new Date()
    d.setDate(d.getDate() + 3)
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: d.toISOString().slice(0, 10),
    })

    expect(wrapper.find('[data-testid="conditioning-days"]').exists()).toBe(
      false
    )
  })

  it('opens the conditioning sheet and passes a save up to the page', async () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' })
    const sheet = () => wrapper.find('[data-testid="cond-sheet"]')

    expect(sheet().attributes('data-open')).toBe('false')
    await wrapper.find('[data-testid="open-conditioning-sheet"]').trigger('click')
    expect(sheet().attributes('data-open')).toBe('true')

    await (wrapper.findComponent('[data-testid="cond-sheet"]') as any).vm.$emit(
      'saved'
    )
    expect(wrapper.emitted('conditioning-saved')).toHaveLength(1)
  })
})

describe('BatchConditioningPhase: the dated actions (T7c)', () => {
  it('lists the cold crash and dry hop milestones, dry hop first', () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' }, [
      task({ id: 2, title: 'Cold Crash', milestone_type: 'cold_crash', scheduled_date: '2026-10-15' }),
      task({ id: 1, title: 'Dry Hop', milestone_type: 'dry_hop', scheduled_date: '2026-10-06' }),
    ])

    const items = wrapper.findAll('[data-testid="conditioning-tasks"] li')
    expect(items).toHaveLength(2)
    // In the order they happen, not the order they arrived.
    expect(items[0].text()).toContain('Dry Hop')
    expect(items[0].text()).toContain('6 Oct 2026')
    expect(items[1].text()).toContain('Cold Crash')
  })

  it('shows a milestone with no date as not scheduled', () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' }, [
      task({ id: 2, scheduled_date: null }),
    ])

    expect(
      wrapper.find('[data-testid="conditioning-tasks"]').text()
    ).toContain('not scheduled')
  })

  it('leaves out the milestones of other phases', () => {
    // This card is about conditioning. Brew day belongs to the brew-day card,
    // and `keg_day` is represented by the planned packaging date instead.
    const wrapper = mountPhase({ id: 11, status: 'conditioning' }, [
      task({ id: 1, title: 'Brew Day', milestone_type: 'brew_day', scheduled_date: '2026-10-01' }),
      task({ id: 2, title: 'Kegging Day', milestone_type: 'keg_day', scheduled_date: '2026-10-24' }),
      task({ id: 3, title: 'Ready', milestone_type: 'ready', scheduled_date: '2026-11-07' }),
      task({ id: 4, title: 'Water Collection', is_milestone: false, milestone_type: null, scheduled_date: '2026-09-30' }),
    ])

    expect(wrapper.find('[data-testid="conditioning-tasks"]').exists()).toBe(
      false
    )
  })

  it('hides the card entirely when there are no such milestones', () => {
    // Live's batch 4 has no milestone tasks at all; an empty card saying so
    // would be noise on a phone.
    const wrapper = mountPhase({ id: 4, status: 'conditioning' })

    expect(wrapper.find('[data-testid="conditioning-tasks"]').exists()).toBe(
      false
    )
  })
})

describe('BatchConditioningPhase: carbonating in the keg', () => {
  it('shows the carbonation guide while the batch is conditioning', () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' })
    expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(true)
  })

  it('leaves the guide out for bottles or a primed batch', () => {
    for (const batch of [
      { id: 11, status: 'conditioning', package_type: 'bottles' },
      { id: 11, status: 'conditioning', carbonation_method: 'priming' },
      { id: 11, status: 'archived' },
    ]) {
      const wrapper = mountPhase(batch)
      expect(wrapper.find('[data-testid="guide-stub"]').exists(), JSON.stringify(batch)).toBe(false)
    }
  })

  it('shows the whole-batch trend, marked from where conditioning started', () => {
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: '2026-12-14',
    })
    const tracker = wrapper.find('[data-testid="tracker-stub"]')
    expect(tracker.exists()).toBe(true)
    expect(tracker.attributes('data-phase')).toBe('conditioning')
    expect(tracker.attributes('data-start')).toBe('2026-12-14')
  })
})
