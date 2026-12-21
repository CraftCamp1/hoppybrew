/**
 * The conditioning phase: the page (`FermentationTracker` with
 * `phase="conditioning"`, its own spec) and the two sheets it opens.
 *
 * Held in place here: the tracker gets the batch and nothing of the
 * fermentation; the page's requests open the conditioning sheet and the
 * packaging sheet in its record-only mode; and no status leaves this
 * component except Finish's `complete-batch`.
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
          template: '<div data-testid="cond-sheet" :data-open="String(open)" />',
        },
        // The page itself: test/components/FermentationTrackerKeg.spec.ts.
        FermentationTracker: {
          props: ['batchId', 'phase', 'batch', 'plan', 'asBrewed'],
          emits: ['finish', 'open-packaging', 'open-conditioning'],
          template:
            '<div data-testid="tracker-stub" :data-phase="phase" :data-batch="batch && batch.id" :data-plan="String(plan)" :data-as-brewed="String(asBrewed)" />',
        },
      },
    },
  })

const sheet = (wrapper: ReturnType<typeof mountPhase>) => wrapper.find('[data-testid="sheet"]')
const condSheet = (wrapper: ReturnType<typeof mountPhase>) => wrapper.find('[data-testid="cond-sheet"]')
const tracker = (wrapper: ReturnType<typeof mountPhase>) =>
  wrapper.findComponent('[data-testid="tracker-stub"]') as any

const KEGGED = {
  id: 11,
  status: 'conditioning',
  packaging_date: '2026-12-14',
  package_type: 'keg',
  packaged_volume_l: 19,
  carbonation_method: 'forced',
  conditioning_start_date: '2026-12-14',
  conditioning_temp_c: 3,
  as_brewed: { og: 1.052 },
}

describe('BatchConditioningPhase', () => {
  it('is the conditioning page and its two sheets, nothing stacked beside them', () => {
    const wrapper = mountPhase(KEGGED)
    expect(tracker(wrapper).attributes('data-phase')).toBe('conditioning')
    expect(tracker(wrapper).attributes('data-batch')).toBe('11')
    for (const id of ['conditioning-summary', 'carbonation-guide', 'bottle-conditioning', 'packaging-prompt']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
    }
    expect(sheet(wrapper).attributes('data-open')).toBe('false')
    expect(condSheet(wrapper).attributes('data-open')).toBe('false')
  })

  it('hands the page nothing of the fermentation', () => {
    const wrapper = mountPhase(KEGGED)
    expect(tracker(wrapper).attributes('data-plan')).toBe('undefined')
    expect(tracker(wrapper).attributes('data-as-brewed')).toBe('undefined')
  })

  it.each([
    ['keg', 'keg'],
    ['bottles', 'bottles'],
    [null, 'null'],
  ])('opens the packaging sheet in record-only mode with the %s preset', async (preset, shown) => {
    const wrapper = mountPhase(KEGGED)
    await tracker(wrapper).vm.$emit('open-packaging', preset)
    expect(sheet(wrapper).attributes('data-open')).toBe('true')
    expect(sheet(wrapper).attributes('data-record-only')).toBe('true')
    expect(sheet(wrapper).attributes('data-preset')).toBe(shown)
    // No status, by any route.
    expect(wrapper.emitted('complete-batch')).toBeUndefined()
    const payloads = (wrapper.emitted('update-batch') ?? []).flat()
    expect(payloads.some((p) => typeof p === 'object' && p !== null && 'status' in p)).toBe(false)
  })

  it('opens the conditioning sheet', async () => {
    const wrapper = mountPhase(KEGGED)
    await tracker(wrapper).vm.$emit('open-conditioning')
    expect(condSheet(wrapper).attributes('data-open')).toBe('true')
    expect(sheet(wrapper).attributes('data-open')).toBe('false')
  })

  it('asks the page above to complete the batch on Finish', async () => {
    const wrapper = mountPhase(KEGGED)
    await tracker(wrapper).vm.$emit('finish')
    expect(wrapper.emitted('complete-batch')).toHaveLength(1)
  })

  it('passes a recorded run and a saved record up to the page', async () => {
    const wrapper = mountPhase(KEGGED)
    await (wrapper.findComponent('[data-testid="sheet"]') as any).vm.$emit('packaged', {
      batch: { id: 11, status: 'conditioning' },
    })
    await (wrapper.findComponent('[data-testid="cond-sheet"]') as any).vm.$emit('saved')
    expect(wrapper.emitted('packaged')).toHaveLength(1)
    expect(wrapper.emitted('conditioning-saved')).toHaveLength(1)
  })
})
