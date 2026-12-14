/**
 * The planning card's saves reach the server one at a time, in the order
 * they were made (#604): an amount typed just before the batch is scaled
 * must be on the row before the scale reads it.
 */
import { describe, expect, it } from 'vitest'
import { createSaveQueue } from '@/composables/saveQueue'

describe('createSaveQueue', () => {
  it('starts a job only when the one before it has answered', async () => {
    const enqueue = createSaveQueue()
    const events: string[] = []
    let finishFirst: () => void = () => {}

    const first = enqueue(async () => {
      events.push('first sent')
      await new Promise<void>((resolve) => (finishFirst = resolve))
      events.push('first answered')
      return 1
    })
    const second = enqueue(async () => {
      events.push('second sent')
      return 2
    })

    await Promise.resolve()
    expect(events).toEqual(['first sent'])

    finishFirst()
    expect(await first).toBe(1)
    expect(await second).toBe(2)
    expect(events).toEqual(['first sent', 'first answered', 'second sent'])
  })

  it('runs the next job when one rejects, and hands the rejection to its caller', async () => {
    const enqueue = createSaveQueue()

    const failed = enqueue(async () => {
      throw new Error('offline')
    })
    const next = enqueue(async () => 'saved')

    await expect(failed).rejects.toThrow('offline')
    expect(await next).toBe('saved')
  })
})
