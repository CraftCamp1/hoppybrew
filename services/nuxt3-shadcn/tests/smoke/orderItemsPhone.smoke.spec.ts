/**
 * The order page's items on a phone (#770).
 *
 * At 390 px the items table had five columns and was wider than the screen,
 * so the Action column (Receive, Mark received) could only be reached by
 * scrolling sideways. Each row now fits: the item on its own line, then its
 * quantity, cost, status and actions.
 */
import { expect, test, type Locator, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const REF = 'T-ORD-0770'
const row = (id: number, name: string, status: string, category: string, cost: string) => ({
  id,
  product_id: null,
  stock_item_id: null,
  custom_name: name,
  category,
  quantity: 25,
  unit: 'kg',
  priority: 'normal',
  status,
  order_reference: REF,
  order_cost: cost,
  vat_rate: '0.2',
  currency: 'EUR',
  ordered_from_supplier_id: 1,
  supplier_name: 'Test Malt Shop',
  ordered_at: '2026-12-01T12:00:00Z',
  shipped_at: status === 'ordered' ? null : '2026-12-02T12:00:00Z',
  received_at: null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
})
const ROWS = [
  row(1, 'Test Pilsner Malt, crushed, vacuum packed', 'shipped', 'fermentable', '1234.56'),
  row(2, 'Test Munich Malt', 'ordered', 'fermentable', '40.00'),
  row(3, 'Shipping', 'shipped', 'shipping', '9.90'),
]

/** Whether the element runs past the screen or an ancestor that clips it. */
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

test.describe('order items on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('each row fits the screen, actions included', async ({ context, page, baseURL }) => {
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    await context.route(/\/api\/inventory\/wanted(\?.*)?$/, (route) => {
      const status = new URL(route.request().url()).searchParams.get('status')
      return fulfill(route, status ? [] : ROWS)
    })
    await page.goto(`/inventory/orders/${REF}?supplier=1`, { waitUntil: 'domcontentloaded' })
    const table = page.locator('table').filter({ hasText: 'Test Munich Malt' })
    await expect(table.getByText('Test Munich Malt')).toBeVisible()
    await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch(() => undefined)

    // The table's scroll box does not scroll sideways.
    const overflow = await table.evaluate((el) => {
      const box = el.parentElement as HTMLElement
      return box.scrollWidth - box.clientWidth
    })
    expect(overflow, 'the items table is wider than its box').toBeLessThanOrEqual(1)

    for (const name of ['Receive', 'Mark received']) {
      const button = table.getByRole('button', { name, exact: true })
      await expect(button).toBeVisible()
      expect(await isClipped(button), `"${name}" is off the screen`).toBe(false)
    }
    for (const text of ['Test Pilsner Malt, crushed, vacuum packed', 'Shipped']) {
      const el = table.getByText(text, { exact: true }).first()
      await expect(el).toBeVisible()
      expect(await isClipped(el), `"${text}" is off the screen`).toBe(false)
    }
  })
})
