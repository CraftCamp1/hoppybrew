/**
 * Who is signed in, and what the app renders because of it (#436).
 *
 * The role decides which navigation exists and which page body is shown, so
 * the thing under test is narrow and load-bearing: read the role off
 * `/auth/me`, cache it for the session, and drop it on sign-out so the next
 * person on this browser does not inherit it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ROLE_OPTIONS,
  clearCurrentUser,
  isAdminRole,
  isReadOnlyUser,
  markSignedOut,
  roleLabel,
  useCurrentUser,
} from '@/composables/useCurrentUser'
import { specGlobals } from '../utils/specGlobals'

const ADMIN = {
  id: 1,
  username: 'admin',
  email: 'admin@example.com',
  first_name: null as string | null,
  last_name: null as string | null,
  full_name: 'admin',
  role: 'admin',
  is_active: true,
  is_verified: false,
  created_at: '2026-07-08T00:00:00Z',
}

const BREWER = { ...ADMIN, id: 2, username: 'alice', role: 'brewer' }

function installFetch(body: unknown, status = 200) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      calls.push(String(input))
      return {
        ok: status >= 200 && status < 300,
        status,
        statusText: 'OK',
        json: async () => body,
      } as unknown as Response
    })
  )
  return calls
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => p,
    buildUrl: (p: string) => `/api${p}`,
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('isAdminRole', () => {
  it('is true only for admin', () => {
    expect(isAdminRole('admin')).toBe(true)
    expect(isAdminRole('brewer')).toBe(false)
    expect(isAdminRole('viewer')).toBe(false)
  })

  it('is false when nobody is signed in', () => {
    // `undefined` is the shape before `/auth/me` has answered, and the answer
    // then has to be "not an admin": the alternative is a Users link that
    // flashes into existence for a brewer.
    expect(isAdminRole(undefined)).toBe(false)
    expect(isAdminRole(null)).toBe(false)
  })

  it('is false for a role the backend does not have', () => {
    expect(isAdminRole('Admin')).toBe(false)
    expect(isAdminRole('superuser')).toBe(false)
  })
})

describe('isReadOnlyUser', () => {
  it('is true for a signed-in user who may not write (#568)', () => {
    expect(isReadOnlyUser({ role: 'viewer' })).toBe(true)
    expect(isReadOnlyUser({ role: 'something new' as any })).toBe(true)
    expect(isReadOnlyUser({ role: 'brewer' })).toBe(false)
    expect(isReadOnlyUser({ role: 'admin' })).toBe(false)
  })

  it('is false when nobody is known (auth off)', () => {
    expect(isReadOnlyUser(null)).toBe(false)
    expect(isReadOnlyUser(undefined)).toBe(false)
  })
})

describe('roleLabel', () => {
  it('names the three roles in plain English', () => {
    expect(roleLabel('admin')).toBe('Administrator')
    expect(roleLabel('brewer')).toBe('Brewer')
    expect(roleLabel('viewer')).toBe('Viewer')
  })

  it('does not print an empty cell for an unknown role', () => {
    expect(roleLabel(null)).toBe('Unknown')
    expect(roleLabel('wizard')).toBe('Unknown')
  })

  it('offers exactly the roles the API accepts', () => {
    expect(ROLE_OPTIONS.map((o) => o.value)).toEqual([
      'admin',
      'brewer',
      'viewer',
    ])
    // Each one says what it means; the New user form shows this line.
    expect(ROLE_OPTIONS.every((o) => o.description.length > 10)).toBe(true)
  })
})

describe('useCurrentUser().load', () => {
  it('reads the account off /auth/me and reports an admin', async () => {
    const calls = installFetch(ADMIN)
    const { user, isAdmin, load } = useCurrentUser()

    await load()

    expect(calls).toEqual(['/api/auth/me'])
    expect(user.value?.username).toBe('admin')
    expect(isAdmin.value).toBe(true)
  })

  it('reports a brewer as not an admin', async () => {
    installFetch(BREWER)
    const { isAdmin, load } = useCurrentUser()

    await load()

    expect(isAdmin.value).toBe(false)
  })

  it('fetches once per session and serves the cache afterwards', async () => {
    const calls = installFetch(ADMIN)
    const { load } = useCurrentUser()

    await load()
    await load()
    await useCurrentUser().load()

    // One request, not three: the sidebar, Settings and the page all ask.
    expect(calls).toHaveLength(1)
  })

  it('refetches when asked to refresh after a save', async () => {
    const calls = installFetch(ADMIN)
    const { refresh, load } = useCurrentUser()

    await load()
    await refresh()

    expect(calls).toHaveLength(2)
  })

  it('treats a refused /auth/me as nobody signed in, without throwing', async () => {
    installFetch({ detail: 'Not authenticated' }, 401)
    const { user, isAdmin, load, loaded } = useCurrentUser()

    await expect(load()).resolves.toBeNull()

    expect(user.value).toBeNull()
    expect(isAdmin.value).toBe(false)
    // Still "loaded": asking again on every render would hammer a closed door.
    expect(loaded.value).toBe(true)
  })

  it('survives a network failure the same way', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      })
    )
    const { user, load } = useCurrentUser()

    await expect(load()).resolves.toBeNull()
    expect(user.value).toBeNull()
  })
})

describe('clearCurrentUser', () => {
  it('drops the identity so the next sign-in starts from nothing', async () => {
    const calls = installFetch(ADMIN)
    const { user, isAdmin, load } = useCurrentUser()
    await load()
    expect(isAdmin.value).toBe(true)

    clearCurrentUser()

    expect(user.value).toBeNull()
    expect(isAdmin.value).toBe(false)
    // And the next load really asks again rather than serving the stale cache.
    await useCurrentUser().load()
    expect(calls).toHaveLength(2)
  })
})

describe('ensureSession (#614)', () => {
  // The session cookie is HttpOnly, so `/auth/me` is the app's only way to
  // know whether anybody is signed in. The route guard reads this answer.

  it('is signed-in when /auth/me answers with an account', async () => {
    installFetch(ADMIN)
    expect(await useCurrentUser().ensureSession()).toBe('signed-in')
  })

  it('is signed-out on a 401', async () => {
    installFetch({ detail: 'Not authenticated' }, 401)
    expect(await useCurrentUser().ensureSession()).toBe('signed-out')
  })

  it('is unknown on a server error, and asks again next time', async () => {
    const calls = installFetch({ detail: 'Bad gateway' }, 502)
    const { ensureSession } = useCurrentUser()

    expect(await ensureSession()).toBe('unknown')
    expect(await ensureSession()).toBe('unknown')
    // A deploy in progress must not be remembered as "signed out" or as
    // anything else.
    expect(calls).toHaveLength(2)
  })

  it('is unknown when the request throws (an expired Access session)', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      })
    )
    expect(await useCurrentUser().ensureSession()).toBe('unknown')
  })

  it('asks once and then answers from the cache', async () => {
    const calls = installFetch(BREWER)
    const { ensureSession } = useCurrentUser()

    await ensureSession()
    await ensureSession()

    expect(calls).toEqual(['/api/auth/me'])
  })

  it('knows it is signed out after markSignedOut, without asking', async () => {
    const calls = installFetch(ADMIN)
    const { ensureSession, user } = useCurrentUser()
    await ensureSession()

    markSignedOut()

    expect(await ensureSession()).toBe('signed-out')
    expect(user.value).toBeNull()
    expect(calls).toHaveLength(1)
  })

  it('clears the identity the same way clearCurrentUser does', async () => {
    // `user` null with `loaded` false is the "identity cleared" signal that
    // per-account state watches (the preferences, #660/#677): it must look
    // exactly like a sign-out, not like "loaded, and nobody is there".
    installFetch(ADMIN)
    const { ensureSession, user, loaded, isAdmin } = useCurrentUser()
    await ensureSession()
    expect(isAdmin.value).toBe(true)

    markSignedOut()

    expect(user.value).toBeNull()
    expect(loaded.value).toBe(false)
    expect(isAdmin.value).toBe(false)
  })

  it('a later load() still asks, and the next sign-in is a new identity', async () => {
    const calls = installFetch(ADMIN)
    const { ensureSession, load, refresh, user } = useCurrentUser()
    await ensureSession()
    markSignedOut()

    await load()
    expect(calls).toHaveLength(2)

    installFetch(BREWER)
    await refresh()
    expect(user.value?.username).toBe('alice')
    expect(await ensureSession()).toBe('signed-in')
  })

  it('asks again after clearCurrentUser', async () => {
    const calls = installFetch(ADMIN)
    const { ensureSession } = useCurrentUser()
    await ensureSession()

    clearCurrentUser()
    await ensureSession()

    expect(calls).toHaveLength(2)
  })
})
