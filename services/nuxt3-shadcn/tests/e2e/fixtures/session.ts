/**
 * Where the signed-in session lives between the setup project and the specs.
 *
 * auth.setup.ts writes this file after signing in through the login form;
 * playwright.config.ts hands it to every browser project as `storageState`;
 * fixtures/test.ts reads the token out of it for API calls that prepare data.
 * The directory is ignored by git: the file holds a (throwaway) session.
 *
 * The session is the `hoppybrew_session` cookie (#614). It is HttpOnly, so
 * the page cannot read it, but Playwright's storage state records it like any
 * other cookie, and the API takes the same JWT as a bearer header.
 */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { BrowserContextOptions } from '@playwright/test'

/** Mirrors AUTH_COOKIE_NAME in services/backend/auth.py. */
export const SESSION_COOKIE = 'hoppybrew_session'

export const STORAGE_STATE = join(
  dirname(fileURLToPath(import.meta.url)),
  '..',
  '.auth',
  'user.json'
)

/** A context with no session at all, for the specs about signing in. */
export const SIGNED_OUT: Exclude<BrowserContextOptions['storageState'], string | undefined> = {
  cookies: [],
  origins: [],
}

interface StoredState {
  cookies?: Array<{ name: string; value: string }>
}

/** The token the setup project signed in with, for bearer API calls. */
export const savedToken = (): string => {
  const state = JSON.parse(readFileSync(STORAGE_STATE, 'utf8')) as StoredState
  const cookie = state.cookies?.find((item) => item.name === SESSION_COOKIE)
  if (cookie?.value) return cookie.value
  throw new Error(
    `No ${SESSION_COOKIE} cookie in ${STORAGE_STATE}: did the "setup" project sign in?`
  )
}
