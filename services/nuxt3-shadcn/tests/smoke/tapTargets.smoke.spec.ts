/**
 * Everything a finger can tap is at least 40px each way (#180).
 *
 * On a touch screen a 32px tab or a 24px icon button is easy to miss, and the
 * miss lands on whatever is next to it. The shared controls (Button, Input,
 * SelectTrigger, TabsTrigger, Checkbox, Switch, the menu items) get a 40px
 * minimum through the `pointer-coarse:` variant (tailwind.config.js), and
 * native fields through a `(pointer: coarse)` rule in assets/css/tailwind.css.
 * Keyed on the pointer, not the width: a desktop with a mouse keeps its denser
 * sizes, which the last test here checks.
 *
 * The sweep loads every static route at 375x667 with touch (so `pointer:
 * coarse` matches) on the route sweep's backend-free stubs, and lists every
 * visible button, link, field, tab, checkbox and switch whose hit area is under
 * 40px high or wide. The hit area counts what a tap really reaches:
 *
 *   - the element's own box, grown by an absolutely positioned ::after (the
 *     Switch's invisible touch margin);
 *   - for a checkbox or radio, the box of its wrapping <label> or of a
 *     `<label for>` that names it, when that label is big enough.
 *
 * A link or button inside running text (in a sentence) is exempt, as in WCAG
 * 2.5.8. With empty data the sweep covers headers, toolbars, filters, tabs,
 * forms and empty states, not rows rendered from data, so a second block
 * ("pages with data") stubs a few pages with rows: the recipe list, a recipe,
 * a batch in planning, a mash profile and a video.
 */
import { expect, test, type BrowserContext, type Page, type Route } from '@playwright/test'
import { discoverRoutes } from './routes'
import { seedSession, stubNetwork } from './stubApi'

const { staticRoutes } = discoverRoutes()

/** Swept signed out: a seeded token redirects /login away. */
const LOGIN_ROUTE = '/login'
/** A 404 in a production build (#243); nothing to measure. */
const DEV_ONLY_ROUTES = ['/debug-api']

const routes = staticRoutes.filter((route) => !DEV_ONLY_ROUTES.includes(route))

const VIEWPORT = { width: 375, height: 667 }
/** The smallest hit area, in CSS px, each way. */
const MIN_TARGET = 40
/** Sub-pixel rounding is not a small target. */
const TOLERANCE = 0.5

interface SmallTarget {
  name: string
  tag: string
  width: number
  height: number
}

/**
 * Known small targets in files other work is editing right now. Each entry is
 * skipped until that work lands; an entry that no longer matches is reported
 * as an annotation, not a failure, so the other fix can land first. Empty: the
 * library breadcrumb went with the list-page scaffold (#122, #633).
 */
const KNOWN_FAILURES: Array<{
  route: string
  name: RegExp
  file: string
  issue: string
}> = []

/** Every visible interactive element whose hit area is under the minimum. */
const findSmallTargets = (
  page: Page,
  limits: { min: number; tol: number }
): Promise<SmallTarget[]> =>
  page.evaluate(({ min, tol }) => {
    const viewportWidth = document.documentElement.clientWidth
    const selector = [
      'button',
      'a[href]',
      'input:not([type="hidden"])',
      'select',
      'textarea',
      '[role="button"]',
      '[role="tab"]',
      '[role="checkbox"]',
      '[role="switch"]',
      '[role="combobox"]',
    ].join(', ')

    const isVisible = (element: Element): boolean => {
      const box = element.getBoundingClientRect()
      if (box.width === 0 || box.height === 0) return false
      if (box.right <= 0 || box.left >= viewportWidth) return false
      if (
        !element.checkVisibility({
          visibilityProperty: true,
          opacityProperty: true,
        })
      ) {
        return false
      }
      for (let node: Element | null = element; node; node = node.parentElement) {
        const style = getComputedStyle(node)
        if (style.clip && style.clip !== 'auto') return false
        if (style.clipPath && style.clipPath.startsWith('inset(50%')) return false
      }
      if (element.closest('[inert], [aria-hidden="true"]')) return false
      return true
    }

    /**
     * A link or button in a sentence: WCAG 2.5.8 exempts it from the size
     * rule. It is inline (a button's own default is inline-block) and its
     * parent holds running text of its own around it, such as a "1:30"
     * timestamp in a video description.
     */
    const isInlineTextLink = (element: Element): boolean =>
      ((element.tagName === 'A' &&
        getComputedStyle(element).display === 'inline') ||
        (element.tagName === 'BUTTON' &&
          /^inline(-block)?$/.test(getComputedStyle(element).display))) &&
      !!element.parentElement &&
      [...element.parentElement.childNodes].some(
        (node) =>
          node.nodeType === Node.TEXT_NODE && !!node.textContent?.trim()
      )

    const px = (value: string): number =>
      value.endsWith('px') ? parseFloat(value) : 0

    /** The element's box, grown by an absolutely positioned ::after. */
    const hitArea = (element: Element): { width: number; height: number } => {
      const box = element.getBoundingClientRect()
      let { width, height } = box
      const after = getComputedStyle(element, '::after')
      if (after.content !== 'none' && after.position === 'absolute') {
        height = Math.max(height, box.height - px(after.top) - px(after.bottom))
        width = Math.max(width, box.width - px(after.left) - px(after.right))
      }
      return { width, height }
    }

    const bigEnough = (size: { width: number; height: number }): boolean =>
      size.width >= min - tol && size.height >= min - tol

    /** A checkbox or radio is reached through its label as well. */
    const labelIsBigEnough = (element: Element): boolean => {
      const input = element as HTMLInputElement
      if (input.tagName !== 'INPUT' || !/^(checkbox|radio)$/.test(input.type)) {
        return false
      }
      const labels = [
        input.closest('label'),
        input.id
          ? document.querySelector(`label[for="${CSS.escape(input.id)}"]`)
          : null,
      ]
      return labels.some(
        (label) => !!label && bigEnough(label.getBoundingClientRect())
      )
    }

    const describe = (element: Element): string => {
      const input = element as HTMLInputElement
      const text = (element as HTMLElement).innerText?.replace(/\s+/g, ' ').trim()
      return (
        element.getAttribute('aria-label') ||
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
      .filter((element) => isVisible(element) && !isInlineTextLink(element))
      .filter((element) => !bigEnough(hitArea(element)))
      .filter((element) => !labelIsBigEnough(element))
      .map((element) => {
        const size = hitArea(element)
        return {
          name: describe(element),
          tag: element.tagName.toLowerCase(),
          width: Math.round(size.width),
          height: Math.round(size.height),
        }
      })
  }, limits)

const format = (route: string, target: SmallTarget): string =>
  `${route}: ${target.tag} "${target.name}" is ${target.width}x${target.height}`

const settle = async (page: Page) => {
  await expect(page.locator('#__nuxt > *').first()).toBeAttached()
  await page
    .waitForLoadState('networkidle', { timeout: 5_000 })
    .catch((): undefined => undefined)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
    )
  })
}

test.describe('touch: every tap target is at least 40px', () => {
  test.use({ viewport: VIEWPORT, hasTouch: true, isMobile: true })

  for (const route of routes) {
    test(`${route} at ${VIEWPORT.width}px`, async ({ context, page, baseURL }) => {
      if (route !== LOGIN_ROUTE) await seedSession(context)
      await stubNetwork(context, baseURL as string)

      await page.goto(route, { waitUntil: 'domcontentloaded' })
      await settle(page)
      expect(
        await page.evaluate(() => matchMedia('(pointer: coarse)').matches),
        'the sweep must run with a coarse pointer'
      ).toBe(true)

      const small = await findSmallTargets(page, {
        min: MIN_TARGET,
        tol: TOLERANCE,
      })
      const known = KNOWN_FAILURES.filter((entry) => entry.route === route)
      const unexpected = small.filter(
        (target) => !known.some((entry) => entry.name.test(target.name))
      )
      for (const entry of known) {
        const seen = small.some((target) => entry.name.test(target.name))
        test.info().annotations.push({
          type: seen ? 'known failure' : 'known failure no longer seen',
          description: `${entry.name} in ${entry.file} (${entry.issue})${
            seen ? '' : ': delete its KNOWN_FAILURES entry'
          }`,
        })
      }

      expect(
        unexpected.map((target) => format(route, target)),
        `${route} has tap targets under ${MIN_TARGET}px`
      ).toEqual([])
    })
  }

  test('the phone menu: the bar and every menu entry', async ({
    context,
    page,
    baseURL,
  }) => {
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    await page.goto('/dashboard', { waitUntil: 'domcontentloaded' })
    await settle(page)
    await page.getByTestId('app-bar-menu').click()
    await expect(page.getByRole('button', { name: 'Close menu' })).toBeVisible()

    const small = await findSmallTargets(page, {
      min: MIN_TARGET,
      tol: TOLERANCE,
    })
    expect(small.map((target) => format('menu', target))).toEqual([])
  })

  test('coverage: the sweep sees the routes', () => {
    expect(routes.length).toBeGreaterThan(20)
  })
})

/*
 * Pages with data. The sweep above sees every list empty, so it never meets a
 * row: a recipe name, an ingredient on the planning card, a mash step, a video
 * chapter. These fixtures are the smallest payloads that make those rows
 * render; everything else still gets the sweep's empty stubs.
 */
const RECIPE = {
  id: 1,
  name: 'Porter',
  version: 1,
  type: 'All Grain',
  brewer: 'Test Brewer',
  batch_size: 20,
  boil_size: 25,
  boil_time: 60,
  efficiency: 75,
  og: 1.065,
  fg: 1.012,
  abv: 6.9,
  ibu: 65,
  est_color: 8,
  is_batch: false,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
  fermentables: [{ id: 1, recipe_id: 1, name: 'Pale Malt', type: 'Grain', yield_: 80, color: 3, amount: 5 }],
  hops: [{ id: 1, recipe_id: 1, name: 'Cascade', alpha: 5.5, form: 'Pellet', amount: 30, use: 'Boil', time: 60 }],
  miscs: [{ id: 1, recipe_id: 1, name: 'Whirlfloc', type: 'Fining', use: 'Boil', amount: 1, time: 15 }],
  yeasts: [{ id: 1, recipe_id: 1, name: 'SafAle US-05', type: 'Ale', form: 'Dry', amount: 11, laboratory: 'Fermentis', attenuation: 78 }],
}

const RECIPES = [
  RECIPE,
  { ...RECIPE, id: 2, name: 'American Pale Ale With A Long Name' },
  { ...RECIPE, id: 3, name: 'Kolsch' },
]

/** A batch still in planning: the planning card with one of each ingredient. */
const PLANNING_BATCH = {
  id: 3,
  batch_name: 'Pilsner #1',
  batch_number: 1,
  batch_size: 20,
  status: 'planning',
  recipe_id: 1,
  brew_date: '2026-12-07T12:00:00Z',
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
  recipe: { id: 1, name: 'Pilsner', is_batch: false, og: 1.05, fg: 1.01, abv: 5.2, ibu: 38, est_color: 3.5, boil_time: 90 },
  inventory_fermentables: [{ id: 8, batch_id: 3, name: 'Pilsner Malt', type: 'Grain', yield_: 82, color: 2, amount: 4.5, inventory: 4.95 }],
  inventory_hops: [{ id: 6, batch_id: 3, name: 'Saaz', alpha: 3.5, form: 'Pellet', amount: 25, use: 'Boil', time: 15, inventory: 50 }],
  inventory_miscs: [{ id: 3, batch_id: 3, name: 'Salt', type: 'Water Agent', use: 'Mash', amount: 2, time: 0 }],
  inventory_yeasts: [{ id: 3, batch_id: 3, name: 'SafLager W-34/70', type: 'Lager', form: 'Dry', amount: 11, laboratory: 'Fermentis', attenuation: 80, generation: 0 }],
}

const MASH_PROFILE = { id: 1, name: 'Step Mash', grain_temp: 20, tun_temp: 20, sparge_temp: 78, ph: 5.4, notes: 'Test profile.' }
const MASH_STEPS = [
  { id: 1, mash_id: 1, name: 'Protein Rest', type: 'Temperature', step_temp: 52, step_time: 15, ramp_time: 5, end_temp: 52 },
  { id: 2, mash_id: 1, name: 'Mash Out', type: 'Temperature', step_temp: 78, step_time: 10, ramp_time: 5, end_temp: 78 },
]

const videoSummary = (id: number) => ({
  id,
  youtube_video_id: `vid${String(id).padStart(8, '0')}`,
  title: `Brew day ${id}: mash pH and water chemistry`,
  thumbnail_url: null as string | null,
  duration_seconds: 900,
  published_at: '2024-03-01T17:00:00Z',
  view_count: 1000,
  channel_title: 'Test Channel',
  is_available: true,
  unavailable_reason: null as string | null,
  state: { status: 'unwatched', position_seconds: 0, watched_at: null as string | null, last_watched_at: null as string | null, favourite: false, watch_later: false, rating: null as number | null, notes: null as string | null },
})

/** Chapters, a description long enough to fold, and playlist neighbours. */
const VIDEO = {
  ...videoSummary(2),
  description: `How mash pH works.\n\n0:00 Intro\n1:30 Why pH matters\n10:02 Adjusting\n\n${'Notes on the brew. '.repeat(20)}`,
  tags: ['mash'],
  like_count: 10,
  playlists: [{ playlist_id: 1, title: 'All grain brewing' }],
  playlist: { playlist_id: 1, title: 'All grain brewing', index: 1, size: 3, previous: videoSummary(1), next: videoSummary(3) },
}

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

/** The sweep's empty stubs, plus the fixtures above. Later routes win. */
const stubWithData = async (context: BrowserContext, baseURL: string) => {
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route(/\/api\/recipes(\?.*)?$/, (route) => fulfill(route, RECIPES))
  await context.route(/\/api\/recipes\/1(\?.*)?$/, (route) => fulfill(route, RECIPE))
  await context.route(/\/api\/batches\/3(\?.*)?$/, (route) => fulfill(route, PLANNING_BATCH))
  await context.route(/\/api\/mash\/1(\?.*)?$/, (route) => fulfill(route, MASH_PROFILE))
  await context.route(/\/api\/mash\/1\/steps(\?.*)?$/, (route) => fulfill(route, MASH_STEPS))
  await context.route(/\/api\/video-library\/videos\/2(\?.*)?$/, (route) => fulfill(route, VIDEO))
  // The page would load YouTube's player script; answer it with nothing.
  await context.route('https://www.youtube.com/iframe_api', (route) =>
    route.fulfill({ status: 200, headers: { 'content-type': 'text/javascript' }, body: '' })
  )
}

/** What each page must show before it is measured: the rows under test. */
const DATA_ROUTES: Array<{ route: string; ready: (page: Page) => ReturnType<Page['getByRole']> }> = [
  { route: '/recipes', ready: (page) => page.getByRole('link', { name: 'Kolsch' }) },
  { route: '/recipes/1', ready: (page) => page.getByRole('link', { name: 'Back to Recipes' }) },
  { route: '/batches/3', ready: (page) => page.getByRole('button', { name: /^Saaz/ }) },
  { route: '/profiles/mash/1', ready: (page) => page.getByRole('button', { name: 'Add Step' }) },
  { route: '/library/videos/2', ready: (page) => page.getByRole('button', { name: '1 star' }) },
]

test.describe('touch: pages with data', () => {
  test.use({ viewport: VIEWPORT, hasTouch: true, isMobile: true })

  for (const { route, ready } of DATA_ROUTES) {
    test(`${route} with data at ${VIEWPORT.width}px`, async ({ context, page, baseURL }) => {
      await stubWithData(context, baseURL as string)
      await page.goto(route, { waitUntil: 'domcontentloaded' })
      await expect(ready(page).first()).toBeVisible()
      await settle(page)

      const small = await findSmallTargets(page, { min: MIN_TARGET, tol: TOLERANCE })
      expect(
        small.map((target) => format(route, target)),
        `${route} has tap targets under ${MIN_TARGET}px`
      ).toEqual([])
    })
  }

  test('the planning card\'s Water rows stay inside the card on a tablet', async ({
    context,
    page,
    baseURL,
  }) => {
    // At 768px the planning cards are three to a row, and the Water card is
    // about 230px wide: a loss field and its unit ("%/hr") used to run past
    // the card, and past the screen.
    await page.setViewportSize({ width: 768, height: 1024 })
    await stubWithData(context, baseURL as string)
    await page.goto('/batches/3', { waitUntil: 'domcontentloaded' })
    const evaporation = page.getByText('Boil Evaporation', { exact: true })
    await expect(evaporation).toBeVisible()
    await settle(page)

    const outside = await evaporation.evaluate((label) => {
      const card = label.closest('.rounded-lg, .rounded-xl')
      if (!card) return ['no card']
      const edge = card.getBoundingClientRect()
      return [...card.querySelectorAll('input, span')]
        .filter((element) => {
          const box = element.getBoundingClientRect()
          return box.width > 0 && (box.right > edge.right + 0.5 || box.left < edge.left - 0.5)
        })
        .map((element) => (element as HTMLElement).innerText || element.outerHTML.slice(0, 60))
    })
    expect(outside).toEqual([])
  })
})

test.describe('mouse: desktop sizes are unchanged', () => {
  test.use({ viewport: { width: 1280, height: 900 }, hasTouch: false })

  test('a small button keeps its desktop height with a fine pointer', async ({
    context,
    page,
    baseURL,
  }) => {
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    await page.goto('/calendar', { waitUntil: 'domcontentloaded' })
    await settle(page)
    expect(await page.evaluate(() => matchMedia('(pointer: coarse)').matches)).toBe(
      false
    )
    // "Today" is a size="sm" Button: 36px (h-9) for a mouse, as before.
    const today = page.getByRole('button', { name: 'Today' })
    const box = await today.boundingBox()
    expect(box?.height).toBe(36)
  })
})
