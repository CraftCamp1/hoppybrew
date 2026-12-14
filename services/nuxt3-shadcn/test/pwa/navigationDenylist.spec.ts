import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The service worker serves the cached app shell for every navigation it is
 * not told to leave alone. Two families of path must always reach the network
 * as real navigations, or signing in again through Cloudflare Access cannot
 * work on a device with the app installed:
 *
 * - `/api/reauth`, where "Sign in again" sends the browser (#433);
 * - `/cdn-cgi/access/authorized`, where Cloudflare sends it back after the PIN
 *   to set the session cookie. Served from the cache, that callback never
 *   reaches Cloudflare and the user lands on the app's own 404 page.
 *
 * The list lives in `nuxt.config.ts`, which cannot be imported under vitest,
 * so this reads the literal out of the source and tests the real regexes.
 */
const config = readFileSync(resolve(__dirname, '../../nuxt.config.ts'), 'utf8')

const denylist = (): RegExp[] => {
  const match = config.match(/navigateFallbackDenylist:\s*(\[[^\]]*\])/)
  if (!match) throw new Error('navigateFallbackDenylist not found in nuxt.config.ts')
  // eslint-disable-next-line no-new-func
  return new Function(`return ${match[1]}`)() as RegExp[]
}

const servedFromShell = (path: string) => !denylist().some((re) => re.test(path))

describe('service worker navigation fallback', () => {
  it('lets the Cloudflare Access callback reach the network', () => {
    expect(servedFromShell('/cdn-cgi/access/authorized')).toBe(false)
    expect(servedFromShell('/cdn-cgi/access/logout')).toBe(false)
  })

  it('lets the sign-in-again route reach the network', () => {
    expect(servedFromShell('/api/reauth')).toBe(false)
  })

  it("still serves the app shell for the app's own pages", () => {
    for (const path of ['/', '/dashboard', '/batches/34', '/recipes', '/apiary']) {
      expect(servedFromShell(path)).toBe(true)
    }
  })
})
