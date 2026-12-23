import { afterEach, describe, expect, it, vi } from 'vitest'
import { authGuardTarget } from '@/composables/returnPath'
import { inTime, SESSION_WAIT_MS } from '@/middleware/auth.global'

const route = (fullPath: string) => ({
  path: fullPath.split(/[?#]/, 1)[0],
  fullPath,
})

describe('auth route guard', () => {
  it('sends the Access callback home instead of rendering a 404', () => {
    expect(authGuardTarget(route('/cdn-cgi/access/authorized?nonce=abc'), true)).toEqual({
      path: '/',
      replace: true,
    })
  })

  it('does not remember the Access callback as the page to return to', () => {
    // The phone case: signed out of the app, shell served for the callback.
    expect(authGuardTarget(route('/cdn-cgi/access/authorized?nonce=abc'), false)).toEqual({
      path: '/',
      replace: true,
    })
  })

  it('still asks a signed-out visitor to sign in and comes back afterwards', () => {
    expect(authGuardTarget(route('/batches/34?tab=notes'), false)).toEqual({
      path: '/login?redirect=%2Fbatches%2F34%3Ftab%3Dnotes',
    })
  })

  it('never puts an API path in the return address', () => {
    expect(authGuardTarget(route('/api/reauth?next=/x'), false)).toEqual({
      path: '/login?redirect=%2F',
    })
  })

  it('lets a signed-in user through and sends them off the login page', () => {
    expect(authGuardTarget(route('/dashboard'), true)).toBeNull()
    expect(authGuardTarget(route('/login'), false)).toBeNull()
    expect(authGuardTarget(route('/login?redirect=%2Fx'), true)).toEqual({ path: '/' })
  })

  it('sends nobody anywhere when the session is unknown (#614)', () => {
    // `/auth/me` threw (expired Cloudflare Access) or answered 5xx (a deploy):
    // the page loads and the app-wide notice explains. A login form would not
    // work any better than the page.
    expect(authGuardTarget(route('/batches/34'), null)).toBeNull()
    expect(authGuardTarget(route('/login'), null)).toBeNull()
    // Cloudflare's own callback is still never rendered.
    expect(authGuardTarget(route('/cdn-cgi/access/authorized?nonce=abc'), null)).toEqual({
      path: '/',
      replace: true,
    })
  })
})

describe('the wait for the session', () => {
  afterEach(() => vi.useRealTimers())

  it('ends after a few seconds on a connection that never answers', async () => {
    vi.useFakeTimers()
    const said = vi.fn()
    inTime(new Promise(() => {})).then(said)
    await vi.advanceTimersByTimeAsync(SESSION_WAIT_MS - 1)
    expect(said).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    // As without a connection: the page opens, nobody is sent to sign in.
    expect(said).toHaveBeenCalledWith('unknown')
  })

  it('is over as soon as there is an answer', async () => {
    expect(await inTime(Promise.resolve('signed-in'))).toBe('signed-in')
  })
})
