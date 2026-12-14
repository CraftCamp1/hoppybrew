/**
 * Dark mode is readable on a phone (#180).
 *
 * The theme's surfaces follow the CSS variables, but a class with a fixed
 * colour does not: a `bg-blue-100` badge stays a pale pill on a dark page,
 * and a white label on `bg-sky-500` that is fine next to a white page reads
 * at 2.8:1 in the dark. Those got `dark:` variants; light mode is unchanged.
 *
 * Two pages on the route sweep's stubs, plus a few rows of data, in dark mode
 * at 375px:
 *
 *   - a recipe: its hop, yeast and misc badges are not light surfaces, and
 *     their text reaches WCAG AA;
 *   - the batch list: each batch's white status label reaches 4.5:1 on its
 *     badge.
 *
 * Contrast is measured on the colours the browser computed, with every
 * translucent background up the tree composited, as the audit for #180 did.
 */
import { expect, test, type BrowserContext, type Locator, type Page, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const RECIPE = {
  id: 1,
  name: 'American IPA',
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
  hops: [{ id: 1, recipe_id: 1, name: 'Cascade', alpha: 5.5, form: 'Pellet', type: 'Aroma', amount: 30, use: 'Boil', time: 60 }],
  miscs: [{ id: 1, recipe_id: 1, name: 'Whirlfloc', type: 'Fining', use: 'Boil', amount: 1, time: 15 }],
  yeasts: [{ id: 1, recipe_id: 1, name: 'SafAle US-05', type: 'Ale', form: 'Dry', amount: 11, laboratory: 'Fermentis', attenuation: 78 }],
}

const batch = (id: number, status: string) => ({
  id,
  batch_name: `Test batch ${id}`,
  batch_number: id,
  batch_size: 20,
  status,
  recipe_id: 1,
  brew_date: '2026-12-01T12:00:00Z',
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
})
const STATUSES = ['planning', 'brewing', 'fermenting', 'conditioning', 'packaging', 'complete', 'archived']
const BATCHES = STATUSES.map((status, i) => batch(i + 1, status))

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const darkWithData = async (context: BrowserContext, baseURL: string) => {
  // useDarkMode (composables/useDarkMode.ts) keeps the choice under this key;
  // 'auto' would follow colorScheme as well, this makes the test independent
  // of that.
  await context.addInitScript(() => localStorage.setItem('vueuse-color-scheme', 'dark'))
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route(/\/api\/recipes\/1(\?.*)?$/, (route) => fulfill(route, RECIPE))
  await context.route(/\/api\/batches(\?.*)?$/, (route) => fulfill(route, BATCHES))
}

const settle = async (page: Page) => {
  await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch((): undefined => undefined)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  })
}

/**
 * In the page: the colour of the element's text and of what is behind it,
 * every translucent background up the tree composited, and their contrast.
 */
const contrastOf = (locator: Locator) =>
  locator.evaluate((element) => {
    type Rgba = { r: number; g: number; b: number; a: number }
    const parse = (value: string): Rgba => {
      const [r, g, b, a = 1] = (value.match(/[\d.]+/g) ?? []).map(Number)
      return { r, g, b, a }
    }
    const over = (top: Rgba, below: Rgba): Rgba => ({
      r: top.r * top.a + below.r * (1 - top.a),
      g: top.g * top.a + below.g * (1 - top.a),
      b: top.b * top.a + below.b * (1 - top.a),
      a: 1,
    })
    const background = (el: Element | null): Rgba => {
      if (!el) return { r: 255, g: 255, b: 255, a: 1 }
      const own = parse(getComputedStyle(el).backgroundColor)
      const below = background(el.parentElement)
      return own.a > 0 ? over(own, below) : below
    }
    const luminance = ({ r, g, b }: Rgba) => {
      const f = (v: number) => {
        const c = v / 255
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
      }
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    }
    const bg = background(element)
    const fg = over(parse(getComputedStyle(element).color), bg)
    const [hi, lo] = [luminance(fg), luminance(bg)].sort((x, y) => y - x)
    return { ratio: (hi + 0.05) / (lo + 0.05), background: luminance(bg) }
  })

test.describe('dark mode on a phone', () => {
  test.use({ viewport: { width: 375, height: 667 }, hasTouch: true, isMobile: true, colorScheme: 'dark' })

  test('a recipe has no pale badges', async ({ context, page, baseURL }) => {
    await darkWithData(context, baseURL as string)
    await page.goto('/recipes/1', { waitUntil: 'domcontentloaded' })
    await expect(page.getByText('SafAle US-05').first()).toBeVisible()
    await settle(page)
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(true)

    for (const label of ['Pellet', 'Aroma', 'Ale', 'Dry', 'Fining']) {
      const badge = page.getByText(label, { exact: true }).first()
      await expect(badge).toBeVisible()
      const { ratio, background } = await contrastOf(badge)
      expect(background, `the "${label}" badge is a light pill on a dark page`).toBeLessThan(0.2)
      expect(ratio, `"${label}" contrast`).toBeGreaterThanOrEqual(4.5)
    }

  })

  test('every batch status label reads at 4.5:1', async ({ context, page, baseURL }) => {
    await darkWithData(context, baseURL as string)
    await page.goto('/batches', { waitUntil: 'domcontentloaded' })
    await expect(page.getByText('Test batch 1').first()).toBeVisible()
    await settle(page)

    const failing: string[] = []
    for (const status of STATUSES) {
      const badge = page.getByText(status, { exact: true }).first()
      await expect(badge).toBeVisible()
      const { ratio } = await contrastOf(badge)
      if (ratio < 4.5) failing.push(`${status} ${ratio.toFixed(2)}:1`)
    }
    expect(failing).toEqual([])
  })
})

/**
 * `/login` follows the stored choice (#694). It has no layout, and the only
 * `useDark()` used to live in the sidebar, so it was always light. The system
 * setting is light here, so only the stored choice can make it dark.
 */
test.describe('dark mode on the sign-in page', () => {
  test.use({ viewport: { width: 1280, height: 800 }, colorScheme: 'light', serviceWorkers: 'block' })

  const preferDark = (context: BrowserContext) =>
    context.addInitScript(() => localStorage.setItem('vueuse-color-scheme', 'dark'))

  test('is dark from the first paint, before the app has loaded', async ({ context, page }) => {
    await preferDark(context)
    // No app JavaScript at all: what is on screen is the HTML shell, which is
    // what a user sees first. It must already be dark.
    await context.route(/\/_nuxt\/.*\.js(\?.*)?$/, (route) => route.abort())
    await page.goto('/login', { waitUntil: 'domcontentloaded' })
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(true)
    const bodyLuminance = await contrastOf(page.locator('body'))
    expect(bodyLuminance.background, 'the shell paints a dark page').toBeLessThan(0.05)
  })

  test('renders the form dark, with a readable Sign in button', async ({ context, page, baseURL }) => {
    await preferDark(context)
    await stubNetwork(context, baseURL as string)
    await page.goto('/login', { waitUntil: 'domcontentloaded' })
    const signIn = page.getByRole('button', { name: 'Sign in' })
    await expect(signIn).toBeVisible()
    await settle(page)
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(true)

    const form = await contrastOf(page.getByText('Sign in to continue'))
    expect(form.background, 'the sign-in card is dark').toBeLessThan(0.05)
    expect(form.ratio).toBeGreaterThanOrEqual(4.5)

    const { ratio } = await contrastOf(signIn)
    expect(ratio, 'Sign in label on the theme blue').toBeGreaterThanOrEqual(4.5)
  })

  test('stays light when the choice is light', async ({ context, page, baseURL }) => {
    await context.addInitScript(() => localStorage.setItem('vueuse-color-scheme', 'light'))
    await stubNetwork(context, baseURL as string)
    await page.goto('/login', { waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
    await settle(page)
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(false)
  })
})
