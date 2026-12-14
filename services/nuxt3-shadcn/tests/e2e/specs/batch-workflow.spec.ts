/**
 * A batch against the real backend: created from a recipe, taken through brew
 * day into fermentation, and found again in the list.
 */
import type { Page, Response } from '@playwright/test'
import {
  createBatch,
  createRecipe,
  expect,
  test,
  unique,
} from '../fixtures/test'

/** The phase the batch is in, as the progress strip under the header says it. */
const currentPhase = (page: Page) =>
  page.getByText('Current:').locator('..').locator('strong')

const onApi = (pathname: string, method: string) => (response: Response) =>
  response.request().method() === method &&
  new URL(response.url()).pathname === pathname

/**
 * Resolves when the brew day page has saved its state. The page saves on a
 * 600 ms debounce, so "the box shows it" does not mean "the server has it".
 */
const brewDaySaved = (page: Page, batchId: number) =>
  page.waitForResponse(
    (response) =>
      onApi(`/api/batches/${batchId}`, 'PUT')(response) && response.ok()
  )

/**
 * Open (or reload) a batch page and wait until it has stopped rebuilding
 * itself.
 *
 * The page draws the batch, then asks for its workflow history, and that
 * request flips the `loading` flag every batch call shares
 * (composables/useBatches.ts) -- so the whole page is taken down and drawn a
 * second time a moment after it first appears. A dialog or menu opened in that
 * moment is destroyed with the first drawing. The history response is the last
 * thing that causes it, so that is what this waits for.
 */
const openBatch = async (page: Page, batchId: number, reload = false) => {
  const settled = page.waitForResponse(
    onApi(`/api/batches/${batchId}/workflow`, 'GET')
  )
  await (reload ? page.reload() : page.goto(`/batches/${batchId}`))
  await settled
}

test.describe('Batch workflow', () => {
  test('a batch is created from a recipe in the New Batch form', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const batchName = unique('E2E Form Batch')

    await page.goto('/batches')
    await page.getByRole('button', { name: 'New Batch' }).click()
    await expect(page).toHaveURL(/\/batches\/newBatch$/)

    // The recipe is the shared Select (#643): open it and pick the option.
    await page.getByRole('combobox', { name: 'Recipe' }).click()
    await page.getByRole('option', { name: recipe.name, exact: true }).click()
    await page.getByLabel('Batch Name').fill(batchName)
    await page.getByLabel('Batch Number').fill('7')
    await page.getByLabel('Batch Size (L)').fill('21')
    await page.getByLabel('Brewer').fill('E2E Brewer')
    await page.getByRole('button', { name: 'Create Batch' }).click()

    // It opens the new batch, in planning, tied to the recipe it came from.
    await expect(page).toHaveURL(/\/batches\/\d+$/)
    await expect(
      page.getByRole('heading', { name: batchName, level: 1 })
    ).toBeVisible()
    await expect(currentPhase(page)).toHaveText('Planning')
    await expect(
      page.getByText(`${recipe.name} • Batch #7 • 21L`)
    ).toBeVisible()
  })

  test('Start Batch on a recipe opens a new batch in planning', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)

    await page.goto(`/recipes/${recipe.id}`)
    await page.getByRole('button', { name: 'Recipe actions' }).click()
    await page.getByRole('menuitem', { name: 'Start Batch' }).click()

    await expect(page).toHaveURL(/\/batches\/\d+$/)
    await expect(
      page.getByRole('heading', { name: `${recipe.name} - Batch 1`, level: 1 })
    ).toBeVisible()
    await expect(currentPhase(page)).toHaveText('Planning')
    // The recipe's ingredients came with it.
    await expect(
      page.getByRole('button', { name: 'Maris Otter', exact: true })
    ).toBeVisible()
    await expect(
      page.getByRole('button', { name: 'East Kent Goldings', exact: true })
    ).toBeVisible()
  })

  test('a batch moves from planning to brew day to fermentation, and stays there', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)

    await openBatch(page, batch.id)
    await expect(currentPhase(page)).toHaveText('Planning')

    await page.getByRole('button', { name: 'Start Brew Day' }).click()
    await expect(currentPhase(page)).toHaveText('Brewing')
    await expect(
      page.getByRole('button', { name: 'Start brew timer' })
    ).toBeVisible()

    await page.getByRole('button', { name: 'Start Fermentation' }).click()
    await expect(currentPhase(page)).toHaveText('Fermentation')
    await expect(
      page.getByRole('tablist', { name: 'Fermentation views' })
    ).toBeVisible()

    // The server holds the phase, not the page.
    await openBatch(page, batch.id, true)
    await expect(currentPhase(page)).toHaveText('Fermentation')
    const stored = await (await api.get(`/api/batches/${batch.id}`)).json()
    expect(stored.status).toBe('fermenting')
  })

  test('brew day keeps a ticked prep task and the whirlpool settings', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id, { status: 'brewing' })
    const grind = page.getByRole('checkbox', { name: /Grind \/ mill the grains/ })
    // The whirlpool boxes have labels that are not tied to them, so each is
    // found as the number box next to its label.
    const whirlpoolBox = (label: string) =>
      page
        .getByText(label, { exact: true })
        .locator('..')
        .getByRole('spinbutton')

    await openBatch(page, batch.id)
    await expect(currentPhase(page)).toHaveText('Brewing')

    let saved = brewDaySaved(page, batch.id)
    await grind.check()
    await saved

    await page.getByRole('button', { name: 'Boil', exact: true }).click()
    await expect(whirlpoolBox('Minutes')).toHaveValue('20')
    saved = brewDaySaved(page, batch.id)
    await whirlpoolBox('Minutes').fill('35')
    await whirlpoolBox('Target °C').fill('78')
    await saved
    // A box that takes what is typed (it used to throw on the first key).
    await expect(whirlpoolBox('Minutes')).toHaveValue('35')

    await openBatch(page, batch.id, true)
    await expect(grind).toBeChecked()
    await page.getByRole('button', { name: 'Boil', exact: true }).click()
    await expect(whirlpoolBox('Minutes')).toHaveValue('35')
    await expect(whirlpoolBox('Target °C')).toHaveValue('78')

    const stored = await (await api.get(`/api/batches/${batch.id}`)).json()
    expect(stored.brew_day_state).toMatchObject({
      init: { grindGrains: true },
      whirlpoolMinutes: 35,
      whirlpoolTargetTemp: 78,
    })
  })

  test('a gravity reading is logged and listed', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id, { status: 'fermenting' })

    await openBatch(page, batch.id)
    await expect(currentPhase(page)).toHaveText('Fermentation')
    await expect(page.getByRole('tab', { name: 'Readings (0)' })).toBeVisible()

    await page.getByRole('button', { name: 'Add reading' }).click()
    const dialog = page.getByRole('dialog', { name: 'Add Reading' })
    // In order: gravity, temperature, pH, pressure.
    await dialog.getByRole('spinbutton').nth(0).fill('1.034')
    await dialog.getByRole('spinbutton').nth(1).fill('19.5')
    await dialog
      .getByPlaceholder('Additional notes about this reading...')
      .fill('Krausen falling')
    await dialog.getByRole('button', { name: 'Save' }).click()
    await expect(dialog).toHaveCount(0)

    await page.getByRole('tab', { name: 'Readings (1)' }).click()
    const row = page.getByRole('row').filter({ hasText: '1.034' })
    await expect(row).toContainText('19.5')
    await expect(row).toContainText('Krausen falling')

    const readings = await (
      await api.get(`/api/batches/${batch.id}/fermentation/readings`)
    ).json()
    expect(readings).toHaveLength(1)
    expect(readings[0]).toMatchObject({ gravity: 1.034, temperature: 19.5 })
  })

  test('the batch list finds a batch by name and opens it', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const wanted = await createBatch(api, recipe.id, {
      batch_name: unique('E2E Findable Batch'),
    })
    const other = await createBatch(api, recipe.id, {
      batch_name: unique('E2E Other Batch'),
      batch_number: 2,
    })

    await page.goto('/batches')
    await expect(
      page.getByRole('heading', { name: other.batch_name })
    ).toBeVisible()

    await page.getByPlaceholder('Search batches...').fill(wanted.batch_name)
    await expect(
      page.getByRole('heading', { name: other.batch_name })
    ).toHaveCount(0)
    await expect(
      page.getByRole('heading', { name: wanted.batch_name })
    ).toBeVisible()

    await page.getByRole('button', { name: 'View Details' }).click()
    await expect(page).toHaveURL(new RegExp(`/batches/${wanted.id}$`))
    await expect(
      page.getByRole('heading', { name: wanted.batch_name, level: 1 })
    ).toBeVisible()
  })

  test('a batch deleted from the list is gone', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id, {
      batch_name: unique('E2E Doomed Batch'),
    })

    await page.goto('/batches')
    await page.getByPlaceholder('Search batches...').fill(batch.batch_name)
    await expect(
      page.getByRole('heading', { name: batch.batch_name })
    ).toBeVisible()

    // The list asks with a browser confirm; say yes to it.
    page.once('dialog', (dialog) => {
      expect(dialog.message()).toContain(batch.batch_name)
      return dialog.accept()
    })
    // The delete button is an icon with no name: it is the one beside
    // "View Details" in the only card the search has left.
    const deleted = page.waitForResponse(
      onApi(`/api/batches/${batch.id}`, 'DELETE')
    )
    await page
      .getByRole('button', { name: 'View Details' })
      .locator('..')
      .getByRole('button')
      .last()
      .click()
    expect((await deleted).ok()).toBe(true)

    await expect(page.getByPlaceholder('Search batches...')).toBeVisible()
    await expect(
      page.getByRole('heading', { name: batch.batch_name })
    ).toHaveCount(0)
    const gone = await api.get(`/api/batches/${batch.id}`)
    expect(gone.status()).toBe(404)
  })

  test('a complete batch is archived after a confirmation', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)
    // Through the phases by the status endpoint; the brew day and fermentation
    // screens on the way are covered above.
    for (const status of [
      'brewing',
      'fermenting',
      'conditioning',
      'packaging',
      'complete',
    ]) {
      // Packaging is the Package form's move: the status route refuses it
      // without a packaging record (#640).
      const moved =
        status === 'packaging'
          ? await api.post(`/api/batches/${batch.id}/package`, {
              data: { packaging_date: '2026-10-21', package_type: 'keg' },
            })
          : await api.put(`/api/batches/${batch.id}/status`, {
              data: { status },
            })
      expect(moved.ok(), `${status}: ${await moved.text()}`).toBeTruthy()
    }

    await openBatch(page, batch.id)
    await page.getByRole('button', { name: 'Archive Batch' }).click()
    const dialog = page.getByRole('alertdialog')
    await expect(dialog).toContainText(batch.batch_name)
    await dialog.getByRole('button', { name: 'Archive batch' }).click()

    await expect(page.getByTestId('archived-note')).toBeVisible()
    const stored = await (await api.get(`/api/batches/${batch.id}`)).json()
    expect(stored.status).toBe('archived')
  })

  test('the timeline lists a batch', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)

    await page.goto('/batches/timeline')

    await expect(
      page.getByRole('heading', { name: 'Batch Timeline', exact: true, level: 1 })
    ).toBeVisible()
    await expect(page.getByText(batch.batch_name).first()).toBeVisible()
  })

test('Delete Batch on the batch page deletes the batch', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)
    const batch = await createBatch(api, recipe.id)

    await openBatch(page, batch.id)
    page.once('dialog', (dialog) => dialog.accept())
    await page.locator('button[aria-haspopup="menu"]').first().click()
    await page.getByRole('menuitem', { name: 'Delete Batch' }).click()

    await expect(page).toHaveURL(/\/batches$/)
    const gone = await api.get(`/api/batches/${batch.id}`)
    expect(gone.status()).toBe(404)
  })
})
