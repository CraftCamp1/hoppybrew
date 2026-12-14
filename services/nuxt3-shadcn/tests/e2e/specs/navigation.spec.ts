/**
 * Getting around: the landing page and the sidebar.
 */
import { expect, test } from '../fixtures/test'

test.describe('Navigation', () => {
  test('the root opens the dashboard, signed in', async ({ page }) => {
    await page.goto('/')

    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page).toHaveTitle(/HoppyBrew/i)
    await expect(
      page.getByRole('heading', { name: 'Brewery control room', exact: true })
    ).toBeVisible()
    await expect(
      page.getByText(`Signed in as ${process.env.E2E_USERNAME}`)
    ).toBeVisible()
  })

  test('the sidebar opens Recipes and Batches', async ({ page }) => {
    await page.goto('/dashboard')
    const sidebar = page.getByRole('navigation')

    await sidebar.getByRole('link', { name: 'Recipes', exact: true }).click()
    await expect(page).toHaveURL(/\/recipes$/)
    await expect(
      page.getByRole('heading', { name: 'Recipe Library', exact: true })
    ).toBeVisible()

    await sidebar.getByRole('link', { name: 'Batches', exact: true }).click()
    await expect(page).toHaveURL(/\/batches$/)
    await expect(
      page.getByRole('heading', { name: 'Batches', exact: true })
    ).toBeVisible()
  })

  test('the Library group opens the video library', async ({ page }) => {
    await page.goto('/dashboard')
    const sidebar = page.getByRole('navigation')

    // The group is closed until asked for; its links are not on the page yet.
    await expect(sidebar.getByRole('link', { name: 'Videos', exact: true })).toHaveCount(0)
    await sidebar.getByRole('button', { name: 'Library' }).click()
    // Only pages with real content: no invented recipe collection or articles.
    await expect(
      sidebar.getByRole('link', { name: 'Recipe Collection' })
    ).toHaveCount(0)
    await expect(sidebar.getByRole('link', { name: 'Articles' })).toHaveCount(0)
    await sidebar.getByRole('link', { name: 'Videos', exact: true }).click()

    await expect(page).toHaveURL(/\/library\/videos$/)
  })

  test('the Profiles group opens the equipment profiles', async ({ page }) => {
    await page.goto('/dashboard')
    const sidebar = page.getByRole('navigation')

    await sidebar.getByRole('button', { name: 'Profiles' }).click()
    await sidebar.getByRole('link', { name: 'Equipment', exact: true }).click()

    await expect(page).toHaveURL(/\/profiles\/equipment$/)
    await expect(
      page.getByRole('heading', { name: 'Equipment Profiles', exact: true })
    ).toBeVisible()
  })
})
