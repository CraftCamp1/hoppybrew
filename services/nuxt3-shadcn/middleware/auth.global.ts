/**
 * Route guard: require a session for every page except public ones.
 * Client-only (the app is SPA, ssr: false).
 *
 * The session is an `HttpOnly` cookie (#614) that no script can see, so
 * "signed in" is whatever `/auth/me` said. It is asked once per page load
 * (`useCurrentUser().ensureSession`), not once per navigation.
 */
import { authGuardTarget } from '~/composables/returnPath'

export default defineNuxtRouteMiddleware(async (to) => {
  if (!import.meta.client) return

  const session = await useCurrentUser().ensureSession()
  const signedIn = session === 'unknown' ? null : session === 'signed-in'
  const target = authGuardTarget(to, signedIn)
  if (target) return navigateTo(target.path, target.replace ? { replace: true } : undefined)
})
