/**
 * Signs in once, through the real login form, and saves the session.
 *
 * Every browser project in playwright.config.ts depends on this "setup"
 * project and starts from the storage state it writes, so no spec has to sign
 * in for itself and none can end on the sign-in page by accident -- which is
 * where 45 of the 63 tests of the old suite ended (#247).
 *
 * The session is the app's own: the HttpOnly `hoppybrew_session` cookie the
 * backend under test sets on sign-in (#614). Nothing is stubbed here.
 */
import { mkdirSync } from 'node:fs'
import { dirname } from 'node:path'
import { expect, test as setup } from '@playwright/test'
import { SESSION_COOKIE, STORAGE_STATE } from './fixtures/session'

const username = process.env.E2E_USERNAME ?? ''
const password = process.env.E2E_PASSWORD ?? ''

setup('sign in and save the session', async ({ page }) => {
  expect(
    username && password,
    'E2E_USERNAME and E2E_PASSWORD must name the account to sign in as'
  ).toBeTruthy()

  await page.goto('/login')
  await expect(page.getByText('Sign in to continue')).toBeVisible()

  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()

  // "/" redirects to the dashboard; the sidebar footer names who is signed in.
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(page.getByText(`Signed in as ${username}`)).toBeVisible()

  // #614: the session is a cookie no script can read, and nothing is left in
  // localStorage for an injected script to take.
  const cookies = await page.context().cookies()
  const session = cookies.find((cookie) => cookie.name === SESSION_COOKIE)
  expect(session?.httpOnly, 'the session cookie must be HttpOnly').toBe(true)
  expect(session?.sameSite).toBe('Lax')
  expect(await page.evaluate(() => Object.keys(window.localStorage))).not.toContain(
    'hoppybrew_token'
  )
  expect(await page.evaluate(() => document.cookie)).not.toContain(SESSION_COOKIE)

  mkdirSync(dirname(STORAGE_STATE), { recursive: true })
  await page.context().storageState({ path: STORAGE_STATE })
})
