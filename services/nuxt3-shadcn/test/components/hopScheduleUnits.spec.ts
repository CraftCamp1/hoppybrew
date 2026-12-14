/**
 * The hop schedule optimizer posts grams and litres (T12, GitHub #401).
 *
 * This is the one Tools tab besides Priming that asks the backend, so it is
 * the one that would have 422'd the moment the endpoint was renamed. The test
 * reads the request body that actually goes out, rather than the component's
 * intent: `batch_size_l` and `amount_g`, with no `batch_size_gal` or
 * `amount_oz` anywhere in it.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import HopScheduleOptimizer from '@/components/tools/HopScheduleOptimizer.vue'

const ANSWER = {
  total_ibu: 38.8,
  hop_contributions: [
    {
      name: 'Magnum',
      time_min: 60,
      amount_g: 28,
      ibu: 38.8,
      utilization: 23.1,
      type: 'Bittering',
      form: 'Pellet',
    },
  ],
}

let bodies: Array<Record<string, unknown>>

beforeEach(() => {
  bodies = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_url: string, init: RequestInit = {}) => {
      if (init.body) bodies.push(JSON.parse(init.body as string))
      return {
        ok: true,
        status: 200,
        json: async () => ANSWER,
      } as unknown as Response
    })
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const mountOptions = {
  global: {
    stubs: {
      Dialog: { template: '<div><slot /></div>' },
      DialogContent: { template: '<div><slot /></div>' },
      DialogHeader: { template: '<div><slot /></div>' },
      DialogTitle: { template: '<div><slot /></div>' },
      DialogDescription: { template: '<div><slot /></div>' },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
    },
  },
}

describe('HopScheduleOptimizer units', () => {
  it('asks for the batch in litres and each addition in grams', () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    const batchLabel = wrapper
      .findAll('label')
      .find((l) => l.attributes('for') === 'batch-size')
    expect(batchLabel?.text()).toBe('Batch Size (L)')
    expect(
      (wrapper.find('#batch-size').element as HTMLInputElement).value
    ).toBe('20')
  })

  it('posts batch_size_l and amount_g', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    // Add an addition, then calculate.
    await (wrapper.vm as any).addHop()
    await flushPromises()
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()

    expect(bodies).toHaveLength(1)
    const body = bodies[0] as {
      batch_size_l: number
      hops: Array<Record<string, unknown>>
    }
    expect(body.batch_size_l).toBe(20)
    expect(body.hops[0].amount_g).toBe(28)
    expect(JSON.stringify(body)).not.toContain('batch_size_gal')
    expect(JSON.stringify(body)).not.toContain('amount_oz')
  })

  it('shows the contribution weight in grams', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).addHop()
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()

    expect(wrapper.text()).toContain('28 g')
    expect(wrapper.text()).not.toContain(' oz')
  })

  // #542: the backend now ranks substitutes by closeness to this alpha, so
  // the dialog says so -- the Match column is no longer the sort order.
  it('asks for substitutes near the hop alpha and says they are ordered by it', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).showSubstitutions('Cascade', 5.5)
    await flushPromises()

    expect(bodies.at(-1)).toEqual({ hop_name: 'Cascade', alpha_acid: 5.5 })
    expect(wrapper.text()).toContain('closest alpha acid to 5.5% first')
  })

  it('asks without an alpha when the alpha box is empty', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).showSubstitutions('Cascade', '')
    await flushPromises()

    expect(bodies.at(-1)).toEqual({ hop_name: 'Cascade' })
    expect(wrapper.text()).not.toContain('closest alpha acid')
  })
})
