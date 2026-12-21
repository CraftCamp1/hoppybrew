/**
 * The conditioning phase (T7b2, T7c, reworked for 2.3.0).
 *
 * Kegging or bottling is the step into conditioning, so the page follows how
 * the beer was packaged, in at most three cards: the summary (with Edit and
 * Finish), then the carbonation guide for kegs, the bottle card for bottles,
 * or one prompt when nothing is recorded yet, then the trend. Held in place
 * here: no status leaves this component except Finish's `complete-batch`;
 * the record reads "not recorded" where nothing was; days are never counted
 * from a date that does not exist; the temperature shows once; cold crash and
 * dry hop are not here any more (they happen in the fermenter).
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'

const mountPhase = (batch: any) =>
  mount(BatchConditioningPhase, {
    props: { batch },
    global: {
      stubs: {
        Icon: true,
        // Both sheets have their own specs; here they only have to report
        // whether, and how, they were opened.
        BatchPackagingSheet: {
          props: ['open', 'batch', 'recordOnly', 'preset'],
          template:
            '<div data-testid="sheet" :data-open="String(open)" :data-record-only="String(recordOnly)" :data-preset="String(preset)" />',
        },
        BatchConditioningSheet: {
          props: ['open', 'batch'],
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

const sheet = (wrapper: ReturnType<typeof mountPhase>) =>
  wrapper.find('[data-testid="sheet"]')

/** Today, plus `days` (minus for the past), as a date column reads. */
const dayFromToday = (days: number) => {
  const d = new Date()
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() + days)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}
const daysAgo = (days: number) => dayFromToday(-days)

const KEGGED = {
  id: 11,
  status: 'conditioning',
  packaging_date: '2026-12-14',
  package_type: 'keg',
  packaged_volume_l: 19,
  carbonation_method: 'forced',
  conditioning_start_date: '2026-12-14',
  conditioning_temp_c: 3,
}

const BOTTLED = {
  id: 12,
  status: 'conditioning',
  packaging_date: '2026-12-01',
  package_type: 'bottles',
  carbonation_method: 'priming',
  priming_sugar_type: 'corn',
  priming_sugar_g: 120,
  target_co2_volumes: 2.4,
  conditioning_start_date: '2026-12-01',
  conditioning_temp_c: 20,
}

/** Live's batch 34: moved here with the status button, nothing recorded. */
const UNRECORDED = {
  id: 34,
  status: 'conditioning',
  conditioning_start_date: '2026-12-21',
  conditioning_temp_c: 3,
}

describe('BatchConditioningPhase: at most three cards', () => {
  it('kegs: the summary, the carbonation guide and the trend', () => {
    const wrapper = mountPhase(KEGGED)
    expect(wrapper.find('[data-testid="conditioning-summary"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="bottle-conditioning"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-prompt"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="tracker-stub"]').exists()).toBe(true)
  })

  it('bottles: the summary, the bottle card and the trend', () => {
    const wrapper = mountPhase(BOTTLED)
    expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(false)
    const card = wrapper.find('[data-testid="bottle-conditioning"]')
    expect(card.exists()).toBe(true)
    expect(wrapper.find('[data-testid="bottle-guidance"]').text()).toBe(
      'Keep the bottles at 18–22 °C for about 2–3 weeks, then chill one and test it.'
    )
    const priming = wrapper.find('[data-testid="priming-record"]').text()
    expect(priming).toContain('Corn sugar (dextrose)')
    expect(priming).toContain('120 g')
    expect(priming).toContain('2.4 volumes')
  })

  it('suggests a test two weeks after bottling, or on the ready date', () => {
    expect(
      mountPhase(BOTTLED).find('[data-testid="bottle-test-date"]').text()
    ).toContain('15 Dec 2026')
    expect(
      mountPhase({ ...BOTTLED, ready_to_drink_date: '2026-12-22' })
        .find('[data-testid="bottle-test-date"]')
        .text()
    ).toContain('22 Dec 2026')
  })

  it('has no cold crash or dry hop card any more', () => {
    const wrapper = mountPhase(KEGGED)
    expect(wrapper.find('[data-testid="conditioning-tasks"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Cold crash')
  })

  it('has no planned packaging row any more', () => {
    const wrapper = mountPhase({ ...UNRECORDED, planned_packaging_date: '2026-12-20' })
    expect(wrapper.text()).not.toContain('Planned packaging')
    expect(wrapper.text()).not.toContain('plan to package')
  })
})

describe('BatchConditioningPhase: no packaging record yet', () => {
  it('asks how it was packaged instead of a guide', () => {
    const wrapper = mountPhase(UNRECORDED)
    expect(wrapper.find('[data-testid="packaging-prompt"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="conditioning-headline"]').text()).toContain(
      'not recorded yet'
    )
  })

  it.each([
    ['prompt-kegs', 'keg'],
    ['prompt-bottles', 'bottles'],
  ])('%s opens the sheet in record-only mode with %s preset', async (button, preset) => {
    const wrapper = mountPhase(UNRECORDED)
    expect(sheet(wrapper).attributes('data-open')).toBe('false')

    await wrapper.find(`[data-testid="${button}"]`).trigger('click')

    expect(sheet(wrapper).attributes('data-open')).toBe('true')
    expect(sheet(wrapper).attributes('data-record-only')).toBe('true')
    expect(sheet(wrapper).attributes('data-preset')).toBe(preset)
    // No status, by any route.
    expect(wrapper.emitted('complete-batch')).toBeUndefined()
    const payloads = (wrapper.emitted('update-batch') ?? []).flat()
    expect(
      payloads.some((p) => typeof p === 'object' && p !== null && 'status' in p)
    ).toBe(false)
  })

  it('offers no Finish without a record (the server refuses it, #640)', () => {
    const wrapper = mountPhase(UNRECORDED)
    expect(wrapper.find('[data-testid="finish-batch"]').exists()).toBe(false)
  })

  it('passes a recorded run up to the page', async () => {
    const wrapper = mountPhase(UNRECORDED)
    await (wrapper.findComponent('[data-testid="sheet"]') as any).vm.$emit(
      'packaged',
      { batch: { id: 34, status: 'conditioning' } }
    )
    expect(wrapper.emitted('packaged')).toHaveLength(1)
  })

  it('treats a legacy packaging batch as conditioning', () => {
    const wrapper = mountPhase({ ...UNRECORDED, status: 'packaging' })
    expect(wrapper.find('[data-testid="packaging-prompt"]').exists()).toBe(true)
  })
})

describe('BatchConditioningPhase: Finish', () => {
  it('asks the page to complete the batch', async () => {
    const wrapper = mountPhase(KEGGED)
    await wrapper.find('[data-testid="finish-batch"]').trigger('click')
    expect(wrapper.emitted('complete-batch')).toHaveLength(1)
  })

  it('says, without blocking, when the ready date is still ahead', () => {
    const wrapper = mountPhase({ ...KEGGED, ready_to_drink_date: dayFromToday(3) })
    expect(wrapper.find('[data-testid="not-ready-warning"]').text()).toContain('3 days')
    expect(wrapper.find('[data-testid="finish-batch"]').exists()).toBe(true)
  })

  it('opens the record-only sheet to edit the packaging', async () => {
    const wrapper = mountPhase(KEGGED)
    await wrapper.find('[data-testid="edit-packaging"]').trigger('click')
    expect(sheet(wrapper).attributes('data-open')).toBe('true')
    expect(sheet(wrapper).attributes('data-record-only')).toBe('true')
  })

  it('offers nothing to do on a finished batch viewed here', () => {
    for (const status of ['complete', 'archived']) {
      const wrapper = mountPhase({ ...KEGGED, status })
      expect(wrapper.find('[data-testid="finish-batch"]').exists(), status).toBe(false)
      expect(wrapper.find('[data-testid="edit-packaging"]').exists(), status).toBe(false)
      expect(wrapper.find('[data-testid="guide-stub"]').exists(), status).toBe(false)
      expect(wrapper.find('[data-testid="packaging-prompt"]').exists(), status).toBe(false)
      expect(wrapper.find('[data-testid="conditioning-headline"]').text()).toBe(
        'The conditioning record for this batch.'
      )
    }
  })
})

describe('BatchConditioningPhase: the summary', () => {
  it('reads an empty record as "not recorded", never as 0', () => {
    const wrapper = mountPhase({ id: 4, status: 'conditioning' })

    const record = wrapper.find('[data-testid="conditioning-record"]')
    expect(record.text()).toContain('not recorded')
    expect(record.text()).not.toContain('0')
    // No start date means no day count at all -- not day zero.
    expect(wrapper.find('[data-testid="conditioning-days"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="conditioning-notes-text"]').exists()).toBe(false)
  })

  it('shows how it was packaged, when it started, the ready date and the notes', () => {
    const wrapper = mountPhase({
      ...BOTTLED,
      packaged_volume_l: 18.5,
      ready_to_drink_date: '2026-12-15',
      conditioning_notes: 'In the cupboard under the stairs.',
    })

    const text = wrapper.find('[data-testid="conditioning-record"]').text()
    expect(text).toContain('Bottles, 18.5 L')
    expect(text).toContain('1 Dec 2026')
    expect(text).toContain('20 °C')
    expect(text).toContain('15 Dec 2026')
    expect(wrapper.find('[data-testid="conditioning-notes-text"]').text()).toBe(
      'In the cupboard under the stairs.'
    )
  })

  it('shows the temperature once: in the guide for kegs', () => {
    const kegged = mountPhase(KEGGED).find('[data-testid="conditioning-record"]').text()
    expect(kegged).not.toContain('Temperature')
    const unrecorded = mountPhase(UNRECORDED).find('[data-testid="conditioning-record"]').text()
    expect(unrecorded).toContain('Temperature')
    expect(unrecorded).toContain('3 °C')
  })

  it('starts on the packaging date when no start date is recorded', () => {
    const wrapper = mountPhase({ ...KEGGED, conditioning_start_date: null, packaging_date: daysAgo(4) })
    expect(wrapper.find('[data-testid="conditioning-days"]').text()).toContain('5 days')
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

    expect(wrapper.find('[data-testid="conditioning-days"]').text()).toContain('14 days')
  })

  it('shows no count for a start date in the future', () => {
    const wrapper = mountPhase({
      id: 11,
      status: 'conditioning',
      conditioning_start_date: dayFromToday(3),
    })

    expect(wrapper.find('[data-testid="conditioning-days"]').exists()).toBe(false)
  })

  it('opens the conditioning sheet and passes a save up to the page', async () => {
    const wrapper = mountPhase({ id: 11, status: 'conditioning' })
    const condSheet = () => wrapper.find('[data-testid="cond-sheet"]')

    expect(condSheet().attributes('data-open')).toBe('false')
    await wrapper.find('[data-testid="open-conditioning-sheet"]').trigger('click')
    expect(condSheet().attributes('data-open')).toBe('true')

    await (wrapper.findComponent('[data-testid="cond-sheet"]') as any).vm.$emit('saved')
    expect(wrapper.emitted('conditioning-saved')).toHaveLength(1)
  })

  it('shows the whole-batch trend, marked from where conditioning started', () => {
    const wrapper = mountPhase(KEGGED)
    const tracker = wrapper.find('[data-testid="tracker-stub"]')
    expect(tracker.attributes('data-phase')).toBe('conditioning')
    expect(tracker.attributes('data-start')).toBe('2026-12-14')
    expect(tracker.attributes('data-packaged')).toBe('2026-12-14')
  })
})
