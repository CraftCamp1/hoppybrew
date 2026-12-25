<script setup lang="ts">
/**
 * An error that stopped the whole app. It draws nothing but itself: the menu or
 * the layout may be what failed. An address that does not exist never comes
 * here; `pages/[...path].vue` shows that one with the menu.
 *
 * The smoke sweep knows a crashed page by `data-testid="error-page"`.
 */
import type { NuxtError } from '#app'
import { tx } from '@/lib/translate'

const props = defineProps<{ error: NuxtError }>()

useHead({ title: tx('Something went wrong') })

const reload = () => window.location.reload()
// A full page load, so nothing of the failed state is kept.
const toDashboard = () => window.location.assign('/dashboard')
</script>

<template>
  <div
    class="flex min-h-screen items-center justify-center bg-background p-6 text-foreground"
    data-testid="error-page"
  >
    <div class="flex max-w-md flex-col items-center gap-4 text-center">
      <img src="/logo-mark.svg" alt="" class="h-16 w-16 rounded-md">
      <h1 class="text-2xl font-semibold">Something went wrong</h1>
      <p class="text-muted-foreground">
        HoppyBrew could not show this page. Reload it, and if it happens again, report it with the
        message below.
      </p>
      <p v-if="props.error?.message" data-testid="error-message" class="break-words rounded-md border bg-card px-3 py-2 text-sm">
        {{ props.error.message }}
      </p>
      <div class="flex flex-wrap justify-center gap-2">
        <Button @click="reload">Reload</Button>
        <Button variant="outline" @click="toDashboard">Go to the dashboard</Button>
      </div>
    </div>
  </div>
</template>
