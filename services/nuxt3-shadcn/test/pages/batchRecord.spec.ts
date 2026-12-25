import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import RecordPage from '@/pages/batches/record.vue'

const batch = (id: number, over = {}) => ({
  id, batch_name: `Batch ${id}`, status: 'complete', brew_date: '2025-03-01T00:00:00Z', batch_size: 20, beverage_type: 'beer', ...over,
})
const batches = ref<ReturnType<typeof batch>[]>([])
const fetchAll = vi.fn()

const open = async () => {
  const page = mount(RecordPage, { global: { stubs: { NuxtLink: { template: '<a><slot /></a>' }, Icon: true } } })
  await flushPromises()
  return page
}

beforeEach(() => {
  localStorage.clear()
  fetchAll.mockClear()
  vi.stubGlobal('useBatches', () => ({ batches, loading: ref(false), error: ref(null), fetchAll }))
})

describe('the yearly record page', () => {
  it('adds up the litres and marks the planned ones', async () => {
    batches.value = [batch(1, { packaged_volume_l: 18.5 }), batch(2)]
    const page = await open()
    expect(fetchAll).toHaveBeenCalledOnce()
    expect(page.get('[data-testid="record-sheet"] h2').text()).toBe('Brewed at home in 2025')
    expect(page.findAll('tbody tr').map((row) => row.findAll('td').at(-1)!.text())).toEqual(['18.5', '20.0 *'])
    expect(page.get('[data-testid="record-total"]').text()).toBe('38.5')
    expect(page.get('[data-testid="record-only-beverage"]').text()).toBe('Beer')
    expect(page.text()).toContain('Planned size, not measured.')
  })

  it('names the drink on every row when there is more than one', async () => {
    batches.value = [batch(1), batch(2, { beverage_type: 'cider' })]
    const page = await open()
    expect(page.findAll('tbody tr').map((row) => row.findAll('td')[3].text())).toEqual(['Beer', 'Cider'])
    expect(page.find('[data-testid="record-only-beverage"]').exists()).toBe(false)
  })

  it('prints, and has nothing to print without a batch', async () => {
    const print = vi.fn()
    vi.stubGlobal('print', print)
    batches.value = [batch(1)]
    const page = await open()
    await page.get('[data-testid="record-print"]').trigger('click')
    expect(print).toHaveBeenCalledOnce()

    batches.value = []
    const empty = await open()
    expect(empty.find('[data-testid="record-sheet"]').exists()).toBe(false)
    expect(empty.get('[data-testid="record-print"]').attributes('disabled')).toBeDefined()
  })
})
