/**
 * The video library with data in it, on a phone (#560).
 *
 * The route sweep (routes / phoneOverflow) sees `/library/videos` empty, as it
 * sees every page. This one seeds a library -- sections, a "Continue
 * watching" row, a page of videos, a video with chapters -- on the same
 * backend-free stubs, and checks at 375x667 with touch that:
 *
 *   - nothing interactive is cut off and the page does not scroll sideways
 *     (the "Continue watching" row scrolls sideways on purpose, inside itself);
 *   - a filter lands in the URL, goes to the API, and survives a reload;
 *   - the video page builds the player on youtube-nocookie.com, shows the
 *     chapters, and fits the screen.
 *
 * YouTube itself is never contacted: the IFrame API script is answered with
 * a fake `YT` that records what the page asked for.
 */
import { expect, test, type BrowserContext, type Page, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const VIEWPORT = { width: 375, height: 667 }

const state = (overrides = {}) => ({
  status: 'unwatched',
  position_seconds: 0,
  watched_at: null as string | null,
  last_watched_at: null as string | null,
  favourite: false,
  watch_later: false,
  rating: null as number | null,
  notes: null as string | null,
  ...overrides,
})

const video = (id: number, title: string, overrides = {}) => ({
  id,
  youtube_video_id: `vid${String(id).padStart(8, '0')}`,
  title,
  thumbnail_url: null as string | null,
  duration_seconds: 845 + id * 60,
  published_at: '2024-03-01T17:00:00Z',
  view_count: 52000 - id,
  channel_title: 'David Heath Homebrew',
  is_available: true,
  unavailable_reason: null as string | null,
  state: state(),
  ...overrides,
})

const VIDEOS = Array.from({ length: 24 }, (_, i) =>
  video(i + 1, `Brew day ${i + 1}: a rather long title about mash pH, water chemistry and step mashing`)
)

const OVERVIEW = {
  configured: true,
  sync: { status: 'ok', started_at: '2026-12-11T02:00:00Z', finished_at: '2026-12-11T02:00:40Z', detail: 'ok' },
  channels: [{ id: 1, handle: '@DavidHeathHomebrew', title: 'David Heath Homebrew', thumbnail_url: null as string | null, last_synced_at: null as string | null }],
  sections: Array.from({ length: 9 }, (_, i) => ({
    key: String(i + 1),
    playlist_id: i + 1,
    channel_id: 1,
    title: `Playlist ${i + 1}: all grain brewing, water chemistry and fermentation`,
    thumbnail_url: null as string | null,
    video_count: 20,
    total_seconds: 20000,
    watched_count: i,
    in_progress_count: 1,
  })),
  continue_watching: VIDEOS.slice(0, 5).map((v) => ({ ...v, state: state({ status: 'in_progress', position_seconds: 300 }) })),
  total_videos: 180,
  watched_count: 12,
  watch_later_count: 3,
  favourite_count: 2,
}

const DETAIL = {
  ...VIDEOS[1],
  description: 'How mash pH works. Kit list: https://example.com/a-very-long-url/that/keeps/going/and/going?with=query&and=more\n\n0:00 Intro\n1:30 Why pH matters\n10:02 Adjusting',
  tags: ['mash', 'water chemistry'],
  like_count: 1000,
  playlists: [{ playlist_id: 1, title: 'Playlist 1' }],
  playlist: { playlist_id: 1, title: 'Playlist 1: all grain brewing', index: 1, size: 20, previous: VIDEOS[0], next: VIDEOS[2] },
}

const FAKE_YT = `
  window.__ytPlayers = [];
  window.YT = { Player: function (el, options) {
    window.__ytPlayers.push({ host: options.host, videoId: options.videoId, playerVars: options.playerVars });
    var frame = document.createElement('div');
    frame.style.width = '100%'; frame.style.height = '100%';
    el.replaceWith(frame);
    this.getCurrentTime = function () { return 0 };
    this.getDuration = function () { return 0 };
    this.seekTo = function () {};
    this.playVideo = function () {};
    this.destroy = function () {};
  } };
  if (window.onYouTubeIframeAPIReady) window.onYouTubeIframeAPIReady();
`

const json = (route: Route, body: unknown, headers: Record<string, string> = {}) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json', ...headers }, body: JSON.stringify(body) })

/** The seeded library, on top of the sweep's empty stubs. Returns the list requests seen. */
const seedLibrary = async (context: BrowserContext, baseURL: string): Promise<string[]> => {
  await seedSession(context)
  await stubNetwork(context, baseURL)
  const listRequests: string[] = []
  await context.route('https://www.youtube.com/iframe_api', (route) =>
    route.fulfill({ status: 200, headers: { 'content-type': 'text/javascript' }, body: FAKE_YT })
  )
  await context.route(/\/api\/auth\/me$/, (route) =>
    json(route, { id: 1, username: 'ada', email: 'a@example.test', full_name: 'Ada', role: 'admin', is_active: true, is_verified: true, created_at: '2026-01-01T00:00:00Z' })
  )
  await context.route(/\/api\/video-library$/, (route) => json(route, OVERVIEW))
  await context.route(/\/api\/video-library\/videos\?/, (route) => {
    listRequests.push(route.request().url())
    return json(route, VIDEOS, { 'X-Total-Count': '180' })
  })
  await context.route(/\/api\/video-library\/videos\/\d+(\?.*)?$/, (route) => json(route, DETAIL))
  return listRequests
}

const settle = async (page: Page) => {
  await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch((): undefined => undefined)
  await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
}

/** Visible interactive elements past either edge, ignoring sideways scrollers. */
const cutOff = (page: Page) =>
  page.evaluate(() => {
    const width = document.documentElement.clientWidth
    const scrolls = (el: Element) => {
      for (let node = el.parentElement; node && node !== document.documentElement; node = node.parentElement) {
        const x = getComputedStyle(node).overflowX
        if ((x === 'auto' || x === 'scroll') && node.scrollWidth > node.clientWidth) return true
      }
      return false
    }
    return [...document.querySelectorAll('button, a[href], input, select, [role="button"]')]
      .filter((el) => {
        const box = el.getBoundingClientRect()
        return box.width > 0 && box.height > 0 && (box.right > width + 0.5 || box.left < -0.5)
      })
      .filter((el) => !scrolls(el) && !el.closest('[inert], [aria-hidden="true"]'))
      .map((el) => (el as HTMLElement).innerText?.trim().slice(0, 60) || el.outerHTML.slice(0, 80))
  })

const pageScrollsSideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 0.5)

test.describe('video library on a phone, with data', () => {
  test.use({ viewport: VIEWPORT, hasTouch: true })

  test('the list fits, and a filter goes to the URL and the API and survives a reload', async ({ context, page, baseURL }) => {
    const requests = await seedLibrary(context, baseURL as string)
    await page.goto('/library/videos')
    await expect(page.getByRole('heading', { name: 'Continue watching' })).toBeVisible()
    await expect(page.getByTestId('video-section-1')).toBeVisible()
    await expect(page.getByTestId('video-card-24')).toBeAttached()
    await settle(page)

    expect(await cutOff(page)).toEqual([])
    expect(await pageScrollsSideways(page)).toBe(false)

    await page.getByRole('button', { name: /Watch later/ }).click()
    await expect(page).toHaveURL(/[?&]later=1/)
    await expect.poll(() => requests.at(-1) ?? '').toContain('watch_later=true')

    await page.reload()
    await expect(page.getByRole('button', { name: /Watch later/ })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('heading', { name: 'Watch later' })).toBeVisible()

    // The folded filters open on a phone and still fit.
    await page.getByRole('button', { name: /^Filters/ }).click()
    await settle(page)
    expect(await cutOff(page)).toEqual([])
  })

  test('the video page builds the nocookie player at the resume point and fits', async ({ context, page, baseURL }) => {
    await seedLibrary(context, baseURL as string)
    await page.goto('/library/videos/2?section=1')
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Brew day 2')
    await expect(page.getByTestId('video-chapters')).toBeVisible()
    await expect.poll(() => page.evaluate(() => (window as any).__ytPlayers?.length ?? 0)).toBe(1)
    const created = await page.evaluate(() => (window as any).__ytPlayers[0])
    expect(created.host).toBe('https://www.youtube-nocookie.com')
    expect(created.playerVars.playsinline).toBe(1)
    await settle(page)

    expect(await cutOff(page)).toEqual([])
    expect(await pageScrollsSideways(page)).toBe(false)
  })
})
