/**
 * Signing in and out, and the guard in front of every page.
 *
 * These are the only specs that start WITHOUT the saved session: each one
 * opens a clean browser and goes through the login form itself.
 */
import { expect, test } from '../fixtures/test'
import { SESSION_COOKIE, SIGNED_OUT } from '../fixtures/session'

const username = process.env.E2E_USERNAME ?? ''
const password = process.env.E2E_PASSWORD ?? ''

test.use({ storageState: SIGNED_OUT })

test.describe('Signing in', () => {
  test('a signed-out visitor is sent to sign in, then on to the page they asked for', async ({
    page,
  }) => {
    await page.goto('/recipes')

    await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)recipes$/)
    await expect(page.getByText('Sign in to continue')).toBeVisible()

    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()

    await expect(page).toHaveURL(/\/recipes$/)
    await expect(
      page.getByRole('heading', { name: 'Recipe Library', exact: true })
    ).toBeVisible()
  })

  test('a wrong password is refused and says so', async ({ page }) => {
    await page.goto('/login')

    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(`${password}-wrong`)
    await page.getByRole('button', { name: 'Sign in' }).click()

    await expect(page.getByText('Invalid username or password')).toBeVisible()
    await expect(page).toHaveURL(/\/login$/)
  })

  test('signing out closes the app again', async ({ page }) => {
    await page.goto('/login')
    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/dashboard$/)

    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL(/\/login$/)

    // The session is gone, not just hidden: the server removed the cookie
    // (#614), and a page asked for directly is refused again.
    const cookies = await page.context().cookies()
    expect(cookies.map((cookie) => cookie.name)).not.toContain(SESSION_COOKIE)
    await page.goto('/batches')
    await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)batches$/)
  })
})

test.describe('The session cookie (#614)', () => {
  test('survives a reload, and a write carried by the cookie alone is refused', async ({
    page,
  }) => {
    await page.goto('/login')
    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/dashboard$/)

    await page.reload()
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByText(`Signed in as ${username}`)).toBeVisible()

    // What a form on another site can make the browser send: the cookie,
    // and no header. `page.request` shares this context's cookies.
    const forged = await page.request.post('/api/references', {
      form: { name: 'csrf', url: 'https://example.com/csrf' },
      headers: { Origin: 'https://evil.example' },
    })
    expect(forged.status()).toBe(403)
  })
})
