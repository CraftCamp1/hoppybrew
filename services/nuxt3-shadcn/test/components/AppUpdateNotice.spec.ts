import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick, reactive } from 'vue'
import AppUpdateNotice from '@/components/AppUpdateNotice.vue'

const HOUR = 60 * 60 * 1000
let wrapper: VueWrapper | null = null

function open(needRefresh: boolean) {
  const registration = { update: vi.fn(() => Promise.resolve()) }
  const pwa = reactive({
    needRefresh,
    updateServiceWorker: vi.fn(() => Promise.resolve()),
    cancelPrompt: vi.fn(async () => { pwa.needRefresh = false }),
  })
  vi.stubGlobal('useNuxtApp', () => ({ $pwa: pwa }))
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true, value: { getRegistration: async () => registration },
  })
  wrapper = mount(AppUpdateNotice, { global: { stubs: { Icon: true } } })
  return { pwa, registration, wrapper }
}
const notice = () => wrapper!.find('[data-testid="app-update-notice"]')

describe('AppUpdateNotice', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.useRealTimers()
    vi.unstubAllGlobals()
    Reflect.deleteProperty(navigator, 'serviceWorker')
  })

  it('says nothing until a new version is waiting', async () => {
    const { pwa } = open(false)
    expect(notice().exists()).toBe(false)
    pwa.needRefresh = true
    await nextTick()
    expect(notice().text()).toContain('A new version of HoppyBrew is ready')
  })

  it('Reload hands over to the new version, once', async () => {
    const { pwa, wrapper } = open(true)
    const button = wrapper.get('[data-testid="app-update-reload"]')
    await button.trigger('click')
    await button.trigger('click')
    expect(pwa.updateServiceWorker).toHaveBeenCalledTimes(1)
    expect(pwa.updateServiceWorker).toHaveBeenCalledWith(true)
  })

  it('Later puts it away and changes nothing', async () => {
    const { pwa, wrapper } = open(true)
    await wrapper.get('[data-testid="app-update-later"]').trigger('click')
    expect(notice().exists()).toBe(false)
    expect(pwa.updateServiceWorker).not.toHaveBeenCalled()
  })

  it('looks for a new version every hour, and when the app comes back into view', async () => {
    const { registration } = open(false)
    document.dispatchEvent(new Event('visibilitychange'))
    expect(registration.update).not.toHaveBeenCalled() // just opened: the browser looked itself
    await vi.advanceTimersByTimeAsync(HOUR)
    expect(registration.update).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(HOUR / 2)
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(registration.update).toHaveBeenCalledTimes(2)
  })

  it('is quiet when the look fails, and without a service worker', async () => {
    const { registration } = open(false)
    registration.update.mockRejectedValueOnce(new Error('offline'))
    await vi.advanceTimersByTimeAsync(HOUR)
    expect(notice().exists()).toBe(false)
    wrapper!.unmount()

    vi.stubGlobal('useNuxtApp', () => ({}))
    wrapper = mount(AppUpdateNotice, { global: { stubs: { Icon: true } } })
    await vi.advanceTimersByTimeAsync(HOUR)
    expect(notice().exists()).toBe(false)
  })
})
