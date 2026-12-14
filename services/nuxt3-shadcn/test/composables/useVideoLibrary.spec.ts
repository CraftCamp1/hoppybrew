/**
 * The video library's requests (#560), asserted at the network boundary.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/composables/useApi'
import { emptyOverview, normaliseOverview, useVideoLibrary } from '@/composables/useVideoLibrary'
import { specGlobals } from '../utils/specGlobals'

interface Call {
  url: string
  method: string
  body: any
  keepalive: boolean
}

function installFetch(answer: { status?: number; body?: unknown; headers?: Record<string, string> } = {}) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      calls.push({
        url: String(input),
        method: (init.method || 'GET').toUpperCase(),
        body: init.body ? JSON.parse(String(init.body)) : null,
        keepalive: init.keepalive === true,
      })
      const status = answer.status ?? 200
      return {
        ok: status < 400,
        status,
        statusText: status < 400 ? 'OK' : 'Conflict',
        headers: new Headers(answer.headers ?? {}),
        json: async () => answer.body ?? {},
      } as unknown as Response
    })
  )
  return calls
}

beforeEach(() => {
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    buildUrl: (p: string) => `/api${p}`,
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useVideoLibrary', () => {
  it('lists a page and reads the total from X-Total-Count', async () => {
    const calls = installFetch({ body: [{ id: 1 }, { id: 2 }], headers: { 'X-Total-Count': '57' } })
    const page = await useVideoLibrary().listVideos('sort=newest&skip=24&limit=24')
    expect(calls[0].url).toBe('/api/video-library/videos?sort=newest&skip=24&limit=24')
    expect(page.total).toBe(57)
    expect(page.items).toHaveLength(2)
  })

  it('falls back to the items when there is no total header', async () => {
    installFetch({ body: [{ id: 1 }] })
    expect((await useVideoLibrary().listVideos('sort=playlist')).total).toBe(1)
  })

  it('patches only the state it was given', async () => {
    const calls = installFetch({ body: { status: 'watched' } })
    await useVideoLibrary().updateVideoState(7, { favourite: true })
    expect(calls[0]).toMatchObject({ url: '/api/video-library/videos/7/state', method: 'PATCH', body: { favourite: true } })
  })

  it('saves progress, with keepalive when asked', async () => {
    const calls = installFetch({ body: {} })
    const { saveProgress } = useVideoLibrary()
    await saveProgress(7, { position_seconds: 15, duration_seconds: 845, ended: false })
    await saveProgress(7, { position_seconds: 20 }, { keepalive: true })
    expect(calls.map((c) => [c.url, c.method, c.keepalive])).toEqual([
      ['/api/video-library/videos/7/progress', 'POST', false],
      ['/api/video-library/videos/7/progress', 'POST', true],
    ])
  })

  it('asks for a video in the playlist the user came from', async () => {
    const calls = installFetch({ body: {} })
    await useVideoLibrary().getVideo(7, '12')
    expect(calls[0].url).toBe('/api/video-library/videos/7?section=12')
  })

  it('sends the key only when one was typed', async () => {
    const calls = installFetch({ body: {} })
    const { saveAdminSettings } = useVideoLibrary()
    await saveAdminSettings({ nightly_sync: false })
    await saveAdminSettings({ api_key: 'AIzaTestKey' })
    expect(calls.map((c) => c.body)).toEqual([{ nightly_sync: false }, { api_key: 'AIzaTestKey' }])
  })

  it('rejects a refused sync with the server sentence', async () => {
    installFetch({ status: 409, body: { detail: 'No YouTube Data API key is set.' } })
    const error = await useVideoLibrary().startSync().catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.message).toBe('No YouTube Data API key is set.')
  })
})

describe('normaliseOverview', () => {
  it('reads anything that is not an overview as an empty library', () => {
    expect(normaliseOverview([])).toEqual(emptyOverview())
    expect(normaliseOverview(null)).toEqual(emptyOverview())
  })

  it('fills in what a partial answer leaves out', () => {
    const overview = normaliseOverview({ configured: true, sections: [{ key: '1' }], sync: { status: 'ok' } })
    expect(overview.configured).toBe(true)
    expect(overview.sections).toHaveLength(1)
    expect(overview.continue_watching).toEqual([])
    expect(overview.sync).toEqual({ status: 'ok', started_at: null, finished_at: null, detail: null })
  })
})
