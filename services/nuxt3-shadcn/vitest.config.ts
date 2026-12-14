import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'
import Vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [Vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./', import.meta.url)),
      // Nuxt's '~' alias also points at the project root; some shadcn ui
      // components import `~/lib/utils`, so mirror it for component tests.
      '~': fileURLToPath(new URL('./', import.meta.url)),
      // Nuxt generates '#components' at build time from the auto-import scan,
      // so a component that imports Icon from it cannot be mounted here at
      // all -- the import fails to resolve and the spec file errors out before
      // any test runs. Point it at a minimal stub, same reasoning as '~'.
      '#components': fileURLToPath(
        new URL('./test/stubs/nuxt-components.ts', import.meta.url)
      ),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './test/setupTests.ts',
    // On CI three self-hosted runners may share one machine and often run three
    // jobs at once. The first test in a heavy component file pays for
    // mounting it cold and then crossed vitest's 5 s default
    // (BrewDayWorkflowAlarm: 0.35 s here, over 5 s on a busy runner), failing
    // PRs that did not touch it. Locally the default stays, so a test that
    // really hangs still shows up quickly.
    testTimeout: process.env.CI ? 20_000 : 5_000,
    include: ['test/**/*.{test,spec}.{js,ts}'],
    exclude: ['**/node_modules/**', '**/dist/**', '**/e2e/**', 'tests/e2e/**'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'json', 'html', 'lcov'],
      // Vitest 4 counts only the files a test loaded unless told which files
      // make up the app; vitest 3 counted all of them (`coverage.all`, now
      // removed). Listed here so a page with no test still counts against the
      // floors, as it did before the upgrade (9 Dec 2026).
      include: [
        'components/**/*.{ts,vue}',
        'composables/**/*.ts',
        'layouts/**/*.vue',
        'lib/**/*.ts',
        'middleware/**/*.ts',
        'pages/**/*.vue',
        'plugins/**/*.ts',
        'utils/**/*.ts',
        'app.vue',
      ],
      exclude: [
        '**/node_modules/**',
        '**/dist/**',
        '**/*.config.*',
        '**/e2e/**',
        'tests/e2e/**',
        // Playwright route smoke sweep (#364): test code, not app code, and
        // vitest never runs it -- counting it only drags the floors down.
        'tests/smoke/**',
        // Tooling run by node (the ESLint ratchet, #247), not app code.
        'scripts/**',
        'test/setupTests.ts',
      ],
      // Floors a few points under the measured figures, so a PR that drops
      // coverage fails and everyday PRs do not. Re-based on 9 Dec 2026 for
      // vitest 4, which measured 33.8 % statements, 29.5 % branches and
      // 28.3 % functions over every app file. Vitest 3 reported 47 / 86 / 73
      // for the same code and tests: vitest 4 maps v8 coverage onto the
      // source's syntax tree, which counts branches and functions far more
      // strictly, so the old 70 % floors do not carry over. Raise these as
      // unit coverage grows.
      thresholds: {
        statements: 30,
        branches: 25,
        functions: 25,
        lines: 30,
      },
    },
  },
})
