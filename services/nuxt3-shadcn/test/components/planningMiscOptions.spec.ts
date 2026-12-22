/**
 * The add-a-misc form of the batch planning page offers a beer batch exactly
 * what it offered before its option lists moved (docs/beverage-types.md).
 *
 * `MiscCard.vue` held its own `MISC_TYPES` and `MISC_USES`, its defaults
 * ("Other", "Boil") and the mapping from a library misc's words onto them.
 * They now live in `lib/beverageTypes.ts` (`ingredients.batchMisc`), one
 * entry per drink, beside the recipe editor's lists. This holds the beer
 * entry to what the card showed -- the literals below are the old file's,
 * typed out, not read back from the definition -- and shows what a cider
 * batch gets instead.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import MiscCard from '@/components/batch/planning/MiscCard.vue'
import { batchMiscTypeFor, batchMiscUseFor } from '@/lib/beverageTypes'

const mocks = vi.hoisted(() => ({
  addBatchMisc: vi.fn(async () => undefined),
  listLibraryMiscs: vi.fn(async () => [] as Array<Record<string, unknown>>),
}))
vi.mock('@/composables/useInventory', () => ({
  useInventory: () => ({
    addBatchMisc: mocks.addBatchMisc,
    listLibraryMiscs: mocks.listLibraryMiscs,
  }),
}))

// The selects as plain lists, so their options can be read.
const stubs = {
  Icon: true,
  Select: {
    name: 'Select',
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: '<div class="select" :data-value="modelValue"><slot /></div>',
  },
  SelectTrigger: { template: '<div><slot /></div>' },
  SelectValue: { props: ['placeholder'], template: '<span class="placeholder">{{ placeholder }}</span>' },
  SelectContent: { template: '<div class="options"><slot /></div>' },
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}

let wrapper: VueWrapper | null = null
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  mocks.addBatchMisc.mockClear()
  mocks.listLibraryMiscs.mockReset()
  mocks.listLibraryMiscs.mockResolvedValue([])
})

async function openForm(props: Record<string, unknown> = {}) {
  wrapper = mount(MiscCard, { props: { batchId: 7, miscs: [], ...props }, global: { stubs } })
  await wrapper.findAll('button').find((b) => b.text().includes('Add'))!.trigger('click')
  await flushPromises()
  return wrapper
}
/** The form's selects after the library picker: type, then use. */
const selects = (card: VueWrapper) => card.findAll('.select').slice(1)
const optionsOf = (select: ReturnType<typeof selects>[number]) =>
  select.findAll('.option').map((o) => o.attributes('data-value'))

// What MiscCard.vue held before the move, in its order.
const OLD_TYPES = ['Water Treatment', 'Fining', 'Nutrient', 'Herb', 'Spice', 'Flavor', 'Other']
const OLD_USES = ['Mash', 'Boil', 'Primary', 'Secondary', 'Bottling']

describe.each([
  ['a batch with no type (a row from before the column)', {}],
  ['a beer batch', { beverageType: 'beer' }],
  ['a batch of a type this build does not know', { beverageType: 'sake' }],
])('%s', (_name, props) => {
  it('has the card it always had: title, empty line, the two lists and the defaults', async () => {
    const card = await openForm(props)

    expect(card.text()).toContain('Miscellaneous')
    expect(card.text()).toContain('No miscellaneous additions')
    const [type, use] = selects(card)
    expect(optionsOf(type)).toEqual(OLD_TYPES)
    expect(optionsOf(use)).toEqual(OLD_USES)
    expect(type.attributes('data-value')).toBe('Other')
    expect(use.attributes('data-value')).toBe('Boil')
  })

  it('reads a library misc the way it did', async () => {
    mocks.listLibraryMiscs.mockResolvedValue([
      { id: 1, name: 'Gypsum', type: 'water agent', use: 'mash', amount_typical: 4 },
      { id: 2, name: 'Irish Moss', type: 'Fining', use: 'Boil', amount_typical: 5 },
      { id: 3, name: 'Pectic enzyme', type: 'Enzyme', use: 'Must' },
    ])
    const card = await openForm(props)
    const pick = async (id: string) => {
      card.findAllComponents({ name: 'Select' })[0].vm.$emit('update:modelValue', id)
      await flushPromises()
      const [type, use] = selects(card)
      return [type.attributes('data-value'), use.attributes('data-value')]
    }

    // A water agent is called "Water Treatment" here, so it stays on this card.
    expect(await pick('1')).toEqual(['Water Treatment', 'Mash'])
    expect(await pick('2')).toEqual(['Fining', 'Boil'])
    // Words the form does not offer fall back to its defaults.
    expect(await pick('3')).toEqual(['Other', 'Boil'])
  })

  it('posts what it posted', async () => {
    mocks.listLibraryMiscs.mockResolvedValue([
      { id: 1, name: 'Gypsum', type: 'water agent', use: 'mash', amount_typical: 4 },
    ])
    const card = await openForm(props)
    card.findAllComponents({ name: 'Select' })[0].vm.$emit('update:modelValue', '1')
    await flushPromises()
    await card.findAll('button').find((b) => b.text().includes('Add to batch'))!.trigger('click')
    await flushPromises()

    expect(mocks.addBatchMisc).toHaveBeenCalledWith({
      name: 'Gypsum',
      type: 'Water Treatment',
      use: 'Mash',
      amount: 4,
      time: null,
      batch_id: 7,
    })
    expect(card.emitted('refetch')).toHaveLength(1)
  })
})

describe('the mapping, without the card', () => {
  it.each([
    ['water agent', 'Water Treatment'],
    ['Water Treatment', 'Water Treatment'],
    [' FINING ', 'Fining'],
    ['nutrient', 'Nutrient'],
    ['enzyme', 'Other'],
    ['', 'Other'],
    [undefined, 'Other'],
  ])('a beer misc of type %j is %j', (word, expected) => {
    expect(batchMiscTypeFor('beer', word)).toBe(expected)
    expect(batchMiscTypeFor(undefined, word)).toBe(expected)
  })

  it.each([
    ['mash', 'Mash'],
    ['BOIL', 'Boil'],
    ['bottling', 'Bottling'],
    ['must', 'Boil'],
    ['', 'Boil'],
    [null, 'Boil'],
  ])('a beer misc used at %j is %j', (word, expected) => {
    expect(batchMiscUseFor('beer', word)).toBe(expected)
  })
})

describe('a cider batch', () => {
  it('calls the card Additives and offers the cider words', async () => {
    const card = await openForm({ beverageType: 'cider' })

    expect(card.text()).toContain('Additives')
    expect(card.text()).not.toContain('Miscellaneous')
    expect(card.text()).toContain('No additives')
    const [type, use] = selects(card)
    expect(optionsOf(type)).toEqual([
      'Nutrient', 'Enzyme', 'Stabiliser', 'Acid', 'Tannin', 'Fining', 'Spice', 'Herb', 'Flavor', 'Other',
    ])
    expect(optionsOf(use)).toEqual(['Must', 'Primary', 'Secondary', 'Stabilise', 'Bottling'])
    // An additive goes into the must unless the brewer says otherwise.
    expect(type.attributes('data-value')).toBe('Other')
    expect(use.attributes('data-value')).toBe('Must')
  })

  it('reads a library additive with its own words', () => {
    expect(batchMiscTypeFor('cider', 'enzyme')).toBe('Enzyme')
    expect(batchMiscTypeFor('cider', 'stabiliser')).toBe('Stabiliser')
    expect(batchMiscTypeFor('cider', 'water agent')).toBe('Other')
    expect(batchMiscUseFor('cider', 'must')).toBe('Must')
    expect(batchMiscUseFor('cider', 'stabilise')).toBe('Stabilise')
    expect(batchMiscUseFor('cider', 'boil')).toBe('Must')
  })
})
