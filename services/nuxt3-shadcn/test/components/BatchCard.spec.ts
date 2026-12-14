import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import BatchCard from '@/components/BatchCard.vue'
import type { Batch } from '@/composables/useBatches'
import { atBrewerTime, localDay, restoreClock } from '../utils/brewerClock'

describe('BatchCard.vue', () => {
  const mockBatch: Batch = {
    id: '1',
    recipe_id: '10',
    batch_name: 'Test Batch IPA',
    batch_size: 20,
    status: 'fermenting',
    brew_date: '2024-11-01',
    og: 1.06,
    fg: 1.012,
    abv: 6.2,
    created_at: '2024-11-01',
    updated_at: '2024-11-01',
  }

  it('renders batch information correctly', () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    expect(wrapper.text()).toContain('Test Batch IPA')
    expect(wrapper.text()).toContain('fermenting')
  })

  it('shows the brew date', () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    expect(wrapper.text()).toContain('Brew Date:')
  })

  /**
   * "Days in Stage" used to be printed for every batch, from
   * `fermentation_start_date || brew_date || created_at`. The first of those
   * columns **has never existed**, so in practice the badge was the age of the
   * beer rather than the time in the stage: the same number on a batch in
   * planning as on one in packaging, and 1,800-odd days on a batch archived in
   * 2021. #368 gave the app one definition of a phase start, and
   * this card now shows the row only when that definition has an answer.
   *
   * This batch is `fermenting`, which no column dates, and the card is given
   * no workflow history -- the batch list loads 34 batches and will not make
   * 34 extra requests for a badge. So there is nothing to show, and nothing is
   * shown.
   */
  it('hides days in stage when nothing records when the stage started', () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    expect(wrapper.find('[data-testid="batch-card-days"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Days in Stage:')
    // And in particular not a 0, which is what the house rule is about.
    expect(wrapper.text()).not.toContain('0 days')
  })

  it('shows days in stage for a phase that has a date column', () => {
    const wrapper = mount(BatchCard, {
      props: {
        // `conditioning` is dated by `conditioning_start_date`, so this one
        // has a real answer without any history.
        batch: {
          ...mockBatch,
          status: 'conditioning',
          // Today on the brewer's calendar, as the card counts (#604). This
          // was the UTC day, which is yesterday for the first hour after
          // local midnight in Central Europe, and the card then said "2 days".
          conditioning_start_date: localDay(),
        } as Batch,
      },
    })

    expect(wrapper.text()).toContain('Days in Stage:')
    // Day 1 is the day it went in, which is how a brewer counts.
    expect(wrapper.find('[data-testid="batch-card-days"]').text()).toBe('1 day')
  })

  describe('just after midnight, while UTC is still on the day before', () => {
    beforeEach(() => atBrewerTime())
    afterEach(restoreClock)

    const daysShown = (conditioning_start_date: string) =>
      mount(BatchCard, {
        props: {
          batch: { ...mockBatch, status: 'conditioning', conditioning_start_date } as Batch,
        },
      })
        .find('[data-testid="batch-card-days"]')
        .text()

    it('counts from the local day', () => {
      // 00:30 on the 12th in Central Europe; 23:30 on the 11th in UTC.
      expect(localDay()).toBe('2026-12-12')
      expect(new Date().toISOString().slice(0, 10)).toBe('2026-12-11')

      expect(daysShown('2026-12-12')).toBe('1 day')
      expect(daysShown('2026-12-11')).toBe('2 days')
    })
  })

  it('displays gravity readings when available', () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    expect(wrapper.text()).toContain('1.060') // measured OG
    expect(wrapper.text()).toContain('1.012') // measured FG
  })

  it('handles different batch statuses', () => {
    const completedBatch: Batch = { ...mockBatch, status: 'complete' }
    const wrapper = mount(BatchCard, {
      props: {
        batch: completedBatch,
      },
    })

    expect(wrapper.text()).toContain('complete')
  })

  it('emits edit when view clicked', async () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    const buttons = wrapper.findAll('button')
    await buttons[0].trigger('click')
    expect(wrapper.emitted()).toHaveProperty('edit')
  })

  it('emits delete when delete clicked', async () => {
    const wrapper = mount(BatchCard, {
      props: {
        batch: mockBatch,
      },
    })

    const buttons = wrapper.findAll('button')
    await buttons[1].trigger('click')
    expect(wrapper.emitted()).toHaveProperty('delete')
  })
})
