/**
 * The Miscellaneous card's "Add to batch" when the server refuses the misc
 * (#667). The form stayed open with what was picked and nothing said why:
 * the refusal was dropped, and anything else went to the console. It now
 * stays open and a toast gives the server's reason.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import MiscCard from '@/components/batch/planning/MiscCard.vue'
import { ApiError } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'

const mocks = vi.hoisted(() => ({
  addBatchMisc: vi.fn(),
  listLibraryMiscs: vi.fn(async () => [
    { id: 9, name: 'Campden tablet', type: 'Other', use: 'Mash', amount_typical: 1 },
  ]),
}))
vi.mock('@/composables/useInventory', () => ({
  useInventory: () => ({
    addBatchMisc: mocks.addBatchMisc,
    listLibraryMiscs: mocks.listLibraryMiscs,
  }),
}))

const toasts = () => useToast().toasts.value

const openAndPick = async () => {
  const wrapper = mount(MiscCard, {
    props: { batchId: 7, miscs: [] },
    global: { stubs: { Icon: true } },
    attachTo: document.body,
  })
  const toggle = wrapper.findAll('button').find((b) => b.text().includes('Add'))!
  await toggle.trigger('click')
  await flushPromises()
  // Pick the library misc, as the first select does.
  wrapper.findAllComponents({ name: 'Select' })[0].vm.$emit('update:modelValue', '9')
  await flushPromises()
  const add = () => wrapper.findAll('button').find((b) => b.text().includes('Add to batch'))!
  return { wrapper, add }
}

afterEach(() => {
  useToast().clear()
  mocks.addBatchMisc.mockReset()
  document.body.innerHTML = ''
})

describe('adding a misc on the planning card', () => {
  it('keeps the form open and says why when the server refuses it', async () => {
    mocks.addBatchMisc.mockRejectedValue(
      new ApiError(403, 'Forbidden', { detail: 'Not enough permissions' })
    )
    const { wrapper, add } = await openAndPick()
    await add().trigger('click')
    await flushPromises()

    expect(mocks.addBatchMisc).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Campden tablet', batch_id: 7 })
    )
    expect(add().exists()).toBe(true)
    expect(wrapper.emitted('refetch')).toBeUndefined()
    expect(toasts().map((t) => [t.variant, t.message])).toEqual([
      ['error', 'Campden tablet was not added to the batch: Not enough permissions'],
    ])
  })

  it('says so when the request does not get an answer', async () => {
    mocks.addBatchMisc.mockRejectedValue(new TypeError('Failed to fetch'))
    const { wrapper, add } = await openAndPick()
    await add().trigger('click')
    await flushPromises()

    expect(add().exists()).toBe(true)
    expect(wrapper.emitted('refetch')).toBeUndefined()
    expect(toasts().map((t) => t.message)).toEqual([
      'Campden tablet was not added to the batch: Failed to fetch',
    ])
  })

  it('closes the form and asks for the batch again when it is added', async () => {
    mocks.addBatchMisc.mockResolvedValue(undefined)
    const { wrapper, add } = await openAndPick()
    await add().trigger('click')
    await flushPromises()

    expect(wrapper.emitted('refetch')).toHaveLength(1)
    expect(toasts()).toEqual([])
  })
})
