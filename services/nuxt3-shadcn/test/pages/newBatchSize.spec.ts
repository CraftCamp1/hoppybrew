/**
 * The New Batch form starts at the recipe's size (#628, item 3).
 *
 * Its size box started at 0 whatever the recipe, so a batch made without
 * touching it had no size -- and nothing to scale from later. It now takes
 * the chosen recipe's size, follows the recipe while the brewer has not typed
 * a size of their own, and sends what is in the box: the server scales the
 * batch's amounts to it when it differs from the recipe's.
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
    listRecipes: async () => [
      { id: 1, name: 'Citrus IPA', batch_size: 23 },
      { id: 2, name: 'Porter', batch_size: 19 },
    ],
  }),
}))
vi.mock('@/composables/useBatches', () => ({
  useBatches: () => ({ createBatchFromForm }),
}))


const mountPage = async () => {
  const wrapper = mount(NewBatchPage, {
    global: { stubs: { InventoryAvailabilityCheck: true } },
  })
  await flushPromises()
  return wrapper
}
type Wrapper = Awaited<ReturnType<typeof mountPage>>
const size = (wrapper: Wrapper) =>
  Number((wrapper.get('#batch_size').element as HTMLInputElement).value)
/**
 * Pick a recipe. The recipe is the shared Select since #643; a pick reaches
 * it the way a browser's form autofill or a screen reader's native control
 * does, through the Select's hidden native <select>.
 */
const pickRecipe = async (wrapper: Wrapper, id: number) => {
  await wrapper.get('form select[aria-hidden="true"]').setValue(String(id))
  await flushPromises()
}

describe('the New Batch size (#628)', () => {
  beforeEach(() => createBatchFromForm.mockClear())

  it("takes the chosen recipe's size, and follows the recipe until one is typed", async () => {
    const wrapper = await mountPage()
    await pickRecipe(wrapper, 1)
    expect(size(wrapper)).toBe(23)

    await pickRecipe(wrapper, 2)
    expect(size(wrapper)).toBe(19)

    await wrapper.get('#batch_size').setValue(25)
    await pickRecipe(wrapper, 1)
    expect(size(wrapper)).toBe(25)
  })

  it('sends the size in the box', async () => {
    const wrapper = await mountPage()
    await pickRecipe(wrapper, 1)
    await wrapper.get('#batch_size').setValue(30)
    await wrapper.get('#batch_name').setValue('Big IPA')
    await wrapper.get('#brewer').setValue('Sam')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(createBatchFromForm).toHaveBeenCalledWith(expect.objectContaining({ batch_size: 30 }))
  })
})
