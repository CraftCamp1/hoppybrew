/**
 * The New Batch form takes a decimal batch size (#654, item 1).
 *
 * The size box was `type="number"` with no `step`, so its step was 1 and the
 * browser refused 21.5 L as "not a valid value": Create Batch did nothing and
 * said nothing a brewer would notice. The form is submitted here the way a
 * browser does -- `requestSubmit()` runs the browser's checks first -- so a
 * box that refuses the value stops the submit, as it did for the brewer.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import NewBatchPage from '@/pages/batches/newBatch.vue'

const { createBatchFromForm } = vi.hoisted(() => ({
  createBatchFromForm: vi.fn(async () => ({ id: 99 })),
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: {}, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))
vi.mock('@/composables/useRecipes', () => ({
  useRecipes: () => ({
    listRecipes: async () => [{ id: 1, name: 'Citrus IPA', batch_size: 23 }],
  }),
}))
vi.mock('@/composables/useBatches', () => ({
  useBatches: () => ({ createBatchFromForm }),
}))

const mountPage = async () => {
  const wrapper = mount(NewBatchPage, {
    attachTo: document.body,
    global: { stubs: { InventoryAvailabilityCheck: true } },
  })
  await flushPromises()
  return wrapper
}
type Wrapper = Awaited<ReturnType<typeof mountPage>>

/** Fill in everything the form requires, with this batch size. */
const fillIn = async (wrapper: Wrapper, size: string) => {
  await wrapper.get('form select[aria-hidden="true"]').setValue('1')
  await flushPromises()
  await wrapper.get('#batch_name').setValue('Citrus IPA - Batch 1')
  await wrapper.get('#brewer').setValue('Sam')
  await wrapper.get('#batch_size').setValue(size)
}

/** Submit as the browser does: its checks first, then the submit event. */
const submit = async (wrapper: Wrapper) => {
  ;(wrapper.get('form').element as HTMLFormElement).requestSubmit()
  await flushPromises()
}

describe('the New Batch size takes decimals (#654)', () => {
  beforeEach(() => {
    createBatchFromForm.mockClear()
    document.body.innerHTML = ''
  })

  it('accepts 21.5 L', async () => {
    const wrapper = await mountPage()
    await fillIn(wrapper, '21.5')
    const box = wrapper.get('#batch_size').element as HTMLInputElement
    expect(box.validity.stepMismatch).toBe(false)
    expect(box.checkValidity()).toBe(true)
    wrapper.unmount()
  })

  it('POSTs 21.5 as the number 21.5', async () => {
    const wrapper = await mountPage()
    await fillIn(wrapper, '21.5')
    await submit(wrapper)
    expect(createBatchFromForm).toHaveBeenCalledTimes(1)
    expect(createBatchFromForm).toHaveBeenCalledWith(expect.objectContaining({ batch_size: 21.5 }))
    wrapper.unmount()
  })

  it('still POSTs a whole size as a number', async () => {
    const wrapper = await mountPage()
    await fillIn(wrapper, '20')
    await submit(wrapper)
    expect(createBatchFromForm).toHaveBeenCalledWith(expect.objectContaining({ batch_size: 20 }))
    wrapper.unmount()
  })

  it('still refuses a size of nothing or below zero', async () => {
    const wrapper = await mountPage()
    await fillIn(wrapper, '-1')
    await submit(wrapper)
    await wrapper.get('#batch_size').setValue('')
    await submit(wrapper)
    expect(createBatchFromForm).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('keeps the batch number whole', async () => {
    const wrapper = await mountPage()
    await fillIn(wrapper, '21.5')
    await wrapper.get('#batch_number').setValue('1.5')
    const box = wrapper.get('#batch_number').element as HTMLInputElement
    expect(box.checkValidity()).toBe(false)
    wrapper.unmount()
  })
})
