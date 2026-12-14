import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { useApi } from '@/composables/useApi'
import {
  useDevices,
  ISPINDEL_INGEST_PATH,
  ingestUrlInfoFor,
  isLanOrigin,
} from '@/composables/useDevices'
import { specGlobals } from '../utils/specGlobals'

/**
 * The device composable's contract.
 *
 * Two things here are worth a test rather than a reading: the URL the brewer
 * copies into the physical device (hard-coding the live address would be wrong
 * on the preview and wrong again the next time the host changes), and that
 * nothing in this layer ever asks the API for a token back -- the token exists
 * only in the one-off create/regenerate response.
 */

const ok = (body: unknown) =>
  vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(body),
  })

describe('useDevices', () => {
  beforeEach(() => {
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    }))
    // useDevices reaches useApi through Nuxt's auto-imports, which vitest does
    // not provide. Wire the real one, so the URLs asserted below are the URLs
    // the app really builds.
    specGlobals.useApi = useApi
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('builds the ingest URL from the current origin, not a fixed address', () => {
    // jsdom's default origin stands in for "whatever host the SPA was served
    // from": the same build runs on any host and port.
    expect(useDevices().ingestUrl()).toBe(
      `${window.location.origin}${ISPINDEL_INGEST_PATH}`
    )
    expect(ISPINDEL_INGEST_PATH).toBe('/api/ingest/ispindel')
  })

  it('asks for the devices of one batch with a filter, not the whole list', async () => {
    const fetchMock = ok([])
    vi.stubGlobal('fetch', fetchMock)

    await useDevices().getDevicesForBatch(34)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][0]).toBe('/devices?batch_id=34')
  })

  it('regenerates a token with a POST to the device token route', async () => {
    const fetchMock = ok({ id: 1, token: 'new-token', has_token: true })
    vi.stubGlobal('fetch', fetchMock)

    const response = await useDevices().regenerateToken(7)

    expect(fetchMock.mock.calls[0][0]).toBe('/devices/7/token')
    expect(fetchMock.mock.calls[0][1].method).toBe('POST')
    expect(response.data.value?.token).toBe('new-token')
  })

  it('assigns a device to a batch, and to nothing, through one update', async () => {
    const fetchMock = ok({ id: 1, has_token: true })
    vi.stubGlobal('fetch', fetchMock)
    const devices = useDevices()

    await devices.assignToBatch(3, 34)
    expect(fetchMock.mock.calls[0][0]).toBe('/devices/3')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      batch_id: 34,
    })

    await devices.assignToBatch(3, null)
    // Unassigning is an explicit null, not an omitted field: the backend uses
    // exclude_unset, so omitting it would mean "leave it alone".
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
      batch_id: null,
    })
  })

  it('sets and clears the Brewfather URL through the update route', async () => {
    const fetchMock = ok({ id: 1, has_token: true, has_brewfather_url: true })
    vi.stubGlobal('fetch', fetchMock)
    const devices = useDevices()

    await devices.updateDevice(3, {
      brewfather_url: 'http://log.brewfather.net/ispindel?id=abc',
    })
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      brewfather_url: 'http://log.brewfather.net/ispindel?id=abc',
    })

    await devices.updateDevice(3, { brewfather_url: null })
    // Explicit null, not an omitted field: the backend uses exclude_unset, so
    // omitting it means "leave the destination alone".
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
      brewfather_url: null,
    })
  })

  it('never requests a token back from a read route', async () => {
    const fetchMock = ok([])
    vi.stubGlobal('fetch', fetchMock)
    const devices = useDevices()

    await devices.getAllDevices()
    await devices.getDevice(1)
    await devices.getAssignments(1)

    const urls = fetchMock.mock.calls.map((call: any[]) => call[0])
    expect(urls).toEqual(['/devices', '/devices/1', '/devices/1/assignments'])
    expect(urls.some((url: string) => url.includes('token'))).toBe(false)
  })
})

/**
 * Whether the URL on the token sheet is one a device could actually use
 * (a review follow-up).
 *
 * The sheet builds its URL from `window.location.origin`, and there are two
 * ways to open that page: from the LAN, where the URL is right, and through a
 * public hostname, which may sit behind a sign-in proxy (Cloudflare Access,
 * for example) that a device cannot get through. Getting this boolean wrong means
 * either a warning that cries wolf at home or no warning when it matters.
 */
describe('isLanOrigin', () => {
  it('accepts the addresses the server actually has on the home network', () => {
    expect(isLanOrigin('http://192.168.1.20:8000')).toBe(true)
    expect(isLanOrigin('http://192.168.1.20:3000')).toBe(true)
    expect(isLanOrigin('http://localhost:3000')).toBe(true)
    expect(isLanOrigin('http://127.0.0.1:8000')).toBe(true)
    expect(isLanOrigin('http://brewserver.local:8000')).toBe(true)
    expect(isLanOrigin('http://10.0.0.5')).toBe(true)
    expect(isLanOrigin('http://172.16.0.9')).toBe(true)
    expect(isLanOrigin('http://172.31.255.255')).toBe(true)
  })

  it('refuses the public hostname and anything else off the LAN', () => {
    expect(isLanOrigin('https://hoppybrew.example.com')).toBe(false)
    expect(isLanOrigin('https://example.com')).toBe(false)
    // 172.x outside 16-31 is public space, not RFC 1918.
    expect(isLanOrigin('http://172.15.0.1')).toBe(false)
    expect(isLanOrigin('http://172.32.0.1')).toBe(false)
    // A hostname that merely contains a private address is not one.
    expect(isLanOrigin('https://192.168.1.1.example.com')).toBe(false)
    expect(isLanOrigin('not a url')).toBe(false)
    expect(isLanOrigin('')).toBe(false)
  })
})

describe('ingestUrlInfoFor', () => {
  it('says the LAN URL is usable', () => {
    const info = ingestUrlInfoFor('http://192.168.1.20:8000')
    expect(info.url).toBe(`http://192.168.1.20:8000${ISPINDEL_INGEST_PATH}`)
    expect(info.reachableByDevice).toBe(true)
    expect(info.hostname).toBe('192.168.1.20')
    expect(info.configured).toBe(false)
  })

  it('still builds the URL on the public hostname, but flags it', () => {
    const info = ingestUrlInfoFor('https://hoppybrew.example.com')
    // The URL is built either way -- the page shows the warning instead of it,
    // and a blank field would be its own kind of confusing.
    expect(info.url).toBe(`https://hoppybrew.example.com${ISPINDEL_INGEST_PATH}`)
    expect(info.reachableByDevice).toBe(false)
    expect(info.hostname).toBe('hoppybrew.example.com')
    expect(info.configured).toBe(false)
  })

  it('prefers the address the server is configured with, from any origin', () => {
    const configured = `http://192.0.2.10:8000${ISPINDEL_INGEST_PATH}`
    const info = ingestUrlInfoFor('https://hoppybrew.example.com', configured)
    expect(info).toEqual({
      url: configured,
      reachableByDevice: true,
      hostname: '192.0.2.10',
      configured: true,
    })
  })

  it('ignores an empty configured address', () => {
    const info = ingestUrlInfoFor('https://hoppybrew.example.com', '')
    expect(info.configured).toBe(false)
    expect(info.reachableByDevice).toBe(false)
  })
})
