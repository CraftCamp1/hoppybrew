/**
 * Playwright config for the route smoke sweep (issue #364).
 *
 * Separate from playwright.config.ts on purpose. That config is the full e2e
 * suite: three browsers, page objects, user journeys -- valuable, but too slow
 * and too broad to gate every PR. This one has a single job: load every page of
 * the built app in one browser and fail if a page does not render. It needs no
 * backend (requests are stubbed in the browser), so it is cheap enough for CI.
 *
 * It drives the real Nitro output, so `yarn build` must have run first:
 *
 *   yarn build && yarn test:smoke
 *
 * NUXT_PUBLIC_API_BASE_URL=/api matches how the app is actually deployed (the
 * browser calls /api same-origin and server/routes/api/[...].ts proxies it), so
 * the stubs intercept the same URLs a user's browser would request.
 *
 * Point it at an already-running app (a preview stack, say) with
 * PLAYWRIGHT_BASE_URL=http://host:3021, which skips the built-in web server.
 */
import { fileURLToPath } from 'node:url'
import { dirname } from 'node:path'
import { defineConfig, devices } from '@playwright/test'

const baseDir = dirname(fileURLToPath(import.meta.url))
const isCI = !!process.env.CI
const port = Number(process.env.SMOKE_PORT ?? 3102)
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? `http://127.0.0.1:${port}`

export default defineConfig({
  testDir: './tests/smoke',
  fullyParallel: true,
  forbidOnly: isCI,
  // A route either renders or it does not; a retry would only hide flakiness
  // in the sweep itself. One retry in CI absorbs a slow cold start.
  retries: isCI ? 1 : 0,
  workers: isCI ? 2 : undefined,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: isCI ? [['github'], ['list']] : [['list']],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
    navigationTimeout: 30_000,
  },
  projects: [
    {
      name: 'chromium',
      // channel: 'chromium' runs the full browser in its new headless mode
      // instead of chrome-headless-shell, which segfaults on startup in some
      // container/kernel combinations (it does on the original preview host).
      use: { ...devices['Desktop Chrome'], channel: 'chromium' },
    },
  ],
  webServer: process.env.PLAYWRIGHT_BASE_URL
    ? undefined
    : {
        command: 'node .output/server/index.mjs',
        url: `http://127.0.0.1:${port}/login`,
        cwd: baseDir,
        timeout: 120_000,
        reuseExistingServer: !isCI,
        env: {
          HOST: '127.0.0.1',
          PORT: String(port),
          NITRO_PORT: String(port),
          NUXT_PUBLIC_API_BASE_URL: '/api',
        },
      },
})
