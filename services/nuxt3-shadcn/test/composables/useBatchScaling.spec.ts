/**
 * The planning card's target batch size (#604, item 2).
 *
 * "Apply scaling" saved `batch_size` and nothing else: the scaled amounts
 * were on the page only, so after a reload the recipe's amounts stood beside
 * the new size. Leaving the size box now scales the batch on the server --
 * amounts and size in one request -- and the box follows the saved size, so
 * the scale factor is 1 again once it is saved and a reload shows the same.
 */
import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { useBatchScaling, type BatchScalingSaves } from '@/composables/useBatchScaling'

const setup = (
  batch: { batch_size?: number | null } = { batch_size: 20 },
  over: Partial<BatchScalingSaves> = {}
) => {
  const batchRef = ref<{ batch_size?: number | null }>(batch)
  const saves = {
    // As the server answers: the batch at its new size.
    scale: vi.fn(async (size: number) => {
      batchRef.value = { ...batchRef.value, batch_size: size }
      return null as string | null
    }),
    setSize: vi.fn(),
    canEdit: () => true,
    toast: { success: vi.fn(), error: vi.fn() },
    ...over,
  }
  return { batchRef, saves, scaling: useBatchScaling(batchRef, saves) }
}

describe('the target batch size', () => {
  it('starts at the saved size with nothing to scale', () => {
    const { scaling } = setup()
    expect(scaling.targetBatchSize.value).toBe(20)
    expect(scaling.scaleFactor.value).toBe(1)
  })

  it('previews the factor while a new size is typed', () => {
    const { scaling, saves } = setup()
    scaling.targetBatchSize.value = 25
    expect(scaling.scaleFactor.value).toBe(1.25)
    // Typing saves nothing.
    expect(saves.scale).not.toHaveBeenCalled()
  })

  it('scales the batch when the box is left, and settles on the saved size', async () => {
    const { scaling, saves } = setup()
    scaling.targetBatchSize.value = 25

    await scaling.applyScaling()
    await nextTick()

    expect(saves.scale).toHaveBeenCalledTimes(1)
    expect(saves.scale).toHaveBeenCalledWith(25)
    // The amounts on the page are now the saved ones, so there is no factor
    // left to apply to them -- which is also what a reload shows.
    expect(scaling.targetBatchSize.value).toBe(25)
    expect(scaling.scaleFactor.value).toBe(1)
    expect(saves.toast.success).toHaveBeenCalledTimes(1)
    expect(saves.toast.success).toHaveBeenCalledWith(expect.stringContaining('25 L'))
    expect(saves.setSize).not.toHaveBeenCalled()
  })

  it('sends nothing when the size was not changed', async () => {
    const { scaling, saves } = setup()
    await scaling.applyScaling()
    expect(saves.scale).not.toHaveBeenCalled()
    expect(saves.setSize).not.toHaveBeenCalled()
  })

  it.each([0, -3, Number.NaN, '' as unknown as number])(
    'puts the saved size back for %s, without a request',
    async (typed) => {
      const { scaling, saves } = setup()
      scaling.targetBatchSize.value = typed

      await scaling.applyScaling()

      expect(saves.scale).not.toHaveBeenCalled()
      expect(scaling.targetBatchSize.value).toBe(20)
      expect(scaling.scaleFactor.value).toBe(1)
    }
  )

  it('shows a refused scale and puts the saved size back', async () => {
    const { scaling, saves } = setup(
      { batch_size: 20 },
      { scale: vi.fn(async () => 'Not enough permissions') }
    )
    scaling.targetBatchSize.value = 25

    await scaling.applyScaling()

    expect(saves.toast.error).toHaveBeenCalledTimes(1)
    expect(saves.toast.error).toHaveBeenCalledWith('Not enough permissions')
    expect(scaling.targetBatchSize.value).toBe(20)
    expect(scaling.scaleFactor.value).toBe(1)
    expect(saves.toast.success).not.toHaveBeenCalled()
  })

  it('is busy while the scale is on its way, and does not send a second one', async () => {
    let finish: (refusal: string | null) => void = () => {}
    const scale = vi.fn(
      () => new Promise<string | null>((resolve) => (finish = resolve))
    )
    const { scaling } = setup({ batch_size: 20 }, { scale })
    scaling.targetBatchSize.value = 25

    const first = scaling.applyScaling()
    expect(scaling.scaling.value).toBe(true)
    await scaling.applyScaling()
    finish(null)
    await first

    expect(scale).toHaveBeenCalledTimes(1)
    expect(scaling.scaling.value).toBe(false)
  })

  it('does not send a viewer scale, and puts the size back', async () => {
    const { scaling, saves } = setup({ batch_size: 20 }, { canEdit: () => false })
    scaling.targetBatchSize.value = 25

    await scaling.applyScaling()

    expect(saves.scale).not.toHaveBeenCalled()
    expect(saves.setSize).not.toHaveBeenCalled()
    expect(scaling.targetBatchSize.value).toBe(20)
  })

  it('cancels a typed size without saving it', () => {
    const { scaling, saves } = setup()
    scaling.targetBatchSize.value = 25

    scaling.resetScaling()

    expect(scaling.targetBatchSize.value).toBe(20)
    expect(scaling.scaleFactor.value).toBe(1)
    expect(saves.scale).not.toHaveBeenCalled()
  })

  it('follows the batch when its size is changed elsewhere', async () => {
    // The edit dialog's size field, or another batch opened in the same card.
    const { scaling, batchRef } = setup()
    batchRef.value = { batch_size: 30 }
    await nextTick()
    expect(scaling.targetBatchSize.value).toBe(30)
    expect(scaling.scaleFactor.value).toBe(1)
  })

  it('sets a size on a batch that has none, where there is nothing to scale from', async () => {
    // The new-batch form's default is 0 L. There is no factor from 0, so the
    // size is saved on its own, as before.
    const { scaling, saves } = setup({ batch_size: 0 })
    expect(scaling.scaleFactor.value).toBe(1)
    scaling.targetBatchSize.value = 23

    await scaling.applyScaling()

    expect(saves.scale).not.toHaveBeenCalled()
    expect(saves.setSize).toHaveBeenCalledWith(23)
    expect(scaling.scaleFactor.value).toBe(1)
  })
})
