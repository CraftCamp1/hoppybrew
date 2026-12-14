/**
 * The pages added on 11-13 Dec (#688, #696, #703) on a phone (#180).
 *
 * At 390px, on the route sweep's stubs plus a few rows of made-up data:
 *
 *   - the order list shows what each order cost (the total was `hidden` below
 *     `sm`), and the white status labels reach WCAG AA (4.5:1);
 *   - a product with a long name keeps its match-status badge on the screen;
 *   - the Spending page's per-supplier rows keep the country and the order
 *     count in view when the supplier's name is long (`truncate` cut both),
 *     and the count does not break between the number and "order".
 */
import { expect, test, type BrowserContext, type Locator, type Page, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const row = (id: number, ref: string, status: string, cost: string, supplier: string) => ({
  id,
  product_id: null,
  stock_item_id: null,
  custom_name: `Test item ${id}`,
  category: 'hop',
  quantity: 2,
  unit: 'pcs',
  priority: 'normal',
  status,
  order_reference: ref,
  order_cost: cost,
  vat_rate: '0.2',
  currency: 'EUR',
  ordered_from_supplier_id: id,
  supplier_name: supplier,
  ordered_at: '2026-12-01T12:00:00Z',
  shipped_at: status === 'ordered' ? null : '2026-12-02T12:00:00Z',
  received_at: status === 'received' ? '2026-12-04T12:00:00Z' : null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
})
const ROWS = [
  row(1, 'T-ORD-0001', 'ordered', '19.80', 'Test Brauerei Versand'),
  row(2, 'T-ORD-0002', 'shipped', '12.40', 'Test Lúpulo e Malte Lda'),
  row(3, 'T-ORD-0003', 'received', '46.90', 'Test Sörfőző Webáruház Kft.'),
]

const PRODUCT = {
  id: 6,
  name: 'Pale Ale maláta 1 kg (őrölt, vákuumcsomagolt)',
  product_url: 'https://p.hoppybrew-test.com/6',
  category: 'malt',
  price: '890.00',
  currency: 'HUF',
  package_size: '1 kg',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  supplier_id: null,
  first_seen_at: '2026-12-01T12:00:00Z',
  last_seen_at: '2026-12-01T12:00:00Z',
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
}

const money = (gross: number) => ({ gross, ex_vat: +(gross / 1.27).toFixed(2), vat: +(gross - gross / 1.27).toFixed(2) })
const SPENDING = {
  currency: 'EUR',
  all_time: { ...money(68.2), orders: 2, lines: 6 },
  pending: { ...money(0), orders: 0, lines: 0 },
  uncosted_lines: 0,
  first_ordered_at: '2026-10-03T00:00:00+00:00',
  last_ordered_at: '2026-11-28T00:00:00+00:00',
  by_year: [{ key: '2026', label: '2026', ...money(68.2), orders: 2, lines: 6 }],
  by_supplier: [
    { key: '4', supplier_id: 4, label: 'Test Sörfőző Webáruház Kft.', country: 'HU', ...money(46.9), orders: 1, lines: 4 },
    { key: '1', supplier_id: 1, label: 'Test Brauerei Versand', country: 'DE', ...money(21.3), orders: 1, lines: 2 },
  ],
  by_country: [],
  by_group: [{ key: 'ingredients', label: 'Ingredients', ...money(68.2), orders: 2, lines: 6 }],
  by_category: [],
}

const withData = async (context: BrowserContext, baseURL: string) => {
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route(/\/api\/inventory\/wanted(\?.*)?$/, (route) => {
    const received = new URL(route.request().url()).searchParams.get('status') === 'received'
    return fulfill(route, ROWS.filter((r) => (r.status === 'received') === received))
  })
  await context.route(/\/api\/supplier-products\/6(\?.*)?$/, (route) => fulfill(route, PRODUCT))
  await context.route(/\/api\/inventory\/spending(\?.*)?$/, (route) => fulfill(route, SPENDING))
}

const settle = async (page: Page) => {
  await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch(() => undefined)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  })
}

/** WCAG contrast of the element's text on what is behind it (translucent layers composited). */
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
    return (hi + 0.05) / (lo + 0.05)
  })

/** Whether an ancestor that hides its overflow cuts part of the element off. */
const isClipped = (locator: Locator) =>
  locator.evaluate((element) => {
    const box = element.getBoundingClientRect()
    for (let a = element.parentElement; a; a = a.parentElement) {
      const cs = getComputedStyle(a)
      if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue
      const clip = a.getBoundingClientRect()
      if (box.left < clip.left - 1 || box.right > clip.right + 1) return true
    }
    return box.right > window.innerWidth + 1
  })

test.describe('new pages on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('the order list shows each total, and its status labels read at 4.5:1', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/inventory/orders', { waitUntil: 'domcontentloaded' })
    await expect(page.getByText('T-ORD-0001').first()).toBeVisible()
    await settle(page)

    for (const ref of ['T-ORD-0001', 'T-ORD-0002', 'T-ORD-0003']) {
      const card = page.getByTestId('order-card').filter({ hasText: ref }).first()
      await expect(card.getByText(/€/).first(), `${ref} shows what it cost`).toBeVisible()
    }
    const failing: string[] = []
    for (const label of ['Ordered', 'Shipped', 'Received']) {
      const badge = page.getByTestId('order-card').getByText(label, { exact: true }).first()
      await expect(badge).toBeVisible()
      const ratio = await contrastOf(badge)
      if (ratio < 4.5) failing.push(`${label} ${ratio.toFixed(2)}:1`)
    }
    expect(failing).toEqual([])
  })

  test('a long product name keeps its match badge on the screen', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/products/6', { waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: /Pale Ale/ })).toBeVisible()
    await settle(page)

    const badge = page.getByText('Pending', { exact: true }).first()
    await expect(badge).toBeVisible()
    expect(await isClipped(badge), 'the match badge runs off the card').toBe(false)
    expect(await isClipped(page.getByRole('heading', { name: /Pale Ale/ })), 'the name runs off the card').toBe(false)
  })

  test('Spending keeps a long supplier name\'s country and order count in view', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/inventory/spending', { waitUntil: 'domcontentloaded' })
    const supplierRow = page.locator('[data-test="supplier-4"]')
    await expect(supplierRow).toBeVisible()
    await settle(page)

    for (const text of ['HU', '1 order']) {
      const el = supplierRow.getByText(text, { exact: true })
      await expect(el).toBeVisible()
      expect(await isClipped(el), `"${text}" is cut off`).toBe(false)
    }
    // "1 order" stays on one line (a 12px line is 16px high), not "1" / "order".
    const count = await supplierRow.getByText('1 order', { exact: true }).boundingBox()
    expect(count?.height ?? 0).toBeLessThan(24)
  })
})
