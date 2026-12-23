import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The service worker caches only the app's own build output (#560).
 *
 * The video library embeds YouTube: a script from www.youtube.com, a player
 * frame from www.youtube-nocookie.com and thumbnails from i.ytimg.com. None of
 * that may end up in the worker's caches -- it is third-party content with its
 * own caching rules, and a cached player script would go stale. The worker
 * caches nothing at runtime today (every `runtimeCaching` route is
 * NetworkOnly) and precaches only local build files; this pins both.
 *
 * `nuxt.config.ts` cannot be imported under vitest, so the source is read.
 */
const config = readFileSync(resolve(__dirname, '../../nuxt.config.ts'), 'utf8')
const workbox = config.slice(config.indexOf('workbox: {'), config.indexOf('client: {', config.indexOf('workbox: {')))

describe('service worker caching', () => {
  it('has no runtime route that caches', () => {
    const handlers = [...workbox.matchAll(/handler:\s*'(\w+)'/g)].map((m) => m[1])
    expect(handlers.length).toBeGreaterThan(0)
    expect(new Set(handlers)).toEqual(new Set(['NetworkOnly']))
  })

  it('precaches local build files only', () => {
    const match = workbox.match(/globPatterns:\s*\[([^\]]*)\]/)
    expect(match).not.toBeNull()
    expect(match![1]).not.toMatch(/https?:|youtube|ytimg/)
  })

  it('never answers an API request from a cache (#614)', () => {
    // API answers are per user: the session cookie decides whose recipes come
    // back. A cached one could be served to the next person signed in on the
    // same browser. The /api route is network-only, navigations to /api are
    // never answered with the shell, and the precache holds build files only.
    expect(workbox).toMatch(/url\.pathname\.startsWith\('\/api\/'\)[\s\S]*?handler:\s*'NetworkOnly'/)
    expect(workbox).toMatch(/navigateFallbackDenylist:\s*\[[^\]]*\/\^\\\/api\\\//)
  })
})

describe('the app icon', () => {
  it('has a shortcut to a page that exists', () => {
    const [, url] = config.match(/shortcuts:\s*\[[\s\S]*?url:\s*'([^']+)'/)!
    expect(url).toBe('/library/journal')
    expect(existsSync(resolve(__dirname, `../../pages${url}/index.vue`))).toBe(true)
  })
})
