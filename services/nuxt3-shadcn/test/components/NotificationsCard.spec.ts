/**
 * Settings → Notifications (optional ntfy push).
 *
 * The access token is write-only: the API only says `has_token`, and the card
 * only sends a token when one is typed (or "" to remove it).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import NotificationsCard from '@/components/settings/NotificationsCard.vue'
import { specGlobals } from '../utils/specGlobals'

const EVENTS = [
  { key: 'mash_complete', label: 'Mash complete' },
  { key: 'sparge_heat', label: 'Start heating sparge water' },
  { key: 'boil_addition', label: 'Boil additions (hops, finings, ...)' },
  { key: 'boil_complete', label: 'Boil complete' },
  { key: 'device_quiet', label: 'A hydrometer stopped reporting' },
]

const settings = (overrides: Record<string, unknown> = {}) => ({
  enabled: false,
  server_url: null as string | null,
  topic: null as string | null,
  has_token: false,
  app_url: null as string | null,
  events: Object.fromEntries(EVENTS.map((e) => [e.key, true])),
  available_events: EVENTS,
  last_sent_at: null as string | null,
  last_status: null as string | null,
  last_detail: null as string | null,
  ...overrides,
})

const json = (body: unknown, status = 200) =>
  Promise.resolve({
    ok: status < 400,
    status,
    json: () => Promise.resolve(body),
  })

let fetchMock: ReturnType<typeof vi.fn>

const mountCard = async (initial = settings()) => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (String(url).endsWith('/notifications/test')) return json({ sent: true, detail: 'sent' })
    if (init?.method === 'PUT') {
      const body = JSON.parse(String(init.body))
      return json(
        settings({
          ...body,
          has_token: body.access_token === '' ? false : Boolean(body.access_token) || initial.has_token,
          access_token: undefined,
        })
      )
    }
    return json(initial)
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(NotificationsCard)
  await flushPromises()
  return wrapper
}

const putBodies = () =>
  fetchMock.mock.calls
    .filter(([, init]) => (init as RequestInit | undefined)?.method === 'PUT')
    .map(([, init]) => JSON.parse(String((init as RequestInit).body)))

describe('NotificationsCard', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('loads the settings and lists one toggle per event', async () => {
    const wrapper = await mountCard()
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/notifications/settings')
    for (const event of EVENTS) {
      const box = wrapper.find(`[data-testid="ntfy-event-${event.key}"]`)
      expect(box.exists()).toBe(true)
      expect((box.element as HTMLInputElement).checked).toBe(true)
    }
    expect(wrapper.find('[data-testid="ntfy-token-set"]').exists()).toBe(false)
  })

  it('shows a saved token only as "set", never its value', async () => {
    const wrapper = await mountCard(
      settings({ enabled: true, server_url: 'https://ntfy.example.org', topic: 'hb', has_token: true })
    )
    expect(wrapper.find('[data-testid="ntfy-token-set"]').exists()).toBe(true)
    expect((wrapper.find('[data-testid="ntfy-token"]').element as HTMLInputElement).value).toBe('')
  })

  it('saves without a token field when none was typed (keeps the saved one)', async () => {
    const wrapper = await mountCard(
      settings({ enabled: true, server_url: 'https://ntfy.example.org', topic: 'hb', has_token: true })
    )
    await wrapper.find('[data-testid="ntfy-event-boil_addition"]').setValue(false)
    await wrapper.find('[data-testid="ntfy-save"]').trigger('click')
    await flushPromises()

    const [body] = putBodies()
    expect('access_token' in body).toBe(false)
    expect(body.events.boil_addition).toBe(false)
    expect(body.app_url).toBe(window.location.origin)
    expect(wrapper.find('[data-testid="ntfy-message"]').text()).toBe('Saved.')
  })

  it('sends a typed token, and "" to remove one', async () => {
    const wrapper = await mountCard()
    await wrapper.find('[data-testid="ntfy-server"]').setValue('https://ntfy.example.org')
    await wrapper.find('[data-testid="ntfy-topic"]').setValue('hoppybrew')
    await wrapper.find('[data-testid="ntfy-token"]').setValue('tk_abc')
    await wrapper.find('[data-testid="ntfy-enabled"]').setValue(true)
    await wrapper.find('[data-testid="ntfy-save"]').trigger('click')
    await flushPromises()

    expect(putBodies()[0]).toMatchObject({
      enabled: true,
      server_url: 'https://ntfy.example.org',
      topic: 'hoppybrew',
      access_token: 'tk_abc',
    })
    // The box is emptied after a save; the card now only knows "set".
    expect((wrapper.find('[data-testid="ntfy-token"]').element as HTMLInputElement).value).toBe('')

    await wrapper.find('[data-testid="ntfy-clear-token"]').setValue(true)
    await wrapper.find('[data-testid="ntfy-save"]').trigger('click')
    await flushPromises()
    expect(putBodies()[1].access_token).toBe('')
  })

  it('saves, then sends a test notification', async () => {
    const wrapper = await mountCard(
      settings({ server_url: 'https://ntfy.example.org', topic: 'hb' })
    )
    await wrapper.find('[data-testid="ntfy-test"]').trigger('click')
    await flushPromises()

    const urls = fetchMock.mock.calls.map(([url]) => String(url))
    expect(urls.slice(-2)).toEqual([
      'http://localhost:8000/notifications/settings',
      'http://localhost:8000/notifications/test',
    ])
    expect(wrapper.find('[data-testid="ntfy-message"]').text()).toContain('Test notification sent')
  })

  it('the test button needs a server and a topic', async () => {
    const wrapper = await mountCard()
    expect(wrapper.find('[data-testid="ntfy-test"]').attributes('disabled')).toBeDefined()
  })

  it('shows the API refusal', async () => {
    const wrapper = await mountCard()
    fetchMock.mockImplementationOnce(() =>
      json({ detail: 'Set a server and a topic before switching notifications on.' }, 422)
    )
    await wrapper.find('[data-testid="ntfy-enabled"]').setValue(true)
    await wrapper.find('[data-testid="ntfy-save"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="ntfy-error"]').text()).toContain('Set a server and a topic')
  })
})
