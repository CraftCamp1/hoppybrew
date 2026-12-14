/**
 * The log page when the API refuses it.
 *
 * `GET /api/logs` is admin-only. A brewer or a viewer who opens `/log` (the
 * sidebar hides the link, but the URL still works) gets a 403, and the page
 * polls once a second. Without handling it the page showed "No logs
 * available" -- which is false -- and repeated the refused request for as long
 * as the tab stayed open.
 *
 * The page reads the answer off the response rather than the cached role, so
 * an install with auth switched off, where the API lets everybody in and
 * nobody is signed in, keeps a working log viewer. That case is the last test.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'

import LogPage from '@/pages/log.vue'
import { specGlobals } from '../utils/specGlobals'

function installFetch(answer: { status: number; body: unknown }) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      calls.push(String(input))
      return {
        ok: answer.status >= 200 && answer.status < 300,
        status: answer.status,
        // Empty on purpose: HTTP/2 has no reason phrase, so the page must not
        // depend on the word "Forbidden".
        statusText: '',
        json: async () => answer.body,
      } as unknown as Response
    })
  )
  return calls
}

const STUBS: Record<string, any> = {
  Icon: { name: 'Icon', template: '<div />' },
}

let wrapper: VueWrapper | null = null

async function mountPage() {
  wrapper = mount(LogPage, { global: { stubs: STUBS } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.useFakeTimers()
  specGlobals.clearNuxtState?.()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => p.replace(/^\/api(?=\/)/, ''),
    buildUrl: (p: string) => `/api${p}`,
  }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the log page for someone who is not an admin', () => {
  it('says "Admins only" instead of "No logs available"', async () => {
    installFetch({ status: 403, body: { detail: 'Not enough permissions' } })
    const page = await mountPage()

    expect(page.find('[data-testid="log-admins-only"]').exists()).toBe(true)
    expect(page.text()).toContain('Admins only')
    expect(page.text()).not.toContain('No logs available')
  })

  it('stops asking after the first refusal', async () => {
    const calls = installFetch({
      status: 403,
      body: { detail: 'Not enough permissions' },
    })
    await mountPage()
    expect(calls).toEqual(['/api/logs'])

    await vi.advanceTimersByTimeAsync(5000)
    expect(calls).toHaveLength(1)

    // Coming back to the tab restarts polling for an admin; not here.
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(5000)
    expect(calls).toHaveLength(1)
  })
})

describe('the log page when the API answers', () => {
  it('shows the log and keeps polling', async () => {
    const calls = installFetch({
      status: 200,
      body: { log_content: 'INFO - Server started' },
    })
    const page = await mountPage()

    expect(page.text()).toContain('Server started')
    expect(page.find('[data-testid="log-admins-only"]').exists()).toBe(false)

    await vi.advanceTimersByTimeAsync(3000)
    expect(calls.length).toBeGreaterThan(1)
  })

  it('treats any other failure as before: no card, still polling', async () => {
    const calls = installFetch({ status: 500, body: {} })
    const page = await mountPage()

    expect(page.find('[data-testid="log-admins-only"]').exists()).toBe(false)
    await vi.advanceTimersByTimeAsync(3000)
    expect(calls.length).toBeGreaterThan(1)
  })
})
