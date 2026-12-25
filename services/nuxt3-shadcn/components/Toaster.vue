<script setup lang="ts">
/**
 * Global toast overlay. Mounted once (in app.vue) and driven by the shared
 * `useToast()` queue. Non-blocking: it renders in a fixed corner and lets
 * pointer events fall through everywhere except the toasts themselves, so the
 * rest of the UI stays interactive (UX preference: non-blocking notifications).
 */
import { useToast, type Toast, type ToastVariant } from '@/composables/useToast'
import { cn } from '@/lib/utils'

const { toasts, dismiss } = useToast()

function runAction(toast: Toast) {
  dismiss(toast.id)
  toast.action?.run()
}

const icons: Record<ToastVariant, string> = {
  success: 'lucide:circle-check',
  error: 'lucide:circle-x',
  info: 'lucide:info',
  warning: 'lucide:triangle-alert',
}

// Accent styling per variant, mirroring the existing Alert component's palette
// (destructive token for errors, yellow for warnings, primary for info).
const variantClass: Record<ToastVariant, string> = {
  success:
    'border-l-4 border-l-good [&_[data-toast-icon]]:text-good',
  error:
    'border-l-4 border-l-destructive [&_[data-toast-icon]]:text-destructive',
  info: 'border-l-4 border-l-primary [&_[data-toast-icon]]:text-primary',
  warning:
    'border-l-4 border-l-warn [&_[data-toast-icon]]:text-warn',
}

// Errors/warnings are announced assertively; success/info politely.
const roleFor = (v: ToastVariant) =>
  v === 'error' || v === 'warning' ? 'alert' : 'status'
const liveFor = (v: ToastVariant) =>
  v === 'error' || v === 'warning' ? 'assertive' : 'polite'
</script>

<template>
  <Teleport to="body">
    <div
      class="pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex flex-col items-center gap-2 p-4 sm:inset-x-auto sm:right-0 sm:items-end"
      data-testid="toaster"
    >
      <TransitionGroup name="toast">
        <div
          v-for="t in toasts"
          :key="t.id"
          :role="roleFor(t.variant)"
          :aria-live="liveFor(t.variant)"
          data-testid="toast"
          :data-variant="t.variant"
          :class="
            cn(
              'pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-lg border bg-background p-4 text-sm text-foreground shadow-lg',
              variantClass[t.variant]
            )
          "
        >
          <Icon
            :name="icons[t.variant]"
            data-toast-icon
            class="mt-0.5 h-5 w-5 shrink-0"
            aria-hidden="true"
          />
          <div class="min-w-0 flex-1">
            <p v-if="t.title" class="font-semibold">{{ t.title }}</p>
            <p class="break-words">{{ t.message }}</p>
            <button
              v-if="t.action"
              type="button"
              class="-mb-2 -ml-2 mt-1 min-h-10 min-w-10 rounded-md px-2 text-left font-medium text-primary underline underline-offset-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              data-testid="toast-action"
              @click="runAction(t)"
            >
              {{ t.action.label }}
            </button>
          </div>
          <button
            type="button"
            class="-m-2 shrink-0 rounded-md p-2 text-muted-foreground transition-colors hover:text-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Dismiss notification"
            @click="dismiss(t.id)"
          >
            <Icon name="lucide:x" class="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(0.5rem);
}
.toast-leave-active {
  position: absolute;
}
</style>
