<script setup lang="ts">
/**
 * Says that a new version of the app is ready, with a button to load it.
 *
 * The service worker is registered with `registerType: 'prompt'`
 * (nuxt.config.ts): a new version is downloaded and then waits, so the app
 * never reloads itself in the middle of a brew day. Without somebody asking,
 * it waits until every HoppyBrew window is closed, and an installed app on a
 * phone is hardly ever closed: it stayed on an old version for weeks.
 *
 * The browser only looks for a new version when a page is loaded, which an app
 * left open does not do. So this looks again when the app comes back into view
 * and once an hour. A failed look (offline, an expired sign-in) is not worth a
 * word: the next one is soon.
 *
 * In the page flow and sticky, like `ApiNotice`, whose note says why.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'

const CHECK_EVERY_MS = 60 * 60 * 1000
const CHECK_AT_MOST_MS = 5 * 60 * 1000

// Missing in `nuxt dev` and in a browser without service workers.
const pwa = useNuxtApp().$pwa
const reloading = ref(false)

let checkedAt = Date.now()
let timer: ReturnType<typeof setInterval> | undefined

async function check() {
  if (document.visibilityState !== 'visible' || Date.now() - checkedAt < CHECK_AT_MOST_MS) return
  checkedAt = Date.now()
  try {
    const registration = await navigator.serviceWorker.getRegistration()
    await registration?.update()
  } catch {
    // See the note above.
  }
}

async function reload() {
  reloading.value = true
  // Tells the waiting version to take over; the page reloads when it has.
  await pwa?.updateServiceWorker(true)
}

onMounted(() => {
  if (!pwa) return
  document.addEventListener('visibilitychange', check)
  timer = setInterval(check, CHECK_EVERY_MS)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', check)
  clearInterval(timer)
})
</script>

<template>
  <div
    v-if="pwa?.needRefresh"
    role="status"
    data-testid="app-update-notice"
    class="sticky top-0 z-[105] w-full border-b border-primary/40 bg-background/95 backdrop-blur-sm"
  >
    <div class="mx-auto flex max-w-3xl flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <div class="flex items-start gap-3">
        <Icon name="lucide:sparkles" class="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
        <div class="min-w-0">
          <p class="font-semibold text-foreground">A new version of HoppyBrew is ready</p>
          <p class="text-sm text-muted-foreground">Save what you are typing first, then reload.</p>
        </div>
      </div>
      <div class="flex shrink-0 gap-2">
        <Button class="min-h-11 flex-1 sm:flex-none" :disabled="reloading" data-testid="app-update-reload" @click="reload">
          {{ reloading ? 'Reloading…' : 'Reload' }}
        </Button>
        <Button
          variant="ghost" class="min-h-11 flex-1 sm:flex-none" :disabled="reloading"
          data-testid="app-update-later" @click="pwa.cancelPrompt()"
        >
          Later
        </Button>
      </div>
    </div>
  </div>
</template>
