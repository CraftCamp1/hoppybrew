/**
 * What the login form says when `/auth/token` refuses (GitHub #436).
 *
 * The case that made this matter: a deactivated account. The backend now
 * refuses its login with 403 and a sentence that tells the person exactly what
 * happened, and `useAuth.login` used to throw every non-401 away and show
 * "Login failed (403)" -- which reads as a broken app rather than as a closed
 * account, and is the first thing an admin would be asked about after
 * deactivating someone.
 */
import { describe, expect, it } from 'vitest'
import { loginErrorFrom } from '@/composables/useAuth'

describe('loginErrorFrom', () => {
  it('says nothing specific about a 401, because the API deliberately does not', async () => {
    // Wrong username and wrong password are the same answer on purpose: the
    // API will not confirm that an account exists.
    await expect(
      loginErrorFrom({
        status: 401,
        json: async () => ({ detail: 'Incorrect username or password' }),
      })
    ).resolves.toBe('Invalid username or password')
  })

  it('passes the deactivation sentence straight through', async () => {
    await expect(
      loginErrorFrom({
        status: 403,
        json: async () => ({
          detail:
            'This account has been deactivated. Ask an administrator to turn it back on.',
        }),
      })
    ).resolves.toContain('deactivated')
  })

  it('passes a rate-limit message through too', async () => {
    await expect(
      loginErrorFrom({
        status: 429,
        json: async () => ({ detail: 'Too many login attempts' }),
      })
    ).resolves.toBe('Too many login attempts')
  })

  it('falls back to the status when there is no message', async () => {
    await expect(loginErrorFrom({ status: 500 })).resolves.toBe(
      'Login failed (500)'
    )
    await expect(
      loginErrorFrom({ status: 502, json: async () => ({}) })
    ).resolves.toBe('Login failed (502)')
  })

  it('falls back when the body is not JSON at all', async () => {
    // A proxy error page, which is what a tunnel outage actually returns.
    await expect(
      loginErrorFrom({
        status: 502,
        json: async () => {
          throw new SyntaxError('Unexpected token <')
        },
      })
    ).resolves.toBe('Login failed (502)')
  })
})
