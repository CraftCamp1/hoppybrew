/**
 * `globalThis` as the specs use it (#239).
 *
 * Nuxt's auto-imports (`useHead`, `navigateTo`, `useApiConfig`, ...) are
 * globals in the app, but vitest has no auto-import transform, so
 * `test/setupTests.ts` and the specs put stand-ins on `globalThis`. This is the
 * same object with a type that lets them do that without `as any`: any name
 * can be assigned, and the ones the specs also call or inspect have a shape.
 */
import type { vi } from 'vitest'
import type { Ref } from 'vue'

export interface SpecGlobals {
  /** From setupTests.ts: forget every `useState` key between specs. */
  clearNuxtState?: () => void
  /** From setupTests.ts: Nuxt's keyed, shared `useState`. */
  useState: <T>(key: string, init?: () => T) => Ref<T>
  /** The specs that read these back always install a `vi.fn()` first. */
  fetch: ReturnType<typeof vi.fn>
  navigateTo: ReturnType<typeof vi.fn>
  [name: string]: unknown
}

export const specGlobals = globalThis as unknown as SpecGlobals
