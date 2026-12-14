/**
 * Importing recipes from a BeerXML file, against the real backend.
 */
import { expect, test, unique } from '../fixtures/test'
import {
  beerXmlFile,
  beerXmlFileWithoutNotes,
    notBeerXmlFile,
} from '../fixtures/beerxml'

const SEARCH = 'Search by name, style, brewer...'

test.describe('BeerXML import', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/ImportXML')
    await expect(page.getByText('No recipe found.')).toBeVisible()
  })

  test('a recipe ticked in the file is imported with its ingredients', async ({
    page,
  }) => {
    const name = unique('E2E Imported Pale')

    await page
      .locator('input[type="file"]')
      .setInputFiles(
        beerXmlFile({ name, hop: 'Amarillo', fermentable: 'Golden Promise' })
      )
    await page.getByRole('checkbox', { name }).check()
    await page.getByRole('button', { name: 'Import' }).click()

    await expect(page.getByText('Imported 1 recipe.')).toBeVisible()

    await page.getByRole('link', { name: 'Go to recipes' }).click()
    await expect(page).toHaveURL(/\/recipes$/)
    await page.getByPlaceholder(SEARCH).fill(name)
    await page.getByRole('link', { name }).click()

    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
    await expect(page.getByText('Golden Promise')).toBeVisible()
    await expect(page.getByText('Amarillo')).toBeVisible()
    await expect(page.getByText('US-05')).toBeVisible()
  })

  test('only the ticked recipe of a two-recipe file is imported', async ({
    page,
    api,
  }) => {
    const wanted = unique('E2E Wanted Import')
    const unwanted = unique('E2E Unwanted Import')

    await page
      .locator('input[type="file"]')
      .setInputFiles(beerXmlFile({ name: wanted }, { name: unwanted }))
    await expect(page.getByRole('checkbox', { name: unwanted })).toBeVisible()
    await page.getByRole('checkbox', { name: wanted }).check()
    await page.getByRole('button', { name: 'Import' }).click()

    await expect(page.getByText('Imported 1 recipe.')).toBeVisible()

    const names = (
      (await (await api.get('/api/recipes')).json()) as Array<{ name: string }>
    ).map((recipe) => recipe.name)
    expect(names).toContain(wanted)
    expect(names).not.toContain(unwanted)
  })

  test('Import with nothing ticked asks for a recipe and imports nothing', async ({
    page,
    api,
  }) => {
    const name = unique('E2E Unticked Import')

    await page
      .locator('input[type="file"]')
      .setInputFiles(beerXmlFile({ name }))
    await expect(page.getByRole('checkbox', { name })).toBeVisible()
    await page.getByRole('button', { name: 'Import' }).click()

    await expect(
      page.getByText('Tick at least one recipe to import.')
    ).toBeVisible()
    const names = (
      (await (await api.get('/api/recipes')).json()) as Array<{ name: string }>
    ).map((recipe) => recipe.name)
    expect(names).not.toContain(name)
  })

  test('a file with no recipe in it offers nothing to import', async ({
    page,
  }) => {
    await page.locator('input[type="file"]').setInputFiles(notBeerXmlFile())

    await expect(page.getByText('No recipe found.')).toBeVisible()
    await expect(page.getByRole('checkbox')).toHaveCount(0)
    await page.getByRole('button', { name: 'Import' }).click()
    await expect(
      page.getByText('Tick at least one recipe to import.')
    ).toBeVisible()
  })

test('a recipe whose fermentable has no NOTES is still listed', async ({
    page,
  }) => {
    const name = unique('E2E No Notes Import')

    await page
      .locator('input[type="file"]')
      .setInputFiles(beerXmlFileWithoutNotes(name))

    await expect(page.getByRole('checkbox', { name })).toBeVisible()
  })
})
