/**
 * Playwright config for the end-to-end suite (issue #247).
 *
 * The suite drives the app the way it is deployed: ONE origin, where FastAPI
 * answers `/api/**` and serves the generated SPA for everything else
 * (services/backend/asgi.py). It signs in once, through the real login form,
 * and every spec starts from that saved session (tests/e2e/auth.setup.ts).
 *
 * The specs create and delete records, so the backend must be a THROWAWAY one.
 * Never point this suite at an instance whose data matters.
 *
 * Two ways to give it an app:
 *
 * 1. Let it start one (what CI does). Needs `yarn generate` to have run, the
 *    backend's Python requirements installed, and a PostgreSQL server with an
 *    empty database for it (the backend builds the schema when it starts, but
 *    does not create the database):
 *
 *      E2E_DATABASE_PASSWORD=... yarn test:e2e --project=chromium
 *
 *    E2E_DATABASE_HOST / _PORT / _USER / _NAME default to localhost / 5432 /
 *    postgres / hoppybrew_e2e. The names are E2E_* on purpose: the backend's
 *    own DATABASE_* variables are never read from the environment here, so a
 *    shell that has them set for a real database cannot aim the suite at it.
 *
 * 2. Point it at one that is already running, with the account to sign in as:
 *
 *      PLAYWRIGHT_BASE_URL=http://host:port E2E_USERNAME=... E2E_PASSWORD=... \
 *        yarn test:e2e --project=chromium
 *
 *    `scripts/e2e-docker.sh` (repository root) does exactly this against a
 *    throwaway image + database, for a machine where a browser cannot start.
 *
 * The route smoke sweep is a different suite with its own config
 * (playwright.smoke.config.ts): no backend, every page, no content checked.
 */
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { tmpdir } from 'node:os'
import {
  defineConfig,
  devices,
  type ReporterDescription,
} from '@playwright/test'
import { STORAGE_STATE } from './tests/e2e/fixtures/session'

const baseDir = dirname(fileURLToPath(import.meta.url))
const isCI = !!process.env.CI

const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL
const port = Number(process.env.E2E_PORT ?? 3103)
const baseURL = externalBaseURL ?? `http://127.0.0.1:${port}`

// The account the suite signs in as. For a backend this config starts, these
// are also what that backend creates its first administrator from; they are
// fixed, public and worthless, like the database they open.
const username = (process.env.E2E_USERNAME ??= 'e2e-admin')
const password = (process.env.E2E_PASSWORD ??= 'e2e-throwaway-password')

const reporters: ReporterDescription[] = [['list'], ['html', { open: 'never' }]]
if (isCI) {
  reporters.unshift(['github'])
}

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: true,
  forbidOnly: isCI,
  // One retry in CI absorbs a slow cold start; more would hide a flaky spec.
  retries: isCI ? 1 : 0,
  workers: isCI ? 3 : undefined,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: reporters,
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
  },
  webServer: externalBaseURL
    ? undefined
    : {
        // asgi:app = the API plus the SPA on one port, as in the image.
        //
        // `env -u`: the backend switches to an in-memory SQLite database, and
        // drops the login guard, when TESTING or TEST_DATABASE_URL is merely
        // present (the pytest suite sets them), and a DATABASE_URL overrides
        // the DATABASE_* values below. They are removed rather than blanked
        // because "present but empty" still counts for one of them.
        command:
          'env -u TESTING -u TEST_DATABASE_URL -u PYTEST_CURRENT_TEST -u DATABASE_URL ' +
          `${process.env.E2E_PYTHON ?? 'python'} -m uvicorn asgi:app --host 127.0.0.1 --port ${port}`,
        cwd: join(baseDir, '..', 'backend'),
        url: `http://127.0.0.1:${port}/health`,
        timeout: 120_000,
        reuseExistingServer: false,
        stdout: 'pipe',
        stderr: 'pipe',
        env: {
          HOPPYBREW_STATIC_DIR: join(baseDir, '.output', 'public'),
          DATABASE_HOST: process.env.E2E_DATABASE_HOST ?? 'localhost',
          DATABASE_PORT: process.env.E2E_DATABASE_PORT ?? '5432',
          DATABASE_USER: process.env.E2E_DATABASE_USER ?? 'postgres',
          DATABASE_PASSWORD: process.env.E2E_DATABASE_PASSWORD ?? '',
          DATABASE_NAME: process.env.E2E_DATABASE_NAME ?? 'hoppybrew_e2e',
          // Signs nothing that matters; only long enough for the backend's
          // start-up check (>= 32 characters, not the built-in default).
          SECRET_KEY: 'e2e-only-not-a-real-secret-key-0123456789',
          AUTH_ENABLED: 'true',
          // Three workers sign in and write far faster than a person does.
          RATE_LIMIT_ENABLED: 'false',
          // auth.spec.ts fails a login on purpose once per browser project;
          // with --repeat-each that adds up to the sign-in lockout (#574).
          LOGIN_THROTTLE_ENABLED: 'false',
          HOPPYBREW_ADMIN_USERNAME: username,
          HOPPYBREW_ADMIN_PASSWORD: password,
          // On a reserved domain on purpose: the first admin is seeded without
          // the input check, and `/auth/me` once answered 500 for such an
          // address, so the app shell never loaded (#568). Every spec now
          // signs in as one.
          HOPPYBREW_ADMIN_EMAIL: `${username}@hoppybrew.local`,
          UPLOAD_DIR: join(tmpdir(), 'hoppybrew-e2e-uploads'),
        },
      },
  projects: [
    // Signs in once and saves the session; every browser project starts from it.
    { name: 'setup', testMatch: /auth\.setup\.ts$/ },
    {
      name: 'chromium',
      testMatch: /specs\/.*\.spec\.ts$/,
      dependencies: ['setup'],
      use: { ...devices['Desktop Chrome'], storageState: STORAGE_STATE },
    },
    {
      name: 'firefox',
      testMatch: /specs\/.*\.spec\.ts$/,
      dependencies: ['setup'],
      use: { ...devices['Desktop Firefox'], storageState: STORAGE_STATE },
    },
    {
      name: 'webkit',
      testMatch: /specs\/.*\.spec\.ts$/,
      dependencies: ['setup'],
      use: { ...devices['Desktop Safari'], storageState: STORAGE_STATE },
    },
  ],
})
