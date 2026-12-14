/**
 * The recipe list, over a fixed list of three recipes (fixtures/mockApi.ts).
 *
 * Only `GET /api/recipes` is answered here; the page, the session and every
 * other request are the real app's.
 */
import { expect, test } from '../fixtures/test'
import { mockRecipeList } from '../fixtures/mockApi'
import { recipeFixtures } from '../fixtures/testData'

test.describe('Recipe list', () => {
  test.beforeEach(async ({ page }) => {
    await mockRecipeList(page)
    await page.goto('/recipes')
    await expect(
      page.getByRole('heading', { name: 'Recipe Library', exact: true })
    ).toBeVisible()
  })

  test('lists every recipe with its type and brewer', async ({ page }) => {
    await expect(page.getByText('3 of 3 recipes')).toBeVisible()
    await expect(page.getByRole('button', { name: 'New Recipe' })).toBeVisible()

    for (const recipe of recipeFixtures) {
      const row = page.getByRole('row').filter({ hasText: recipe.name })
      await expect(row.getByRole('link', { name: recipe.name })).toHaveAttribute(
        'href',
        `/recipes/${recipe.id}`
      )
      await expect(row.getByText(`by ${recipe.brewer}`)).toBeVisible()
      await expect(row.getByRole('cell', { name: recipe.type })).toBeVisible()
    }
  })

  test('the search box narrows the list', async ({ page }) => {
    await page.getByPlaceholder('Search by name, style, brewer...').fill('vienna')

    await expect(page.getByText('1 of 3 recipes')).toBeVisible()
    await expect(page.getByRole('link', { name: 'Vienna Lager' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'West Coast IPA' })).toHaveCount(0)
    await expect(page.getByRole('link', { name: 'Midnight Stout' })).toHaveCount(0)

    // It searches the brewer as well as the name.
    await page.getByPlaceholder('Search by name, style, brewer...').fill('morgan')
    await expect(page.getByRole('link', { name: 'Midnight Stout' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Vienna Lager' })).toHaveCount(0)
  })

  test('switches between the table and the cards', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible()

    // The two view buttons carry an icon and no name, so they are found by
    // their place in the pair: left is the table, right is the cards.
    await page.locator('button.rounded-l-none').click()
    await expect(page.getByRole('table')).toHaveCount(0)
    for (const recipe of recipeFixtures) {
      await expect(
        page.getByRole('heading', { name: recipe.name })
      ).toBeVisible()
    }

    await page.locator('button.rounded-r-none').click()
    await expect(page.getByRole('table')).toBeVisible()
  })
})
