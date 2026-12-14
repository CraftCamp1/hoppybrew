import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { useToast } from '@/composables/useToast'

describe('useToast', () => {
  beforeEach(() => {
    useToast().clear()
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.clearAllTimers()
    vi.useRealTimers()
  })

  it('exposes a shared singleton queue', () => {
    const a = useToast()
    const b = useToast()
    expect(a.toasts).toBe(b.toasts)
  })

  it('adds a success toast with message and variant', () => {
    const toast = useToast()
    toast.success('Saved')
    expect(toast.toasts.value).toHaveLength(1)
    expect(toast.toasts.value[0]).toMatchObject({
      message: 'Saved',
      variant: 'success',
    })
  })

  it('supports error, info and warning variants', () => {
    const toast = useToast()
    toast.error('Boom')
    toast.info('FYI')
    toast.warning('Careful')
    expect(toast.toasts.value.map((t) => t.variant)).toEqual([
      'error',
      'info',
      'warning',
    ])
  })

  it('carries an optional title', () => {
    const toast = useToast()
    toast.error('details', { title: 'Save failed' })
    expect(toast.toasts.value[0].title).toBe('Save failed')
  })

  it('dismiss removes a toast by id', () => {
    const toast = useToast()
    const id = toast.success('Bye')
    toast.dismiss(id)
    expect(toast.toasts.value).toHaveLength(0)
  })

  it('auto-dismisses after its duration', () => {
    const toast = useToast()
    toast.info('temporary', { duration: 1000 })
    expect(toast.toasts.value).toHaveLength(1)
    vi.advanceTimersByTime(1000)
    expect(toast.toasts.value).toHaveLength(0)
  })

  it('keeps a sticky toast when duration is 0', () => {
    const toast = useToast()
    toast.error('stay', { duration: 0 })
    vi.advanceTimersByTime(60_000)
    expect(toast.toasts.value).toHaveLength(1)
  })

  it('caps the queue and drops the oldest', () => {
    const toast = useToast()
    for (let i = 0; i < 7; i++) toast.info(`m${i}`, { duration: 0 })
    expect(toast.toasts.value).toHaveLength(5)
    expect(toast.toasts.value[0].message).toBe('m2')
    expect(toast.toasts.value[4].message).toBe('m6')
  })
})
