/**
 * The notice itself: what it says, and what it does when tapped (#433).
 *
 * The state is never set by hand here -- it is driven through the real
 * `classifyApiFailure` against a stubbed network that answers the way the
 * public edge was measured answering. So these tests fail if either the
 * detection or the rendering breaks, which is the pairing that matters: a
 * correct diagnosis nobody can see is the fault this work fixes.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import ApiNotice from '@/components/ApiNotice.vue'
import {
  ACCESS_EXPIRED_MESSAGE,
  UNREACHABLE_MESSAGE,
  classifyApiFailure,
  __resetApiNotice,
} from '@/composables/useApiNotice'
import { specGlobals } from '../utils/specGlobals'

let wrapper: VueWrapper | null = null

/** Access's 401 to a probe carrying X-Requested-With, as measured at the edge. */
const cloudflare401 = () =>
  new Response('<html>401 Unauthorized ... cloudflare</html>', {
    status: 401,
    headers: {
      'content-type': 'text/html',
      'www-authenticate': 'Cloudflare-Access resource_metadata="https://x/y"',
    },
  })

/** Put the shared state into 'access-expired' the way the app gets there. */
const accessExpires = () =>
  classifyApiFailure({
    baseFetch: (async () => cloudflare401()) as unknown as typeof fetch,
    apiBase: '/api',
  })

/** Likewise for 'unreachable': nothing answers, not even the probe. */
const nothingAnswers = () =>
  classifyApiFailure({
    baseFetch: (async () => {
      throw new TypeError('NetworkError when attempting to fetch resource.')
    }) as unknown as typeof fetch,
    apiBase: '/api',
  })

// Queried from the document, with the component attached to it: that is how a
// page really finds this banner, and it is no longer teleported (it sits in the
// flow above <NuxtLayout> so it pushes the app down rather than covering it).
const notice = () => document.querySelector('[data-testid="api-notice"]')
const signInButton = () =>
  document.querySelector(
    '[data-testid="api-notice-signin"]'
  ) as HTMLButtonElement | null

describe('ApiNotice', () => {
  let assign: ReturnType<typeof vi.fn>

  beforeEach(() => {
    __resetApiNotice()
    // jsdom refuses a real navigation, and a real one is the point of the
    // button, so the one thing stubbed is the browser's own `assign`.
    assign = vi.fn()
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...window.location, assign, pathname: '/dashboard' },
    })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    document.body.innerHTML = ''
  })

  it('shows nothing at all while the API is answering', async () => {
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    // The quiet case is every case for a working app, so it is worth pinning:
    // a banner that renders empty would be a permanent strip of nothing.
    expect(notice()).toBeNull()
  })

  it('names an expired sign-in and offers a way back in', async () => {
    await accessExpires()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    const node = notice()
    expect(node).not.toBeNull()
    expect(node?.getAttribute('data-state')).toBe('access-expired')
    expect(node?.textContent).toContain(ACCESS_EXPIRED_MESSAGE)
    // Never the browser's wording, which is what this replaces.
    expect(node?.textContent).not.toMatch(/NetworkError|Failed to fetch/)
    // And it tells the user what will happen, so the button is not a leap.
    expect(node?.textContent).toContain('come straight back to this page')
    expect(signInButton()).not.toBeNull()
    expect(signInButton()?.textContent).toContain('Sign in again')
  })

  it('is announced to a screen reader as it appears', async () => {
    await accessExpires()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    // It appears without any user action, so nothing else would mention it.
    expect(notice()?.getAttribute('role')).toBe('alert')
    expect(notice()?.getAttribute('aria-live')).toBe('assertive')
  })

  it('says plainly that it cannot reach HoppyBrew, with no sign-in to offer', async () => {
    await nothingAnswers()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    const node = notice()
    expect(node?.getAttribute('data-state')).toBe('unreachable')
    expect(node?.textContent).toContain(UNREACHABLE_MESSAGE)
    expect(node?.textContent).not.toMatch(/NetworkError|Failed to fetch/)
    // No button: signing in cannot help when there is nothing to sign in to,
    // and offering it would send the user round a loop.
    expect(signInButton()).toBeNull()
    expect(node?.textContent).not.toContain('Sign in again')
  })

  it('goes to /api/reauth as a real navigation, carrying the current page', async () => {
    specGlobals.useRoute = vi.fn(() => ({
      path: '/batches/12',
      fullPath: '/batches/12?tab=notes',
      query: { tab: 'notes' },
      params: { id: '12' },
    }))
    await accessExpires()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    signInButton()?.click()

    // `window.location.assign`, not `navigateTo`: client-side routing would
    // never leave the browser, so Cloudflare Access would never see a request
    // and the PIN page would never appear.
    expect(assign).toHaveBeenCalledTimes(1)
    expect(assign).toHaveBeenCalledWith(
      '/api/reauth?next=%2Fbatches%2F12%3Ftab%3Dnotes'
    )
    // fullPath, so the open tab survives the round trip.
    expect(assign.mock.calls[0][0]).toContain('tab%3Dnotes')
  })

  it('leaves the page underneath usable', async () => {
    await accessExpires()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    // Not a modal, by decision: a brewer holding a phone over a fermenter
    // should not have a dialog to dismiss, and cached data already on screen is
    // still worth reading while the session is renewed.
    //
    // `sticky`, not `fixed`: the preview screenshots at 390x844 showed a fixed
    // banner sitting on top of the app's header, which on a phone means the
    // hamburger menu -- the only navigation there is -- was unreachable. In
    // the flow it pushes the page down and hides nothing.
    const classes = notice()?.className ?? ''
    expect(classes).toContain('sticky')
    expect(classes).not.toContain('fixed')
    expect(classes).not.toContain('inset-0')
    expect(document.querySelector('[role="dialog"]')).toBeNull()
  })

  it('gives the button a touch target big enough for a phone', async () => {
    await accessExpires()
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nextTick()

    // min-h-11 is 44px, the smallest target worth tapping (#303); full width
    // on phone, inline from sm: up.
    const classes = signInButton()?.className ?? ''
    expect(classes).toContain('min-h-11')
    expect(classes).toContain('w-full')
    expect(classes).toContain('sm:w-auto')
  })

  it('leaves "no connection" to the Tasting Journal, which goes on without', async () => {
    const before = specGlobals.useRoute
    specGlobals.useRoute = vi.fn(() => ({ path: '/library/journal', fullPath: '/library/journal', query: {} }))
    wrapper = mount(ApiNotice, { attachTo: document.body })
    await nothingAnswers()
    await nextTick()
    expect(notice()).toBeNull()
    // An expired Access sign-in needs the person, there as anywhere.
    __resetApiNotice()
    await accessExpires()
    await nextTick()
    expect(signInButton()).not.toBeNull()
    specGlobals.useRoute = before
  })
})
