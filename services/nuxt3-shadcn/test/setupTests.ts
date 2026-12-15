import { vi } from 'vitest'
import * as vue from 'vue'
import { useApi as realUseApi } from '@/composables/useApi'
import { useBrewAlarm as realUseBrewAlarm } from '@/composables/useBrewAlarm'
import { useApiNotice as realUseApiNotice } from '@/composables/useApiNotice'
import {
  useCurrentUser as realUseCurrentUser,
  clearCurrentUser as realClearCurrentUser,
} from '@/composables/useCurrentUser'
import { useUsers as realUseUsers } from '@/composables/useUsers'
import { useOwner as realUseOwner } from '@/composables/useOwner'
import { useSidebar as realUseSidebar } from '@/composables/useSidebar'
import { specGlobals } from './utils/specGlobals'
import { setDefaultDateLocale } from '@/lib/dates'

// The app shows dates in the browser's locale (lib/dates, 2.1.1). Specs run
// as a British browser, so what they read does not depend on the machine's
// LANG; a spec that wants another locale names it.
setDefaultDateLocale('en-GB')

// Nuxt auto-imports Vue's reactivity/lifecycle helpers; expose them as globals so
// components/composables that use them bare (ref, computed, onMounted, ...) work
// when mounted in plain vitest (which has no Nuxt auto-import transform).
for (const name of [
  'ref',
  'computed',
  'reactive',
  'readonly',
  'watch',
  'watchEffect',
  'onMounted',
  'onBeforeMount',
  'onUnmounted',
  'onBeforeUnmount',
  'nextTick',
  'toRef',
  'toRefs',
  'toValue',
  'unref',
  'isRef',
  'provide',
  'inject',
] as const) {
  specGlobals[name] = vue[name]
}

// Faithful stub of Nuxt's `useState(key, init)`: returns the SAME ref for a
// given key across calls (shared, keyed state), mirroring the real payload-backed
// behaviour. Domain composables rely on this to share one reactive cache.
const __nuxtStateStore = new Map<string, ReturnType<typeof vue.ref>>()
specGlobals.useState = <T>(key: string, init?: () => T) => {
  if (!__nuxtStateStore.has(key)) {
    __nuxtStateStore.set(key, vue.ref(init ? init() : undefined))
  }
  return __nuxtStateStore.get(key) as vue.Ref<T>
}
// Test helper to clear the shared state between specs.
specGlobals.clearNuxtState = () => __nuxtStateStore.clear()

// Mock useRuntimeConfig globally
specGlobals.useRuntimeConfig = vi.fn(() => ({
  public: {
    API_URL: 'http://localhost:8000',
  },
}))

// Mock useApiConfig globally (used for centralized API URL management)
specGlobals.useApiConfig = vi.fn(() => ({
  apiBaseUrl: 'http://localhost:8000',
  buildUrl: (path: string) =>
    `http://localhost:8000${path.startsWith('/') ? path : '/' + path}`,
  checkHealth: vi.fn().mockResolvedValue(true),
  logConfig: vi.fn(),
}))

// Minimal stubs for Nuxt auto-imported composables used in isolated component tests
specGlobals.useStatusColors = vi.fn(() => ({
  getBatchStatusColor: () => '',
}))
specGlobals.useFormatters = vi.fn(() => ({
  formatDate: (date: string | undefined) => date || 'N/A',
}))

// Nuxt routing auto-imports used by components mounted in isolation.
specGlobals.useRouter = vi.fn(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  go: vi.fn(),
  currentRoute: { value: { path: '/', query: {}, params: {} } },
}))
specGlobals.useRoute = vi.fn(() => ({
  path: '/',
  query: {},
  params: {},
  fullPath: '/',
}))
specGlobals.navigateTo = vi.fn()
// Components reach the toast through `useNuxtApp().$toast`, and every call site
// guards it with `?.` because the plugin is client-only. The default here is
// therefore an app with no toast installed -- the shape a component must cope
// with anyway -- and a spec that wants to assert on toasts overrides this.
specGlobals.useNuxtApp = vi.fn(() => ({ $toast: undefined }))
// Nuxt wraps route middleware in this only to give it a type; it returns the
// function unchanged, so a spec can import a `*.global.ts` middleware and call
// it with a route. Needed here because the import runs before a spec body can
// define it.
specGlobals.defineNuxtRouteMiddleware = <T>(middleware: T): T =>
  middleware
// Same idea for plugins: `defineNuxtPlugin` only gives the function a type, so
// returning it unchanged lets a spec import a `*.client.ts` plugin and run its
// setup directly. `test/plugins/authClient.spec.ts` needs this to check what
// the auth plugin actually wires into the fetch wrapper.
specGlobals.defineNuxtPlugin = <T>(plugin: T): T => plugin

// The real `useApi`, exposed as the global Nuxt's auto-import makes it.
//
// `useBatches` (and several other domain composables) call `useApi()` bare,
// relying on that auto-import, so a component that uses one of them cannot be
// mounted here at all without this -- setup throws "useApi is not defined"
// before a single assertion runs. The real implementation rather than a mock
// on purpose: it goes through `fetch`, which a spec can stub at the network
// boundary, so what gets asserted is the request that would really go out.
specGlobals.useApi = realUseApi

// Same reasoning for the brew-day alarm (#324): `BrewDayWorkflow` calls
// `useBrewAlarm()` bare on Nuxt's auto-import, so the component cannot be
// mounted here without it. The real implementation, not a mock -- it is built
// to survive a browser with no AudioContext and no Notification, which is
// exactly the environment jsdom provides, so a spec that forgets to install
// either still exercises the real guards.
specGlobals.useBrewAlarm = realUseBrewAlarm

// And for the app-wide API notice (#433). `checkDatabaseConnection.vue` and
// `pages/dashboard.vue` both call `useApiNotice()` bare to find out whether the
// banner is already explaining why the API is silent, so neither can be mounted
// here without it. The real one, not a mock: it is pure shared state with no
// browser dependency, and a spec that wants a particular state drives it
// through the real `classifyApiFailure` rather than setting a flag.
specGlobals.useApiNotice = realUseApiNotice

// And for the signed-in identity (#436). The sidebar, Settings, `/users` and
// `/account` all call `useCurrentUser()` bare on Nuxt's auto-import, and
// `useAuth().logout()` calls `clearCurrentUser()` the same way, so none of them
// can be mounted here without these. The real ones: they are `useState` plus a
// single `/auth/me` fetch, which a spec stubs at the network boundary, so what
// is asserted is the request that would really go out and the role that would
// really be read off it.
specGlobals.useCurrentUser = realUseCurrentUser
specGlobals.clearCurrentUser = realClearCurrentUser
specGlobals.useUsers = realUseUsers

// And for ownership (#444). The recipe and batch pages, `BatchHeader` and
// `/users` all call `useOwner()` bare on Nuxt's auto-import. The real one for
// the same reason as `useApi`: it is three `useApi` calls and nothing else, so
// a spec stubbing `fetch` asserts the request that would really go out.
specGlobals.useOwner = realUseOwner

// And for the folding sidebar (9 Dec 2026). The menu and the sidebar shell call
// `useSidebar()` bare on Nuxt's auto-import. The real one: shared state plus a
// localStorage key, both of which jsdom has.
specGlobals.useSidebar = realUseSidebar
