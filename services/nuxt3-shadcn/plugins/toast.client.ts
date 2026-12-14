/**
 * Exposes the shared toast API as `useNuxtApp().$toast`.
 *
 * Several pages already read `const toast = (useNuxtApp() as any).$toast` and
 * call `toast?.success(...)` / `toast?.error(...)`, but nothing provided
 * `$toast`, so those calls silently no-op today. Providing it here lights all
 * of them up. `useToast()` remains available for direct use in composables and
 * `<script setup>`.
 */
import { useToast } from '@/composables/useToast'

export default defineNuxtPlugin(() => {
  return {
    provide: {
      toast: useToast(),
    },
  }
})
