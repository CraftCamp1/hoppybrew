/** Find shops, the "Delivers to" box, and the two groups of the supplier page's data. */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import FindShopsDialog from '@/components/suppliers/FindShopsDialog.vue'
import SupplierDeliversTo from '@/components/suppliers/SupplierDeliversTo.vue'

const home = ref<string | null>('SK')
const setHome = (code: string | null) => { home.value = code }
vi.mock('@/composables/useHomeCountry', () => ({ useHomeCountry: () => ({ home, setHome, loadHome: async () => {} }) }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock('@/composables/useToast', () => ({ useToast: () => toast }))

const PRICE = { tiers: [{ up_to_kg: 10, price: 5.4 }], free_from: null, malt_max_kg: null }
const listed = (name: string, delivers_to: string[], delivery = {}) => ({
  name, website_url: `https://${name.toLowerCase()}.example`, country_code: 'SK', currency: 'EUR', delivers_to, delivery, checked: '2026-12-25',
})
const LIST = { status: 'fresh', fetched_at: null, shops: [listed('Alfa', ['SK', 'CZ'], { SK: PRICE }), listed('Beta', ['SK']), listed('Gama', ['CZ'])] }
const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true, Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot,
  Select: { props: ['modelValue'], emits: ['update:modelValue'], template: '<div><slot /></div>' },
  SelectTrigger: slot, SelectContent: slot, SelectValue: true, SelectItem: true,
}
let answer: unknown
const add = vi.fn(async (_shop: unknown) => ({}))

const open = async (suppliers: unknown[] = []) => {
  const wrapper = mount(FindShopsDialog, { props: { open: true, suppliers: suppliers as never, add, 'onUpdate:open': (value: boolean) => wrapper.setProps({ open: value }) }, global: { stubs } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  home.value = 'SK'
  answer = LIST
  vi.clearAllMocks()
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(answer), { status: 200, headers: { 'Content-Type': 'application/json' } })))
})
afterEach(() => vi.unstubAllGlobals())

describe('Find shops', () => {
  it('shows the shops that deliver to the country, with what a parcel costs there', async () => {
    const wrapper = await open()
    const rows = wrapper.findAll('[data-testid="listed-shop"]')
    expect(rows.map((row) => row.get('label').text())).toEqual(['Alfa', 'Beta'])
    expect(rows[0].text()).toContain('Up to 10 kg')
    expect(rows[1].text()).toContain('Delivery price not known')
    home.value = 'CZ'
    await flushPromises()
    expect(wrapper.findAll('[data-testid="listed-shop"] label').map((label) => label.text())).toEqual(['Alfa', 'Gama'])
    expect(wrapper.find('[data-testid="listed-shop"]').text()).toContain('Delivery price not known')
  })

  it('adds the ticked ones and closes', async () => {
    const wrapper = await open([{ website_url: 'https://www.beta.example/eshop' }])
    const boxes = wrapper.findAll('input[type="checkbox"]')
    expect((boxes[1].element as HTMLInputElement).disabled).toBe(true)
    expect(wrapper.text()).toContain('Added already')
    await boxes[0].setValue(true)
    await wrapper.get('[data-testid="find-shops-add"]').trigger('click')
    await flushPromises()
    expect(add).toHaveBeenCalledTimes(1)
    expect(add.mock.calls[0][0]).toMatchObject({ name: 'Alfa', delivers_to: ['SK', 'CZ'], delivery: PRICE })
    expect(wrapper.props('open')).toBe(false)
  })

  it('says which shop was refused and stays open', async () => {
    add.mockRejectedValueOnce(new Error('A supplier with this name exists.'))
    const wrapper = await open()
    await wrapper.findAll('input[type="checkbox"]')[0].setValue(true)
    await wrapper.get('[data-testid="find-shops-add"]').trigger('click')
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith('A supplier with this name exists.')
    expect(wrapper.props('open')).toBe(true)
  })

  it('waits for a country, and says when there is no list or no shop', async () => {
    home.value = null
    const wrapper = await open()
    expect(wrapper.findAll('[data-testid="listed-shop"]')).toHaveLength(0)
    home.value = 'NO'
    await flushPromises()
    expect(wrapper.find('[data-testid="find-shops-none"]').exists()).toBe(true)
    answer = { status: 'unavailable', fetched_at: null, shops: [] }
    expect((await open()).find('[data-testid="find-shops-unavailable"]').text()).toContain('cannot be reached')
  })
})

describe('Delivers to', () => {
  it('shows what the app goes by, and stores a list once it is changed', async () => {
    const wrapper = mount(SupplierDeliversTo, { props: { shop: { country_code: 'HU', delivery: PRICE }, modelValue: null }, global: { stubs } })
    expect(wrapper.findAll('li').map((item) => item.text())).toEqual(['🇭🇺 Hungary', '🇸🇰 Slovakia'])
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    await wrapper.get('[aria-label="Remove Hungary"]').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[['SK']]])
  })
})
