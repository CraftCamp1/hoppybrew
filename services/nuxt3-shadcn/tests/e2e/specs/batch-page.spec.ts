import type { Page, Response } from '@playwright/test'
import {
  createBatch,
  createRecipe,
  expect,
  test,
  unique,
} from '../fixtures/test'
import { SESSION_COOKIE } from '../fixtures/session'

/**
 * The batch page keeps itself on screen while it saves (#636, #628, #637).
 *
 * Every save used to set the `loading` flag all batch calls share, and the
 * page swapped everything for a spinner while it was set: the planning card
 * lost what was being typed, and Edit Batch Details was unmounted in the
 * middle of closing, which left `pointer-events: none` on <body> -- nothing
 * on the page could be clicked until a reload.
 */

// The PWA's service worker answers API GETs itself; a route stubbed here
// must reach the page.
test.use({ serviceWorkers: 'block' })

const onApi = (pathname: string, method: string) => (response: Response) =>
  response.request().method() === method &&
  new URL(response.url()).pathname === pathname

const openBatch = async (page: Page, batchId: number) => {
  const history = page.waitForResponse(onApi(`/api/batches/${batchId}/workflow`, 'GET'))
  await page.goto(`/batches/${batchId}`)
  await history
}

/**
 * Counts, from now on, every time the page is swapped for its spinner or its
 * "Error Loading Batch" card, however briefly.
 */
const countSwaps = (page: Page) =>
  page.evaluate(() => {
    const w = window as unknown as { __swaps: number }
    w.__swaps = 0
    new MutationObserver((records) => {
      for (const record of records) {
        for (const node of Array.from(record.addedNodes)) {
          const text = node.textContent ?? ''
          if (text.includes('Loading batch details') || text.includes('Error Loading Batch')) w.__swaps++
        }
      }
    }).observe(document.body, { childList: true, subtree: true })
  })
const swaps = (page: Page) =>
  page.evaluate(() => (window as unknown as { __swaps: number }).__swaps)

const maltBox = (page: Page) => page.getByLabel('Maris Otter amount in kg')

test.describe('the batch page while it saves', () => {
  test('Edit Batch Details: Save closes the dialog and the page stays usable (#636)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    await openBatch(page, batch.id)
    await countSwaps(page)

    await page.getByRole('button', { name: 'Batch actions' }).click()
    await page.getByRole('menuitem', { name: 'Edit Batch Details' }).click()
    const dialog = page.getByRole('dialog', { name: 'Edit Batch' })
    await expect(dialog).toBeVisible()
    await dialog.locator('input').nth(1).fill('Dialog Brewer')
    const saved = page.waitForResponse(onApi(`/api/batches/${batch.id}`, 'PUT'))
    await dialog.getByRole('button', { name: 'Save' }).click()
    await saved

    await expect(dialog).toBeHidden()
    await expect
      .poll(() => page.evaluate(() => getComputedStyle(document.body).pointerEvents))
      .not.toBe('none')
    // The data is refreshed in place, and the page still takes clicks.
    await expect(page.locator('#brewer')).toHaveValue('Dialog Brewer')
    await page.getByRole('button', { name: 'Batch actions' }).click()
    await expect(page.getByRole('menuitem', { name: 'Edit Batch Details' })).toBeVisible()
    expect(await swaps(page)).toBe(0)
  })

  test('a new size in Edit Batch Details scales the amounts (#628)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    await openBatch(page, batch.id)
    await expect(maltBox(page)).toHaveValue('4.5')

    await page.getByRole('button', { name: 'Batch actions' }).click()
    await page.getByRole('menuitem', { name: 'Edit Batch Details' }).click()
    const dialog = page.getByRole('dialog', { name: 'Edit Batch' })
    await dialog.locator('input[type="number"]').fill('25')
    const scaled = page.waitForResponse(onApi(`/api/batches/${batch.id}/scale`, 'POST'))
    await dialog.getByRole('button', { name: 'Save' }).click()
    expect((await scaled).ok()).toBe(true)
    await expect(dialog).toBeHidden()

    // 4.5 kg at 20 L is 5.63 kg at 25 L -- on screen and after a reload.
    await expect(maltBox(page)).toHaveValue('5.63')
    await openBatch(page, batch.id)
    await expect(maltBox(page)).toHaveValue('5.63')
    await expect(page.getByTestId('target-batch-size')).toHaveValue('25')
  })

  test('a batch made at another size than its recipe gets scaled amounts (#628)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id, { batch_size: 30 })
    await openBatch(page, batch.id)
    // 4.5 kg at the recipe's 20 L is 6.75 kg at 30 L.
    await expect(maltBox(page)).toHaveValue('6.75')

    // The New Batch form starts at the recipe's size rather than 0.
    await page.goto('/batches/newBatch')
    // The recipe is the shared Select (#643): open it and pick the option.
    await page.getByRole('combobox', { name: 'Recipe' }).click()
    await page.getByRole('option', { name: recipe.name, exact: true }).click()
    await expect(page.getByLabel('Batch Size (L)')).toHaveValue('20')
  })

  test('a planning-card save keeps the card, and the next box, as they are (#628)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    await openBatch(page, batch.id)
    await countSwaps(page)

    // Slow the save down so the typing happens while it is in flight.
    await page.route(`**/api/batches/${batch.id}`, async (route) => {
      if (route.request().method() === 'PUT') await new Promise((resolve) => setTimeout(resolve, 800))
      await route.continue()
    })
    // Marks the box, to tell it from a new one if the card is mounted again.
    await page.locator('#brewer').evaluate((el) => el.setAttribute('data-e2e-mark', 'kept'))
    const name = unique('Renamed')
    await page.locator('#batch_name').fill(name)
    const saved = page.waitForResponse(onApi(`/api/batches/${batch.id}`, 'PUT'))
    await page.locator('#brewer').click()
    await page.locator('#brewer').press('Control+a')
    await page.keyboard.type('Half typ')
    await saved

    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
    const brewer = page.locator('#brewer[data-e2e-mark="kept"]')
    await expect(brewer).toHaveValue('Half typ')
    await expect(brewer).toBeFocused()
    expect(await swaps(page)).toBe(0)
  })

  test('a refused save is a toast over the batch, not the error page (#628)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    await openBatch(page, batch.id)

    await page.route(`**/api/batches/${batch.id}`, (route) =>
      route.request().method() === 'PUT'
        ? route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ detail: 'Refused by the test' }) })
        : route.continue()
    )
    await countSwaps(page)
    await page.locator('#batch_name').fill(unique('Refused'))
    await page.locator('#brewer').click()

    await expect(page.getByText('Refused by the test').first()).toBeVisible()
    await expect(page.getByText('Error Loading Batch')).toHaveCount(0)
    expect(await swaps(page)).toBe(0)
    await expect(page.getByRole('button', { name: 'Batch actions' })).toBeVisible()
  })

  test('the malt card saves the amount on order (#628)', async ({ page, api }) => {
    const recipe = await createRecipe(api, {
      fermentables: [{ name: unique('Order Malt'), type: 'Grain', amount: 4.5, yield_: 81, color: 5 }],
    })
    const malt = (recipe as unknown as { fermentables?: { name: string }[] }).fermentables?.[0]?.name
    const batch = await createBatch(api, recipe.id)
    await openBatch(page, batch.id)

    await page.getByTitle('Missing — click to mark as ordered').first().click()
    const box = page.getByLabel(`${malt} on order, in kg`)
    await expect(box).toHaveValue('4.5')
    const saved = page.waitForResponse((r) => r.request().method() === 'PUT' && /\/api\/inventory\/wanted\/\d+$/.test(new URL(r.url()).pathname))
    await box.fill('6')
    await box.press('Tab')
    expect((await saved).ok()).toBe(true)

    await openBatch(page, batch.id)
    await expect(page.getByLabel(`${malt} on order, in kg`)).toHaveValue('6')
  })

  test('"Schedule" in the header menu shows the Brew Schedule (#637)', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id, { status: 'fermenting' })
    await openBatch(page, batch.id)
    await expect(page.getByText('Editing an in-progress batch')).toHaveCount(0)

    await page.getByRole('button', { name: 'Batch actions' }).click()
    await page.getByRole('menuitem', { name: 'Schedule' }).click()

    await expect(page.getByText('Editing an in-progress batch')).toBeVisible()
    await expect(page.locator('#batch-brew-schedule')).toBeInViewport()
  })
})

test.describe('the planning card for a viewer (#628)', () => {
  test('offers nothing a viewer cannot do', async ({ browser, api, baseURL }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    const username = unique('viewer').replace(/[^a-z0-9]/gi, '').toLowerCase()
    const password = 'viewer-password-123'
    const registered = await api.post('/api/auth/register', {
      data: { username, email: `${username}@example.com`, password, role: 'viewer', is_active: true },
    })
    expect(registered.ok()).toBe(true)
    const login = await api.post('/api/auth/token', { form: { username, password } })
    const { access_token: token } = await login.json()

    const context = await browser.newContext({ baseURL, serviceWorkers: 'block' })
    // The session is a cookie since #614; the API's token is the same JWT.
    await context.addCookies([{ name: SESSION_COOKIE, value: token, url: baseURL! }])
    const page = await context.newPage()
    await openBatch(page, batch.id)
    await expect(maltBox(page)).toBeDisabled()

    await expect(page.getByRole('button', { name: 'Start Brew Day' })).toHaveCount(0)
    await expect(page.locator('button[title*="shopping list"]')).toHaveCount(0)
    await expect(page.getByRole('button', { name: /Seed Defaults|Add defaults/ })).toHaveCount(0)
    await expect(page.getByPlaceholder('Add a task… (Enter to save)')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Maris Otter', exact: true })).toBeDisabled()
    await expect(page.getByRole('button', { name: /Select Equipment|Change Equipment/ })).toHaveCount(0)
    await expect(page.getByTestId('batch-notes')).toHaveAttribute('readonly', '')
    await context.close()
  })
})
