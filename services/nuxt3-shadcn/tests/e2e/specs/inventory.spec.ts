/**
 * Manage Inventory and the stock count, against the real backend.
 *
 * Deliberately small. Inventory is one page over the stock ledger now; the
 * per-ingredient pages the old inventory spec drove (/inventory/hops and its
 * siblings, over /hops, /fermentables, /yeasts) only redirect into it.
 */
import { expect, test, unique } from '../fixtures/test'

test.describe('Inventory', () => {
  test('an old per-ingredient address opens Manage Inventory', async ({ page }) => {
    await page.goto('/inventory/hops')

    await expect(page).toHaveURL(/\/inventory\/manage\?category=hop$/)
    await expect(page.getByRole('heading', { name: 'Inventory Management', exact: true })).toBeVisible()
  })

  test('a custom item is added and found in the item list', async ({ page }) => {
    const name = unique('E2E Crystal 60')

    await page.goto('/inventory/manage')
    await page.getByRole('button', { name: 'Add Inventory Item' }).first().click()

    const dialog = page.getByRole('dialog', { name: 'Add Inventory Item' })
    await dialog.getByRole('tab', { name: 'Custom Item' }).click()
    await expect(dialog.getByRole('button', { name: 'Create Item' })).toBeDisabled()
    await dialog.getByPlaceholder('e.g., Cascade Hops').fill(name)
    await dialog.getByRole('button', { name: 'Create Item' }).click()
    await expect(dialog).toHaveCount(0)

    await page.getByRole('tab', { name: 'Items' }).click()
    await page.getByPlaceholder('Search items...').fill(name)
    await expect(page.getByText(name)).toBeVisible()
  })

  test('"Low inventory only" keeps the items at or under their reorder point', async ({ page, api }) => {
    const prefix = unique('E2E Shelf')
    for (const [suffix, reorder_point] of [
      ['low', 100],
      ['fine', null],
    ] as const) {
      const response = await api.post('/api/inventory/items', {
        data: { name: `${prefix} ${suffix}`, category: 'misc', default_unit: 'g', reorder_point },
      })
      expect(response.ok(), await response.text()).toBeTruthy()
    }
    const listed = (lowOnly: boolean) =>
      page.waitForResponse((response) => {
        const url = new URL(response.url())
        return url.pathname === '/api/inventory/items' && url.searchParams.get('search') === prefix && (url.searchParams.get('low_stock_only') === 'true') === lowOnly
      })

    await page.goto('/inventory/manage')
    await page.getByRole('tab', { name: 'Items' }).click()
    const searched = listed(false)
    await page.getByPlaceholder('Search items...').fill(prefix)
    await searched
    await expect(page.getByText(`${prefix} low`)).toBeVisible()
    await expect(page.getByText(`${prefix} fine`)).toBeVisible()

    const filtered = listed(true)
    // The box has no accessible name (its label's `for` does not reach the
    // checkbox button), so it is found beside its label text.
    await page.getByRole('checkbox', { name: 'Low inventory only' }).click()
    await filtered
    await expect(page.getByText(`${prefix} low`)).toBeVisible()
    await expect(page.getByText(`${prefix} fine`)).toHaveCount(0)
  })

  test('a stock count sets what is on the shelf', async ({ page, api }) => {
    const name = unique('E2E Counted Hop')
    const response = await api.post('/api/inventory/items', {
      data: { name, category: 'hop', default_unit: 'g' },
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    const item = (await response.json()) as { id: number }

    await page.goto('/inventory/manage')
    await page.getByRole('button', { name: 'Count stock' }).click()
    await expect(page).toHaveURL(/\/inventory\/count$/)
    await expect(page.getByRole('heading', { name: 'Count stock', exact: true })).toBeVisible()

    // Only the rows typed into are saved, so the other specs' items in the
    // same database do not matter.
    await page.getByLabel('Search items').fill(name)
    await page.getByLabel(`Counted g of ${name}`).fill('125')
    await expect(page.getByTestId(`count-row-${item.id}`)).toHaveAttribute('data-status', 'up')

    await page.getByRole('button', { name: 'Review and save' }).click()
    await expect(page.getByTestId(`review-row-${item.id}`)).toContainText('0 → 125 g')
    await page.getByRole('button', { name: 'Save count' }).click()

    await expect(page.getByRole('heading', { name: 'Stock count saved', exact: true })).toBeVisible()
    await expect(page.getByTestId(`done-row-${item.id}`)).toContainText('+125 g')

    const saved = await api.get(`/api/inventory/items/${item.id}`)
    expect(((await saved.json()) as { current_stock: number }).current_stock).toBe(125)
  })
})
