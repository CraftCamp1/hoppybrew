import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import Toaster from '@/components/Toaster.vue'
import { useToast } from '@/composables/useToast'

let wrapper: VueWrapper | null = null

describe('Toaster', () => {
  beforeEach(() => {
    useToast().clear()
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    document.body.innerHTML = ''
  })

  it('renders a queued toast with its message and variant', async () => {
    const toast = useToast()
    toast.error('Something failed', { duration: 0 })
    wrapper = mount(Toaster)
    await nextTick()

    const node = document.body.querySelector('[data-testid="toast"]')
    expect(node).not.toBeNull()
    expect(node?.getAttribute('data-variant')).toBe('error')
    expect(node?.textContent).toContain('Something failed')
  })

  it('announces error toasts assertively via role=alert', async () => {
    useToast().error('bad', { duration: 0 })
    wrapper = mount(Toaster)
    await nextTick()

    const node = document.body.querySelector('[data-testid="toast"]')
    expect(node?.getAttribute('role')).toBe('alert')
    expect(node?.getAttribute('aria-live')).toBe('assertive')
  })

  it('announces success toasts politely via role=status', async () => {
    useToast().success('ok', { duration: 0 })
    wrapper = mount(Toaster)
    await nextTick()

    const node = document.body.querySelector('[data-testid="toast"]')
    expect(node?.getAttribute('role')).toBe('status')
    expect(node?.getAttribute('aria-live')).toBe('polite')
  })

  it('removes a toast when its dismiss button is clicked', async () => {
    useToast().success('done', { duration: 0 })
    wrapper = mount(Toaster)
    await nextTick()

    const btn = document.body.querySelector(
      '[data-testid="toast"] button'
    ) as HTMLElement | null
    expect(btn).not.toBeNull()
    btn!.click()
    await nextTick()

    expect(document.body.querySelector('[data-testid="toast"]')).toBeNull()
  })

  it('runs a toast\'s action once and takes the toast away', async () => {
    let undone = 0
    useToast().success('2 ingredients taken from stock.', {
      duration: 0,
      action: { label: 'Undo', run: () => undone++ },
    })
    wrapper = mount(Toaster)
    await nextTick()

    const btn = document.body.querySelector('[data-testid="toast-action"]') as HTMLElement
    expect(btn.textContent?.trim()).toBe('Undo')
    btn.click()
    await nextTick()
    expect(undone).toBe(1)
    expect(document.body.querySelector('[data-testid="toast"]')).toBeNull()
  })
})
