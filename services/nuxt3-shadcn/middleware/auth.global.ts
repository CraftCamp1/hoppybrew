/**
 * Route guard: require a session for every page except public ones.
 * Client-only (the app is SPA, ssr: false).
 *
 * The session is an `HttpOnly` cookie (#614) that no script can see, so
 * "signed in" is whatever `/auth/me` said. It is asked once per page load
 * (`useCurrentUser().ensureSession`), not once per navigation.
 */
import { authGuardTarget } from '~/composables/returnPath'
import type { SessionState } from '~/composables/useCurrentUser'

/**
 * How long a page waits for that answer. On a weak connection it may never
 * come, and the app would stay blank while everything it needs to open is on
 * the phone. After this it counts as no answer, like without a connection.
 */
export const SESSION_WAIT_MS = 4000

export const inTime = (session: Promise<SessionState>): Promise<SessionState> =>
  Promise.race([
    session,
    new Promise<SessionState>((resolve) => setTimeout(resolve, SESSION_WAIT_MS, 'unknown')),
  ])

export default defineNuxtRouteMiddleware(async (to) => {
  if (!import.meta.client) return

  const session = await inTime(useCurrentUser().ensureSession())
  const signedIn = session === 'unknown' ? null : session === 'signed-in'
  const target = authGuardTarget(to, signedIn)
  if (target) return navigateTo(target.path, target.replace ? { replace: true } : undefined)
})
