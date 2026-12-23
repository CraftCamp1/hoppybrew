<script setup lang="ts">
/**
 * The one place the app says why it cannot talk to the server (#433).
 *
 * Mounted once in `app.vue`, next to `<Toaster />`, and driven by the shared
 * `useApiNotice()` state. Mounted once on purpose: a dashboard load fires a
 * dozen API calls that all fail together, and the user should be told once.
 *
 * Two things it can say, and they are not the same kind of problem:
 *
 * - **the Cloudflare Access sign-in has expired** -- nothing is broken, the
 *   user just has to prove who they are again. This is the case worth a button,
 *   because the fix is one tap and the app cannot do it unaided: only a
 *   top-level navigation gives Access a chance to show its PIN page.
 * - **the server or the network is unreachable** -- nothing the user can do
 *   from here, so there is no button to offer. Saying "Sign in again" would
 *   send them through a sign-in that cannot help, which is worse than saying
 *   plainly that the app cannot be reached.
 *
 * Not a modal. A brewer holding a phone over a fermenter does not want a dialog
 * to dismiss; this is a banner across the top of the page, with a full-width
 * button on phone (`min-h-11`, well over the 44px touch target) and an inline
 * one from `sm:` up. Nothing underneath is blocked: the rest of the page stays
 * readable and interactive, because cached data on screen is still worth
 * reading while the session is being renewed.
 *
 * `sticky`, in the document flow, rather than `fixed` over it. The first
 * version was fixed and teleported to the body, and the preview screenshots at
 * 390x844 showed what that costs: it sat on top of the app's own header, so on
 * a phone the hamburger menu -- the only navigation there is -- was underneath
 * the banner and unreachable. In the flow it pushes the page down instead, and
 * `sticky` keeps it in view if the user scrolls. It is rendered before
 * `<NuxtLayout>` in `app.vue` so "the top of the page" means the top of the
 * whole app, not of one layout slot.
 */
import { useApiNotice } from '@/composables/useApiNotice'

const { state, message, reauthUrl } = useApiNotice()
const route = useRoute()

/**
 * The Tasting Journal is made for places without a connection, keeps what is
 * added on the phone and says so itself. "Try again" is the wrong advice there.
 */
const ownWords = computed(
  () => state.value === 'unreachable' && route.path === '/library/journal'
)

/**
 * A real navigation, not `navigateTo`.
 *
 * Client-side routing would never leave the browser, so Cloudflare Access
 * would never see a request and the PIN page would never appear -- which is the
 * entire fault being fixed. `window.location.assign` is what makes it a
 * document navigation; `/api/reauth` is the path the service worker is
 * configured to leave alone.
 *
 * `route.fullPath` rather than `route.path`, so a user interrupted on
 * `/batches/12?tab=notes` comes back to the tab they had open.
 */
const signInAgain = () => {
  window.location.assign(reauthUrl(route.fullPath))
}
</script>

<template>
  <Transition name="api-notice">
    <div
      v-if="state !== 'ok' && !ownWords"
      role="alert"
      aria-live="assertive"
      data-testid="api-notice"
      :data-state="state"
      class="sticky top-0 z-[110] w-full border-b border-destructive/40 bg-destructive/10 backdrop-blur-sm"
    >
      <div
        class="mx-auto flex max-w-3xl flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
      >
        <div class="flex items-start gap-3">
          <Icon
            name="lucide:triangle-alert"
            class="mt-0.5 h-5 w-5 shrink-0 text-destructive"
            aria-hidden="true"
          />
          <div class="min-w-0">
            <p class="font-semibold text-foreground">{{ message }}</p>
            <p
              v-if="state === 'access-expired'"
              class="text-sm text-muted-foreground"
            >
              Sign in again and you will come straight back to this page.
            </p>
            <p v-else class="text-sm text-muted-foreground">
              Nothing has been lost. Check your connection and try again.
            </p>
          </div>
        </div>

        <!-- Only the expired sign-in has an action; see the note above. -->
        <button
          v-if="state === 'access-expired'"
          type="button"
          data-testid="api-notice-signin"
          class="inline-flex min-h-11 w-full shrink-0 items-center justify-center gap-2 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground shadow transition-colors hover:bg-primary/90 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:w-auto"
          @click="signInAgain"
        >
          <Icon name="lucide:log-in" class="h-4 w-4" aria-hidden="true" />
          Sign in again
        </button>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.api-notice-enter-active,
.api-notice-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}
.api-notice-enter-from,
.api-notice-leave-to {
  opacity: 0;
  transform: translateY(-0.5rem);
}
</style>
