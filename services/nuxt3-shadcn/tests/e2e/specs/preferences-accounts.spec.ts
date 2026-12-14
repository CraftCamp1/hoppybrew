/**
 * Unit preferences when two accounts share one browser (#660).
 *
 * A viewer picks units, signs out, and a brewer or admin signs in on the
 * same page without a reload. The admin's screen used to keep the viewer's
 * units (the preferences were loaded once per page load, and one browser
 * copy served every account), and the admin's next change sent them to the
 * server for everybody. Then a save the server does not take: it used to be
 * kept on screen with no word, and is now undone with an error toast.
 *
 * Nothing here writes the install's preferences: the admin's saves are
 * answered by the test (`page.route`), so specs running alongside that do
 * change them are not disturbed, and the request body is still the app's.
 */
import { expect, test, unique } from '../fixtures/test'

// A fresh browser: nobody signed in, nothing stored. And no service worker,
// which would answer the API GETs these tests wait for.
test.use({ serviceWorkers: 'block', storageState: { cookies: [], origins: [] } })

const isSettingsPut = (request: { method(): string; url(): string }) =>
  request.method() === 'PUT' && new URL(request.url()).pathname === '/api/settings'

const adminUsername = process.env.E2E_USERNAME ?? ''
const adminPassword = process.env.E2E_PASSWORD ?? ''

test('a viewer then an admin on one browser, and a refused save', async ({ page, api }) => {
  const viewer = unique('e2e-viewer').replace(' ', '-')
  const viewerPassword = 'e2e-throwaway-pass'
  const registered = await api.post('/api/auth/register', {
    data: {
      username: viewer,
      email: `${viewer}@example.com`,
      password: viewerPassword,
      role: 'viewer',
    },
  })
  expect(registered.ok(), await registered.text()).toBeTruthy()
  const { id: viewerId } = (await registered.json()) as { id: number }

  const puts: Record<string, unknown>[] = []
  let refuse = false
  await page.route('**/api/settings', async (route) => {
    if (!isSettingsPut(route.request())) return route.fallback()
    puts.push(route.request().postDataJSON())
    if (refuse) {
      return route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'The settings store is down.' }),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(route.request().postDataJSON()),
    })
  })

  const signIn = async (username: string, password: string) => {
    await expect(page.getByText('Sign in to continue')).toBeVisible()
    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByText(`Signed in as ${username}`)).toBeVisible()
  }
  const gravity = page.locator('#gravity-unit')

  try {
    // The viewer picks Plato: kept in this browser only.
    await page.goto('/login')
    await signIn(viewer, viewerPassword)
    await page.goto('/settings')
    await expect(page.getByTestId('preferences-local-only')).toBeVisible()
    await gravity.click()
    await page.getByRole('option', { name: 'Degrees Plato (°P)' }).click()
    await expect(gravity).toContainText('Plato')

    // Sign out and in as the admin, on the same page: no reload in between.
    await page.getByRole('button', { name: 'Sign out' }).click()
    await signIn(adminUsername, adminPassword)
    await page.getByRole('link', { name: 'Settings' }).first().click()
    await expect(page).toHaveURL(/\/settings$/)
    await expect(page.getByTestId('preferences-local-only')).toHaveCount(0)
    await expect(gravity).toContainText('Specific Gravity')

    // The admin's change carries none of the viewer's units.
    const currency = page.locator('#currency')
    await currency.click()
    const saved = page.waitForRequest(isSettingsPut)
    await page.getByRole('option', { name: 'kr NOK (Norwegian Krone)' }).click()
    expect((await saved).postDataJSON()).toMatchObject({ currency: 'NOK', gravityUnit: 'sg' })
    await expect(currency).toContainText('NOK')

    // A save the server refuses: said, and undone.
    refuse = true
    const temperature = page.locator('#temperature-unit')
    await expect(temperature).toContainText('Celsius')
    await temperature.click()
    const refused = page.waitForResponse(
      (response) => isSettingsPut(response.request()) && response.status() === 500
    )
    await page.getByRole('option', { name: 'Fahrenheit (°F)' }).click()
    await refused
    const toast = page.getByTestId('toast').filter({ hasText: 'Preferences not saved' })
    await expect(toast).toBeVisible()
    await expect(toast).toContainText('The settings store is down.')
    await expect(temperature).toContainText('Celsius')
    await expect(currency).toContainText('NOK')

    // The viewer's choice was never sent.
    expect(puts.some((body) => body.gravityUnit === 'plato')).toBe(false)
    expect(puts).toHaveLength(2)
  } finally {
    await api.delete(`/api/users/${viewerId}`)
  }
})
