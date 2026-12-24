/**
 * Settings as a viewer, a brewer and with auth off (#568).
 *
 * Devices and notification settings sit behind a writer role for reads too,
 * so a viewer's Settings used to fire `GET /devices`, `GET /batches` and
 * `GET /notifications/settings` and show the 403s. A viewer now gets neither
 * card, none of their requests, and a note saying who sets them up -- the
 * same rule as the preferences card's "this browser only" note.
 *
 * The page and both cards are mounted for real against a stubbed network, so
 * what is asserted is the request that would go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import NotificationsCard from '@/components/settings/NotificationsCard.vue'
import SettingsPage from '@/pages/settings.vue'
import { specGlobals } from '../utils/specGlobals'

const user = (role: string) => ({
  id: 5,
  username: role,
  email: `${role}@example.com`,
  first_name: null as string | null,
  last_name: null as string | null,
  full_name: role,
  role,
  is_active: true,
  is_verified: false,
  created_at: '2026-12-01T10:00:00Z',
})

const NOTIFICATIONS = {
  enabled: false,
  server_url: null as string | null,
  topic: null as string | null,
  has_token: false,
  app_url: null as string | null,
  events: {},
  available_events: [] as unknown[],
  last_sent_at: null as string | null,
  last_status: null as string | null,
  last_detail: null as string | null,
}

/** `me` is what `/auth/me` answers: a user, or 401 for nobody (auth off). */
function installFetch(me: unknown) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input).replace('/api', '')
      calls.push(`${(init.method || 'GET').toUpperCase()} ${url}`)
      if (url.startsWith('/auth/me') && me === null) {
        return { ok: false, status: 401, statusText: '', json: async () => ({}) }
      }
      const body = url.startsWith('/auth/me')
        ? me
        : url.startsWith('/notifications/settings')
          ? NOTIFICATIONS
          : []
      return { ok: true, status: 200, statusText: 'OK', json: async () => body }
    })
  )
  return calls
}

let wrapper: VueWrapper | null = null

async function mountPage() {
  wrapper = mount(SettingsPage, {
    global: {
      components: { SettingsNotificationsCard: NotificationsCard },
      stubs: {
        Icon: true,
        // Not what this spec is about; each has its own.
        UserPreferencesCard: true,
        AccountCard: true,
        DeviceFormDialog: true,
        DeviceTokenDialog: true,
        DeviceDeleteDialog: true,
        AiChatCard: { template: '<div data-testid="ai-chat-card" />' },
      },
    },
  })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => `/api${p}`,
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('a viewer opening Settings', () => {
  it('asks for neither devices, batches nor notification settings', async () => {
    const calls = installFetch(user('viewer'))
    await mountPage()

    expect(calls).toEqual(['GET /auth/me'])
  })

  it('shows neither card, and says who sets them up', async () => {
    installFetch(user('viewer'))
    const page = await mountPage()

    expect(page.text()).not.toContain('External Devices')
    expect(page.text()).not.toContain('Notifications')
    const note = page.get('[data-testid="settings-writer-only"]')
    expect(note.text()).toContain('set up by a brewer or an administrator')
  })

  it('treats a role this build does not know the same way', async () => {
    const calls = installFetch(user('auditor'))
    const page = await mountPage()

    expect(calls).toEqual(['GET /auth/me'])
    expect(page.find('[data-testid="settings-writer-only"]').exists()).toBe(true)
  })
})

describe('a brewer opening Settings', () => {
  it('loads and shows both cards, without the note', async () => {
    const calls = installFetch(user('brewer'))
    const page = await mountPage()

    expect(calls).toEqual(
      expect.arrayContaining([
        'GET /devices',
        'GET /notifications/settings',
        expect.stringMatching(/^GET \/batches/),
      ])
    )
    expect(page.text()).toContain('External Devices')
    expect(page.find('[data-testid="settings-writer-only"]').exists()).toBe(false)
  })
})

describe('Settings with auth off (nobody signed in)', () => {
  it('still loads and shows both cards', async () => {
    const calls = installFetch(null)
    const page = await mountPage()

    expect(calls).toEqual(expect.arrayContaining(['GET /devices', 'GET /notifications/settings']))
    expect(page.text()).toContain('External Devices')
    expect(page.find('[data-testid="settings-writer-only"]').exists()).toBe(false)
  })
})

describe('the AI chat in Settings', () => {
  it.each(['viewer', 'brewer'])('tells a %s who sets it up', async (role) => {
    installFetch(user(role))
    const page = await mountPage()

    expect(page.find('[data-testid="ai-chat-card"]').exists()).toBe(false)
    expect(page.get('[data-testid="settings-ai-admin-only"]').text()).toContain('set up by an administrator')
  })

  it.each([['an administrator', user('admin')], ['auth off', null]])('is a card with %s', async (_name, me) => {
    installFetch(me)
    const page = await mountPage()

    expect(page.find('[data-testid="ai-chat-card"]').exists()).toBe(true)
    expect(page.find('[data-testid="settings-ai-admin-only"]').exists()).toBe(false)
  })
})
