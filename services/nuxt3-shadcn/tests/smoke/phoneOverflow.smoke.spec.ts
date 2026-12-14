/**
 * Nothing a user can tap is cut off at phone width (#180).
 *
 * The layout's content pane is `min-w-0 overflow-x-clip` (#300): a stray wide
 * element can no longer make the whole page scroll sideways. The price is that
 * overflow is now silent. A button pushed past the right edge is not reachable
 * by scrolling either -- it is simply clipped, and nobody notices until a user
 * on a phone cannot find "Save". The /products header was one such case
 * (#528).
 *
 * This sweep loads every static route at 375x667 with touch (the yardstick of
 * #180 and of dialogPhone.smoke.spec.ts) on the same backend-free stubs as the
 * route sweep, and lists every visible interactive element -- button, a[href],
 * input, select, [role=button], [role=tab] -- whose box starts left of 0 or
 * ends right of the viewport. An element inside an ancestor that scrolls
 * sideways (`overflow-x: auto|scroll` whose content is wider than it) is fine:
 * the user can scroll it into view. That is the pattern for wide tables and
 * tab strips.
 *
 * With empty data most pages show their empty state, so this covers headers,
 * toolbars, filters, tabs and forms -- the parts that do not depend on rows.
 * Dynamic routes (`/recipes/[id]`) are not swept, as in the route sweep.
 */
import { expect, test, type Page } from '@playwright/test'
import { discoverRoutes } from './routes'
import { seedSession, stubNetwork } from './stubApi'

const { staticRoutes } = discoverRoutes()

/** Swept signed out: a seeded token redirects /login away. */
const LOGIN_ROUTE = '/login'
/** A 404 in a production build (#243); nothing to measure. */
const DEV_ONLY_ROUTES = ['/debug-api']

const routes = staticRoutes.filter((route) => !DEV_ONLY_ROUTES.includes(route))

const VIEWPORT = { width: 375, height: 667 }
/** Sub-pixel rounding is not a cut-off button. */
const TOLERANCE = 0.5

interface Offender {
  /** Accessible name, else text, else a description of the element. */
  name: string
  tag: string
  box: { left: number; right: number; top: number; width: number }
}

/**
 * Known offenders in files other work is editing right now. Each entry is
 * skipped by the sweep until that work lands; then delete the entry. An entry
 * that no longer matches anything is reported as an annotation, not a failure,
 * so the fix landing first does not break this test.
 */
const KNOWN_FAILURES: Array<{
  route: string
  name: RegExp
  file: string
  issue: string
}> = []

/** Every visible interactive element cut off at the left or right edge. */
const findOffenders = (page: Page, tolerance: number): Promise<Offender[]> =>
  page.evaluate((tol) => {
    const width = document.documentElement.clientWidth
    const selector =
      'button, a[href], input, select, [role="button"], [role="tab"]'

    const isVisible = (element: Element): boolean => {
      const box = element.getBoundingClientRect()
      if (box.width === 0 || box.height === 0) return false
      // checkVisibility covers display:none, visibility:hidden, opacity:0 and
      // content-visibility anywhere up the tree.
      if (
        !element.checkVisibility({
          visibilityProperty: true,
          opacityProperty: true,
        })
      ) {
        return false
      }
      // Visually hidden on purpose: `sr-only` and its kin (1px and clipped).
      for (let node: Element | null = element; node; node = node.parentElement) {
        const style = getComputedStyle(node)
        if (style.clip && style.clip !== 'auto') return false
        if (style.clipPath && style.clipPath.startsWith('inset(50%')) return false
      }
      // A closed off-canvas panel is inert or aria-hidden, not cut off.
      if (element.closest('[inert], [aria-hidden="true"]')) return false
      return true
    }

    /** True when an ancestor lets the user scroll this element into view. */
    const inSidewaysScroller = (element: Element): boolean => {
      for (
        let node = element.parentElement;
        node && node !== document.documentElement;
        node = node.parentElement
      ) {
        const overflowX = getComputedStyle(node).overflowX
        if (
          (overflowX === 'auto' || overflowX === 'scroll') &&
          node.scrollWidth > node.clientWidth
        ) {
          return true
        }
      }
      return false
    }

    const describe = (element: Element): string => {
      const labelledBy = element.getAttribute('aria-labelledby')
      const byId = labelledBy
        ?.split(/\s+/)
        .map((id) => document.getElementById(id)?.textContent?.trim())
        .filter(Boolean)
        .join(' ')
      const input = element as HTMLInputElement
      const text = (element as HTMLElement).innerText?.replace(/\s+/g, ' ').trim()
      return (
        element.getAttribute('aria-label') ||
        byId ||
        (element.id &&
          document.querySelector(`label[for="${CSS.escape(element.id)}"]`)
            ?.textContent?.trim()) ||
        text ||
        element.getAttribute('title') ||
        input.placeholder ||
        input.name ||
        `<${element.tagName.toLowerCase()} class="${element.getAttribute('class') ?? ''}">`
      ).slice(0, 80)
    }

    return [...document.querySelectorAll(selector)]
      .filter((element) => {
        const box = element.getBoundingClientRect()
        return box.right > width + tol || box.left < -tol
      })
      .filter((element) => isVisible(element) && !inSidewaysScroller(element))
      .map((element) => {
        const box = element.getBoundingClientRect()
        return {
          name: describe(element),
          tag: element.tagName.toLowerCase(),
          box: {
            left: Math.round(box.left),
            right: Math.round(box.right),
            top: Math.round(box.top),
            width: Math.round(box.width),
          },
        }
      })
  }, tolerance)

const format = (route: string, offender: Offender): string =>
  `${route}: ${offender.tag} "${offender.name}" spans x ${offender.box.left}..${offender.box.right} (width ${offender.box.width}) at y ${offender.box.top}; the viewport is 0..${VIEWPORT.width}`

test.describe('phone width: nothing interactive is cut off', () => {
  test.use({ viewport: VIEWPORT, hasTouch: true })

  for (const route of routes) {
    test(`${route} at ${VIEWPORT.width}px`, async ({ context, page, baseURL }) => {
      if (route !== LOGIN_ROUTE) await seedSession(context)
      await stubNetwork(context, baseURL as string)

      await page.goto(route, { waitUntil: 'domcontentloaded' })
      await expect(page.locator('#__nuxt > *').first()).toBeAttached()
      // Let mounted requests settle and the stubbed (empty) data render.
      await page
        .waitForLoadState('networkidle', { timeout: 5_000 })
        .catch((): undefined => undefined)
      await page.evaluate(async () => {
        await document.fonts.ready
        await new Promise<void>((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
        )
      })

      const offenders = await findOffenders(page, TOLERANCE)
      const known = KNOWN_FAILURES.filter((entry) => entry.route === route)
      const unexpected = offenders.filter(
        (offender) => !known.some((entry) => entry.name.test(offender.name))
      )
      for (const entry of known) {
        const seen = offenders.some((offender) => entry.name.test(offender.name))
        test.info().annotations.push({
          type: seen ? 'known failure' : 'known failure no longer seen',
          description: `${entry.name} in ${entry.file} (${entry.issue})${
            seen ? '' : ': delete its KNOWN_FAILURES entry'
          }`,
        })
      }

      expect(
        unexpected.map((offender) => format(route, offender)),
        `${route} has interactive elements cut off at ${VIEWPORT.width}px`
      ).toEqual([])
    })
  }

  test('coverage: the sweep sees the routes', () => {
    expect(routes.length).toBeGreaterThan(20)
  })
})
