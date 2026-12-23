/**
 * The fetch wrapper's half of the cookie session (#614).
 *
 * The session cookie is HttpOnly and the browser attaches it by itself, so
 * the wrapper adds no credential. It adds the CSRF header to every write to
 * our API -- the backend refuses a cookie-authenticated write without it --
 * and nothing to anything else.
 */
import { describe, expect, it, vi } from 'vitest'
import { CSRF_HEADER, createAuthFetch, requestMethod } from '@/lib/authFetch'

const run = async (
  input: RequestInfo | URL,
  init?: RequestInit,
  status = 200
) => {
  const seen: Headers[] = []
  const baseFetch = vi.fn(async (i: RequestInfo | URL, init: RequestInit = {}) => {
    seen.push(
      new Headers(init.headers ?? (i instanceof Request ? i.headers : undefined))
    )
    return new Response('{}', { status })
  })
  const onUnauthorized = vi.fn()
  const authFetch = createAuthFetch({
    baseFetch: baseFetch as unknown as typeof fetch,
    apiBase: '/api',
    onUnauthorized,
  })
  await authFetch(input, init)
  return { headers: seen[0], onUnauthorized }
}

describe('the CSRF header', () => {
  it.each(['POST', 'PUT', 'PATCH', 'DELETE', 'post'])(
    'goes on a %s to our API',
    async (method) => {
      const { headers } = await run('/api/recipes', { method, body: '{}' })
      expect(headers.get(CSRF_HEADER)).toBe('1')
    }
  )

  it.each(['GET', 'HEAD', 'OPTIONS'])('stays off a %s', async (method) => {
    const { headers } = await run('/api/recipes', { method })
    expect(headers.get(CSRF_HEADER)).toBeNull()
  })

  it('stays off a request with no init at all (a GET)', async () => {
    const { headers } = await run('/api/recipes')
    expect(headers.get(CSRF_HEADER)).toBeNull()
  })

  it('never goes to another host', async () => {
    // A custom header would make a third-party request non-simple and earn
    // it a CORS preflight it never needed.
    const { headers } = await run('https://example.com/data', { method: 'POST' })
    expect(headers.get(CSRF_HEADER)).toBeNull()
  })

  it('goes on a write to an absolute API base', async () => {
    const seen: Headers[] = []
    const authFetch = createAuthFetch({
      baseFetch: (async (_i: RequestInfo | URL, init: RequestInit = {}) => {
        seen.push(new Headers(init.headers))
        return new Response('{}')
      }) as typeof fetch,
      apiBase: 'https://backend.example.com',
      onUnauthorized: vi.fn(),
    })
    await authFetch('https://backend.example.com/recipes', { method: 'DELETE' })
    expect(seen[0].get(CSRF_HEADER)).toBe('1')
  })

  it('keeps the headers the caller set', async () => {
    const { headers } = await run('/api/recipes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer script' },
    })
    expect(headers.get('Content-Type')).toBe('application/json')
    // A caller that brings its own bearer keeps it; the wrapper never adds one.
    expect(headers.get('Authorization')).toBe('Bearer script')
    expect(headers.get(CSRF_HEADER)).toBe('1')
  })

  it('reads the method and headers off a Request object', async () => {
    const request = new Request('http://localhost/api/recipes', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    })
    const { headers } = await run(request)
    expect(headers.get(CSRF_HEADER)).toBe('1')
    expect(headers.get('Content-Type')).toBe('application/json')
  })

  it('adds no Authorization header of its own', async () => {
    const { headers } = await run('/api/recipes', { method: 'POST' })
    expect(headers.get('Authorization')).toBeNull()
  })

  it('is not X-Requested-With, which Cloudflare Access answers with a 401', () => {
    expect(CSRF_HEADER.toLowerCase()).not.toBe('x-requested-with')
  })
})

describe('a 401', () => {
  it('ends the session on an ordinary API request', async () => {
    const { onUnauthorized } = await run('/api/recipes', undefined, 401)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it.each(['/api/auth/token', '/api/auth/me'])(
    'is left to the caller on %s',
    async (url) => {
      const { onUnauthorized } = await run(url, { method: 'GET' }, 401)
      expect(onUnauthorized).not.toHaveBeenCalled()
    }
  )
})

describe('requestMethod', () => {
  it('defaults to GET and upper-cases', () => {
    expect(requestMethod('/api/x')).toBe('GET')
    expect(requestMethod('/api/x', { method: 'patch' })).toBe('PATCH')
    expect(requestMethod(new Request('http://localhost/api/x', { method: 'DELETE' }))).toBe(
      'DELETE'
    )
  })
})

describe('the Tasting Journal', () => {
  it('answers a 401 itself: somebody may be writing there', async () => {
    const { onUnauthorized } = await run('/api/journal/entries?for_user=1', { method: 'GET' }, 401)
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('gets its own error back for a request it gave up on, and nobody asks why', async () => {
    const stop = new AbortController()
    stop.abort()
    const aborted = new DOMException('Aborted', 'AbortError')
    const classifyFailure = vi.fn()
    const authFetch = createAuthFetch({
      baseFetch: (async () => { throw aborted }) as unknown as typeof fetch,
      apiBase: '/api', onUnauthorized: vi.fn(), classifyFailure,
    })
    await expect(authFetch('/api/journal/entries', { signal: stop.signal })).rejects.toBe(aborted)
    expect(classifyFailure).not.toHaveBeenCalled()
  })
})
