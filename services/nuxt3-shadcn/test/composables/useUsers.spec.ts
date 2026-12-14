/**
 * The rules the Users page applies before the API does (GitHub #436).
 *
 * The lockout guard and the self-delete refusal are enforced on the backend --
 * these are the same questions asked in the browser so an admin reads a greyed
 * button and a sentence instead of discovering a 409 by tripping over it. They
 * are pure functions over the list the page already holds, which is why they
 * can be tested without mounting anything.
 *
 * Plus the request shapes, because the difference between the two password
 * paths is the whole point of the fix: your own change carries
 * `current_password`, an admin's reset of someone else's does not.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  LAST_ADMIN_REASON,
  MIN_PASSWORD_LENGTH,
  SELF_DELETE_REASON,
  activationLabel,
  canChangeRoleOrStatus,
  canDelete,
  isLastActiveAdmin,
  newUserProblem,
  passwordChangeProblem,
  resetPasswordProblem,
  rowGuards,
  useUsers,
} from '@/composables/useUsers'

import type { UserRoleName } from '@/composables/useCurrentUser'
import { specGlobals } from '../utils/specGlobals'

/** The three fields every guard reads; the rest of a user row is irrelevant. */
type Row = { id: number; role: UserRoleName; is_active: boolean }

const admin = (id: number, is_active = true): Row => ({
  id,
  role: 'admin',
  is_active,
})
const brewer = (id: number, is_active = true): Row => ({
  id,
  role: 'brewer',
  is_active,
})

// Live as of 2026-10-25: one admin, one brewer.
const LIVE = [admin(1), brewer(2)]

describe('isLastActiveAdmin', () => {
  it('is true for the only admin on live', () => {
    expect(isLastActiveAdmin(admin(1), LIVE)).toBe(true)
  })

  it('is false for the brewer next to it', () => {
    expect(isLastActiveAdmin(brewer(2), LIVE)).toBe(false)
  })

  it('is false once a second admin is active', () => {
    const two = [admin(1), admin(2)]
    expect(isLastActiveAdmin(admin(1), two)).toBe(false)
    expect(isLastActiveAdmin(admin(2), two)).toBe(false)
  })

  it('does not count a deactivated admin as a way back in', () => {
    // The backend counts active admins for the same reason: a disabled admin
    // cannot sign in, so it is not a second administrator.
    const rows = [admin(1), admin(2, false)]
    expect(isLastActiveAdmin(admin(1), rows)).toBe(true)
  })

  it('is false for an already deactivated admin', () => {
    // Nothing is lost by changing a row that cannot sign in anyway.
    const rows = [admin(1), admin(2, false)]
    expect(isLastActiveAdmin(admin(2, false), rows)).toBe(false)
  })
})

describe('what a row offers', () => {
  it('refuses to demote or deactivate the last admin', () => {
    expect(canChangeRoleOrStatus(admin(1), LIVE)).toBe(false)
  })

  it('allows deactivating a brewer', () => {
    expect(canChangeRoleOrStatus(brewer(2), LIVE)).toBe(true)
  })

  it('refuses to delete the last admin', () => {
    expect(canDelete(admin(1), LIVE, 1)).toBe(false)
  })

  it('refuses to delete your own account even with another admin present', () => {
    const rows = [admin(1), admin(2)]
    expect(canDelete(admin(1), rows, 1)).toBe(false)
    expect(canDelete(admin(2), rows, 1)).toBe(true)
  })

  it('names the two refusals separately', () => {
    const rows = [admin(1), admin(2)]
    expect(rowGuards(admin(1), rows, 1)).toEqual({
      lastAdmin: null,
      self: SELF_DELETE_REASON,
    })
    expect(rowGuards(admin(1), LIVE, 1)).toEqual({
      lastAdmin: LAST_ADMIN_REASON,
      self: SELF_DELETE_REASON,
    })
    expect(rowGuards(brewer(2), LIVE, 1)).toEqual({
      lastAdmin: null,
      self: null,
    })
  })

  it('labels the button by what it will do', () => {
    expect(activationLabel({ is_active: true })).toBe('Deactivate')
    expect(activationLabel({ is_active: false })).toBe('Reactivate')
  })
})

describe('newUserProblem', () => {
  const valid = {
    username: 'newbrewer',
    email: 'new@example.com',
    role: 'brewer' as const,
    password: 'initial-password',
  }

  it('accepts a complete form', () => {
    expect(newUserProblem(valid)).toBeNull()
  })

  it('asks for a username', () => {
    expect(newUserProblem({ ...valid, username: '  ' })).toBe(
      'Enter a username.'
    )
  })

  it('asks for an email address that looks like one', () => {
    expect(newUserProblem({ ...valid, email: '' })).toBe(
      'Enter an email address.'
    )
    expect(newUserProblem({ ...valid, email: 'not-an-address' })).toBe(
      'Enter a valid email address.'
    )
  })

  it('states the minimum password length rather than letting the API 422', () => {
    const problem = newUserProblem({ ...valid, password: 'short' })
    expect(problem).toContain(String(MIN_PASSWORD_LENGTH))
  })
})

describe('passwordChangeProblem (your own password)', () => {
  it('requires the current password', () => {
    expect(
      passwordChangeProblem({ password: 'a-new-password', confirm: 'a-new-password' })
    ).toBe('Enter your current password.')
  })

  it('requires the two new ones to match', () => {
    expect(
      passwordChangeProblem({
        current_password: 'old-password',
        password: 'a-new-password',
        confirm: 'a-new-passwordd',
      })
    ).toBe('The two new passwords differ.')
  })

  it('refuses a new password identical to the current one', () => {
    expect(
      passwordChangeProblem({
        current_password: 'same-password',
        password: 'same-password',
        confirm: 'same-password',
      })
    ).toContain('same as the current one')
  })

  it('accepts a change that is actually a change', () => {
    expect(
      passwordChangeProblem({
        current_password: 'old-password',
        password: 'a-new-password',
        confirm: 'a-new-password',
      })
    ).toBeNull()
  })
})

describe('resetPasswordProblem (an admin resetting someone else)', () => {
  it('does not ask for a current password', () => {
    expect(
      resetPasswordProblem({ password: 'set-by-admin', confirm: 'set-by-admin' })
    ).toBeNull()
  })

  it('still enforces the length and the confirmation', () => {
    expect(resetPasswordProblem({ password: 'abc', confirm: 'abc' })).toContain(
      String(MIN_PASSWORD_LENGTH)
    )
    expect(
      resetPasswordProblem({ password: 'set-by-admin', confirm: 'typo' })
    ).toBe('The two passwords differ.')
  })
})

describe('the requests useUsers sends', () => {
  let recorded: { url: string; method: string; body: any }[]

  beforeEach(() => {
    recorded = []
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => `/api${p}`,
    }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown, init: RequestInit = {}) => {
        recorded.push({
          url: String(input),
          method: (init.method || 'GET').toUpperCase(),
          body: init.body ? JSON.parse(String(init.body)) : null,
        })
        return {
          ok: true,
          status: 200,
          statusText: 'OK',
          json: async () => ({}),
        } as unknown as Response
      })
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lists through GET /users, without the old trailing slash (#233)', async () => {
    await useUsers().listUsers()
    expect(recorded[0]).toMatchObject({ method: 'GET', url: '/api/users' })
  })

  it('creates an account through the admin register endpoint', async () => {
    await useUsers().createUser({
      username: 'newbrewer',
      email: 'new@example.com',
      role: 'brewer',
      password: 'initial-password',
    })
    expect(recorded[0].method).toBe('POST')
    expect(recorded[0].url).toBe('/api/auth/register')
    expect(recorded[0].body.role).toBe('brewer')
  })

  it('sends current_password when you change your own', async () => {
    await useUsers().changeOwnPassword(2, 'old-password', 'a-new-password')
    expect(recorded[0].method).toBe('PUT')
    expect(recorded[0].url).toBe('/api/users/2')
    expect(recorded[0].body).toEqual({
      current_password: 'old-password',
      password: 'a-new-password',
    })
  })

  it('sends no current_password when an admin resets someone else', async () => {
    await useUsers().resetPassword(2, 'set-by-admin')
    expect(recorded[0].body).toEqual({ password: 'set-by-admin' })
    expect(recorded[0].body.current_password).toBeUndefined()
  })

  it('deactivates by sending only is_active', async () => {
    await useUsers().setActive(2, false)
    // Only the flag: sending the whole row back would drag `role` into a
    // request that has no business carrying it.
    expect(recorded[0].body).toEqual({ is_active: false })
  })

  it('deletes through DELETE /users/{id}', async () => {
    await useUsers().deleteUser(3)
    expect(recorded[0]).toMatchObject({
      method: 'DELETE',
      url: '/api/users/3',
    })
  })

  it('surfaces the reason a delete was refused', async () => {
    // `DELETE` used to report "HTTP 409: Conflict" and throw the sentence
    // away, which is the one case where the server knows something the status
    // code cannot say.
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: false,
        status: 409,
        statusText: 'Conflict',
        json: async () => ({ detail: 'This is the only active administrator' }),
      })) as unknown as typeof fetch
    )
    const { error } = await useUsers().deleteUser(1)
    expect(error.value).toBe('This is the only active administrator')
  })
})
