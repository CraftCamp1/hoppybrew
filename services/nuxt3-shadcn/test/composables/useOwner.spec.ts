/**
 * The owner label and the three ownership calls (GitHub #444).
 *
 * `ownerLabel` is pure and is the one definition of what an unowned row reads
 * as, which is why the four places that show an owner cannot drift. The rest
 * is asserted at the network boundary, so what is checked is the request that
 * would really go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  ownerLabel,
  UNASSIGNED_OWNER_LABEL,
  useOwner,
} from '@/composables/useOwner'
import { specGlobals } from '../utils/specGlobals'

const OWNER = { id: 2, username: 'alice', full_name: 'Alice Example' }

interface Call {
  url: string
  method: string
  body: any
}

function installFetch(response: unknown = {}) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      calls.push({
        url: String(input),
        method: (init.method || 'GET').toUpperCase(),
        body: init.body ? JSON.parse(String(init.body)) : null,
      })
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => response,
      } as unknown as Response
    })
  )
  return calls
}

beforeEach(() => {
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => `/api${p}`,
  }))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('ownerLabel', () => {
  it('prints the full name when there is an owner', () => {
    expect(ownerLabel(OWNER)).toBe('Alice Example')
  })

  it('reads "Unassigned" for a row nobody owns', () => {
    // The state of every recipe and batch on live until an admin adopts them,
    // so it has to read as a sentence rather than as an empty cell.
    expect(ownerLabel(null)).toBe(UNASSIGNED_OWNER_LABEL)
    expect(ownerLabel(undefined)).toBe(UNASSIGNED_OWNER_LABEL)
  })

  it('falls back to the username, never to a blank or an id', () => {
    expect(ownerLabel({ id: 9, username: 'ann', full_name: '' })).toBe('ann')
  })
})

describe('useOwner', () => {
  it('PATCHes the recipe owner', async () => {
    const calls = installFetch({ id: 1, owner: OWNER })
    await useOwner().setRecipeOwner(7, 2)

    expect(calls).toHaveLength(1)
    expect(calls[0].method).toBe('PATCH')
    expect(calls[0].url).toBe('/api/recipes/7/owner')
    expect(calls[0].body).toEqual({ owner_id: 2 })
  })

  it('sends null to un-own a recipe', async () => {
    const calls = installFetch({ id: 1, owner: null })
    await useOwner().setRecipeOwner(7, null)

    expect(calls[0].body).toEqual({ owner_id: null })
  })

  it('PATCHes the batch owner, and makes no second call for the snapshot', async () => {
    // The server moves the batch's `is_batch` recipe snapshot itself. A second
    // request from here would be a second definition of that rule.
    const calls = installFetch({ id: 3, owner: OWNER })
    await useOwner().setBatchOwner(3, 2)

    expect(calls).toHaveLength(1)
    expect(calls[0].url).toBe('/api/batches/3/owner')
    expect(calls[0].body).toEqual({ owner_id: 2 })
  })

  it('POSTs the adoption and returns the counts', async () => {
    const calls = installFetch({ recipes: 70, batches: 34 })
    const result = await useOwner().adoptUnowned(2)

    expect(calls[0].method).toBe('POST')
    expect(calls[0].url).toBe('/api/users/2/adopt-unowned')
    // The numbers an admin reads back -- unwrapped out of `useApi`'s
    // `{ data, loading, error }` envelope, not the envelope itself.
    expect(result).toEqual({ recipes: 70, batches: 34 })
  })

  it('raises the server sentence rather than answering null', async () => {
    // Every `useApi` method resolves even on a failure, with `error` set. A
    // caller that only looked at `data` would treat a refused reassignment as
    // a successful one that returned nothing.
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: false,
        status: 403,
        statusText: 'Forbidden',
        json: async () => ({ detail: 'Not enough permissions' }),
      }) as unknown as Response)
    )

    await expect(useOwner().setRecipeOwner(7, 2)).rejects.toThrow(
      /Not enough permissions/
    )
  })
})
