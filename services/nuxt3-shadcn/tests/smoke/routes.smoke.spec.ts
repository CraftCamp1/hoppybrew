/**
 * Route smoke sweep: every static route of the BUILT app must still render.
 *
 * Why this exists (issue #364): `/products` shipped broken in July 2026 and
 * nobody noticed for three months. The page threw during `<script setup>` (a
 * `watch` reading refs declared further down -- temporal dead zone), so Nuxt
 * replaced the whole app with its 500 error page. Nothing caught it: unit tests
 * do not mount pages, `yarn build` compiles a page that throws at runtime just
 * fine, and no test ever loaded the built app.
 *
 * What a failure here means: opening that URL in a browser shows the error
 * page or blows up, i.e. the page is unusable. The sweep deliberately asserts
 * nothing about content -- it answers "does this route render at all", which is
 * the one question the rest of the suite does not ask.
 *
 * How it stays cheap enough for PR CI: one browser (chromium), no backend, no
 * database. The session is a seeded localStorage token and every outbound
 * request is answered in the browser with an empty payload (see stubApi.ts).
 *
 * Not covered: routes with a dynamic segment (`/recipes/[id]`), which need a
 * real id from real data. They are listed by the "coverage" test below so the
 * gap is visible rather than forgotten.
 */
import { expect, test, type Page } from '@playwright/test'
import { discoverRoutes } from './routes'
import { iconCdnRequestsFrom, seedSession, stubNetwork } from './stubApi'

const { staticRoutes, dynamicRoutes } = discoverRoutes()

/** /login is swept signed out, by its own test: a token redirects away. */
const LOGIN_ROUTE = '/login'

/**
 * Pages that must NOT render in a production build. `pages/debug-api.vue`
 * throws a 404 unless `import.meta.dev` (issue #243: developer-only tooling
 * must not be reachable in a deployed app). The sweep asserts that instead of
 * counting it as a broken route.
 */
const DEV_ONLY_ROUTES = ['/debug-api']

const signedInRoutes = staticRoutes.filter(
  (route) => route !== LOGIN_ROUTE && !DEV_ONLY_ROUTES.includes(route)
)

/** Nuxt's error page titles itself "<status> - <message> | Nuxt". */
const ERROR_PAGE_TITLE = /^(\d{3})\s*-\s*(.*?)(?:\s*\|\s*Nuxt)?$/

/**
 * Load one route and assert the app rendered it. Collects the browser-side
 * failure signals first, because a page that throws during setup produces no
 * uncaught exception at all -- Nuxt catches it and renders the error page.
 */
const expectRouteRenders = async (page: Page, route: string): Promise<void> => {
  const crashes: string[] = []
  const serverErrors: string[] = []
  // #374: the app must render with no icon CDN reachable. Registered before
  // the navigation so the very first icon request would be caught.
  const iconCdnRequests = iconCdnRequestsFrom(page)

  page.on('pageerror', (error) => {
    crashes.push(`uncaught: ${error.message}`)
  })
  page.on('response', (response) => {
    if (response.status() >= 500) {
      serverErrors.push(`${response.status()} ${response.url()}`)
    }
  })

  const response = await page.goto(route, { waitUntil: 'domcontentloaded' })
  expect(response?.status(), `${route} was not served by the app`).toBeLessThan(
    400
  )

  // The app is a SPA (ssr: false): the document arrives as an empty shell and
  // the page only exists once Nuxt has mounted something into #__nuxt. Assert
  // on child elements rather than text -- a page whose first paint is all
  // icons and skeletons has no text yet, and that is not a failure.
  await expect(page.locator('#__nuxt > *').first()).toBeAttached()

  // Let onMounted work and its (stubbed) requests settle, so a crash in an
  // async hook is attributed to this route. Best-effort: a page that holds a
  // request open must not fail the sweep for it.
  await page
    .waitForLoadState('networkidle', { timeout: 5_000 })
    .catch((): undefined => undefined)

  const title = await page.title()
  const asErrorPage = title.match(ERROR_PAGE_TITLE)
  expect(
    asErrorPage ? `${asErrorPage[1]}: ${asErrorPage[2]}` : null,
    `${route} rendered Nuxt's error page`
  ).toBeNull()

  expect(crashes, `${route} raised an uncaught exception`).toEqual([])
  expect(serverErrors, `${route} got a 5xx`).toEqual([])

  // Icons are bundled into the client chunk (#374). A request here means a
  // glyph escaped the bundle and the page would be blank without the internet.
  expect(
    iconCdnRequests,
    `${route} asked an icon CDN for a glyph; it must be in the client bundle`
  ).toEqual([])
}

test.describe('built app route smoke', () => {
  test.describe('signed in', () => {
    test.beforeEach(async ({ context, baseURL }) => {
      await seedSession(context)
      await stubNetwork(context, baseURL as string)
    })

    for (const route of signedInRoutes) {
      test(`renders ${route}`, async ({ page }) => {
        await expectRouteRenders(page, route)

        // A protected route must not have been bounced to the login page: that
        // would make every assertion above pass against the login page.
        expect(
          new URL(page.url()).pathname,
          `${route} was redirected to the login page`
        ).not.toBe(LOGIN_ROUTE)
      })
    }

    for (const route of DEV_ONLY_ROUTES) {
      test(`${route} stays unreachable in a production build`, async ({
        page,
      }) => {
        await page.goto(route, { waitUntil: 'domcontentloaded' })
        await expect(page.locator('#__nuxt > *').first()).toBeAttached()
        // Polled, not sampled once. This app is `ssr: false`, so the shell
        // mounts first and only then does the page's setup throw and Nuxt
        // swap in the error component -- which is what sets the title. A
        // single read right after the first child attaches can therefore
        // still see "HoppyBrew", and does: this assertion failed on a branch
        // whose only effect on the build was a new auto-imported composable,
        // i.e. a few milliseconds of chunk timing. The condition is right,
        // the sampling was not.
        await expect
          .poll(() => page.title(), { timeout: 10_000 })
          .toMatch(/^404\b/)
      })
    }
  })

  test(`renders ${LOGIN_ROUTE} signed out`, async ({ browser, baseURL }) => {
    // No seeded token here, so this also covers the signed-out entry point.
    const context = await browser.newContext()
    await stubNetwork(context, baseURL as string)
    try {
      const page = await context.newPage()
      await expectRouteRenders(page, LOGIN_ROUTE)
      expect(new URL(page.url()).pathname).toBe(LOGIN_ROUTE)
    } finally {
      await context.close()
    }
  })

  test('coverage: which routes the sweep sees', async () => {
    // Fails loudly if page discovery ever returns nothing: a refactor that
    // moves the pages/ directory would otherwise turn the sweep into a no-op.
    expect(signedInRoutes.length).toBeGreaterThan(20)
    test.info().annotations.push(
      { type: 'swept', description: staticRoutes.join(' ') },
      {
        type: 'not swept (dynamic segment)',
        description: dynamicRoutes.join(' '),
      }
    )
  })
})
