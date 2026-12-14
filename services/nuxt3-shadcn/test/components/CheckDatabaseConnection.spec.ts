import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import CheckDatabaseConnection from '@/components/checkDatabaseConnection.vue'
import { specGlobals } from '../utils/specGlobals'

const flushPromises = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('CheckDatabaseConnection.vue', () => {
  beforeEach(() => {
    vi.spyOn(globalThis, 'setInterval').mockReturnValue(0 as any)
    vi.spyOn(globalThis, 'clearInterval').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows Connected when /health is OK', async () => {
    specGlobals.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200 })

    const wrapper = mount(CheckDatabaseConnection)
    await flushPromises()

    expect(wrapper.text()).toContain('Connected')
  })

  it('shows Disconnected when /health fails', async () => {
    specGlobals.fetch = vi.fn().mockResolvedValue({ ok: false, status: 500 })

    const wrapper = mount(CheckDatabaseConnection)
    await flushPromises()

    expect(wrapper.text()).toContain('Disconnected')
  })
})
