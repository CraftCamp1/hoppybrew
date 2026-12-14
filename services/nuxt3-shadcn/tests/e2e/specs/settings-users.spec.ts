/**
 * Settings and Users as an administrator, against the real backend (#568).
 *
 * Four things that went wrong there and were fixed in #573/#578/#583. Each is
 * driven the way a person meets it, so a regression shows here even if the
 * unit specs still pass:
 *
 * 1. Reset to Defaults in a browser that has never stored preferences sends
 *    the defaults, not the unit system picked just before.
 * 2. A device the API refuses keeps its dialog open, with what was typed and
 *    the server's reason in it.
 * 3. A Deactivate the API refuses is said above the account list, which stays.
 * 4. `/auth/me` answers for the signed-in admin. The suite's admin has an
 *    address on `.local` (playwright.config.ts, scripts/e2e-docker.sh), which
 *    is what made it a 500 and left the app with no shell.
 *
 * Preferences are the install's, one row for everybody, so test 1 ends on
 * the defaults it started from. Whether they should be per user is still open
 * (#568 item 5); nothing here depends on that.
 */
import { expect, test, unique } from '../fixtures/test'

// The PWA service worker answers some API GETs itself; these tests wait for
// the requests the page sends, so they go to the network.
test.use({ serviceWorkers: 'block' })

const isSettingsPut = (request: { method(): string; url(): string }) =>
  request.method() === 'PUT' && new URL(request.url()).pathname === '/api/settings'

test.describe('Settings and Users (#568)', () => {
  test('Reset to Defaults in a fresh browser sends the defaults', async ({ page, api }) => {
    // The saved session holds only the sign-in token: no preferences in this
    // browser yet, which is where the defaults themselves used to be changed.
    const synced = page.waitForResponse(
      (response) =>
        response.request().method() === 'GET' &&
        new URL(response.url()).pathname === '/api/settings'
    )
    await page.goto('/settings')
    await synced

    const unitSystem = page.locator('#unit-system')
    await unitSystem.click()
    const pickedImperial = page.waitForRequest(isSettingsPut)
    await page.getByRole('option', { name: 'Imperial (lb, gal, °F)' }).click()
    expect((await pickedImperial).postDataJSON()).toMatchObject({ unitSystem: 'imperial' })
    await expect(unitSystem).toContainText('Imperial')

    const reset = page.waitForRequest(isSettingsPut)
    await page.getByRole('button', { name: 'Reset to Defaults' }).click()
    const sent = (await reset).postDataJSON()
    expect(sent).toMatchObject({
      unitSystem: 'metric',
      temperatureUnit: 'celsius',
      volumeUnit: 'liters',
      weightUnit: 'kg',
    })
    await expect(unitSystem).toContainText('Metric')
    await expect(page.locator('#temperature-unit')).toContainText('Celsius')

    await expect
      .poll(async () => (await (await api.get('/api/settings')).json()).unitSystem)
      .toBe('metric')
  })

  test('a refused device keeps its dialog and what was typed', async ({ page, api }) => {
    const name = unique('E2E iSpindel')
    const description = 'typed before the refusal'

    await page.goto('/settings')
    await page.getByRole('button', { name: 'Add Device' }).click()
    const dialog = page.getByRole('alertdialog', { name: 'Add New Device' })
    await expect(dialog).toBeVisible()

    await dialog.getByLabel('Device Name *').fill(name)
    await dialog.getByLabel('Description', { exact: true }).fill(description)
    // Not Brewfather's host: the API refuses it with a 422 and says why.
    await dialog
      .getByLabel('Forward readings to Brewfather')
      .fill('https://example.com/ispindel?id=abc')
    await dialog.getByRole('button', { name: 'Create' }).click()

    await expect(dialog.getByText(/is accepted here/)).toBeVisible()
    await expect(dialog).toBeVisible()
    await expect(dialog.getByLabel('Device Name *')).toHaveValue(name)
    await expect(dialog.getByLabel('Description', { exact: true })).toHaveValue(description)

    // Fix the one wrong field and the same dialog saves.
    await dialog.getByLabel('Forward readings to Brewfather').fill('')
    await dialog.getByRole('button', { name: 'Create' }).click()
    await expect(dialog).toHaveCount(0)
    await page.getByRole('button', { name: 'I have copied it' }).click()
    await expect(page.getByText(name)).toBeVisible()

    const devices = (await (await api.get('/api/devices')).json()) as Array<{
      id: number
      name: string
      description: string | null
    }>
    const saved = devices.find((device) => device.name === name)
    expect(saved?.description).toBe(description)
    if (saved) await api.delete(`/api/devices/${saved.id}`)
  })

  test('a refused Deactivate leaves the account list in place', async ({ page, api }) => {
    const username = unique('e2e-brewer').replace(' ', '-')
    const registered = await api.post('/api/auth/register', {
      data: {
        username,
        email: `${username}@example.com`,
        password: 'e2e-throwaway-pass',
        role: 'brewer',
      },
    })
    expect(registered.ok(), await registered.text()).toBeTruthy()
    const { id } = (await registered.json()) as { id: number }

    await page.goto('/users')
    const row = page.getByTestId(`user-row-${id}`)
    await expect(row).toBeVisible()

    // Gone from the server while the page still lists it: the API answers
    // 404, a refusal the page did not see coming.
    const removed = await api.delete(`/api/users/${id}`)
    expect(removed.ok(), await removed.text()).toBeTruthy()
    await row.getByRole('button', { name: 'Deactivate' }).click()

    await expect(page.getByText(`${username} was not deactivated`)).toBeVisible()
    await expect(page.getByText('Could not load the accounts')).toHaveCount(0)
    await expect(row).toBeVisible()
    await expect(page.getByRole('button', { name: 'New user' })).toBeVisible()
  })

  test('/auth/me answers for the signed-in admin, whatever their address', async ({ page, api }) => {
    const me = await api.get('/api/auth/me')
    expect(me.status(), await me.text()).toBe(200)
    const { username, email } = (await me.json()) as { username: string; email: string }

    // The app shell and the account list both render that address.
    await page.goto('/users')
    await expect(page.getByText(`Signed in as ${username}`)).toBeVisible()
    await expect(page.getByRole('cell', { name: email, exact: true })).toBeVisible()
  })
})
