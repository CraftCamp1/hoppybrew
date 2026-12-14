import { mount } from '@vue/test-utils'
import { describe, it, expect } from 'vitest'
import BatchGanttTimeline from '@/components/batch/BatchGanttTimeline.vue'
import type { Batch } from '@/composables/useBatches'

describe('BatchGanttTimeline.vue', () => {
  const mockBatches: Batch[] = [
    {
      id: '1',
      recipe_id: '10',
      batch_name: 'IPA Batch #1',
      batch_size: 20,
      status: 'fermenting',
      brew_date: '2024-12-01T00:00:00Z',
      created_at: '2024-12-01T00:00:00Z',
    },
    {
      id: '2',
      recipe_id: '11',
      batch_name: 'Stout Batch #2',
      batch_size: 25,
      status: 'conditioning',
      brew_date: '2024-11-15T00:00:00Z',
      created_at: '2024-11-15T00:00:00Z',
    },
    {
      id: '3',
      recipe_id: '12',
      batch_name: 'Lager Batch #3',
      batch_size: 30,
      status: 'complete',
      brew_date: '2024-10-20T00:00:00Z',
      created_at: '2024-10-20T00:00:00Z',
    },
  ]

  it('renders the timeline card with correct title', () => {
    const wrapper = mount(BatchGanttTimeline, {
      props: {
        batches: mockBatches,
      },
    })

    expect(wrapper.text()).toContain('Batches by phase')
    expect(wrapper.text()).toContain('3 batches')
  })

  it('displays empty state when no batches', () => {
    const wrapper = mount(BatchGanttTimeline, {
      props: {
        batches: [],
      },
    })

    expect(wrapper.text()).toContain('No batches with a brew date to display')
  })

  it('shows the phase legend', () => {
    const wrapper = mount(BatchGanttTimeline, {
      props: {
        batches: mockBatches,
      },
    })

    // Legend uses the Gantt phase labels (not raw batch statuses).
    expect(wrapper.text()).toContain('Brew Day')
    expect(wrapper.text()).toContain('Fermentation')
    expect(wrapper.text()).toContain('Cold Crash')
    expect(wrapper.text()).toContain('Conditioning')
    expect(wrapper.text()).toContain('Ready to Drink')
  })

  it('renders a row per batch with its name and status', () => {
    const wrapper = mount(BatchGanttTimeline, {
      props: {
        batches: mockBatches,
      },
    })

    for (const batch of mockBatches) {
      expect(wrapper.text()).toContain(batch.batch_name)
    }
    // Statuses present in the mock data are rendered on their rows.
    expect(wrapper.text()).toContain('fermenting')
    expect(wrapper.text()).toContain('conditioning')
    expect(wrapper.text()).toContain('complete')
  })
})
