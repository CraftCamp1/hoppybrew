/**
 * Toast notifications
 *
 * A tiny, dependency-free toast system that gives the app a single user-facing
 * error/success surface (FRONTEND_ARCHITECTURE.md requires graceful error
 * handling). The queue lives at module scope so every caller shares one list:
 *   - the `toast.client.ts` plugin exposes it as `useNuxtApp().$toast`
 *     (the `$toast` convention already sprinkled across the pages),
 *   - `useApi` emits an error toast by default when a mutation fails,
 *   - `<Toaster />` (mounted once in `app.vue`) renders it.
 *
 * Toasts are intentionally non-blocking (rendered in a corner overlay, the rest
 * of the UI stays interactive).
 */
import { ref } from 'vue'
import type { Ref } from 'vue'

export type ToastVariant = 'success' | 'error' | 'info' | 'warning'

/** One thing to press on a toast ("Undo"); pressing it dismisses the toast. */
export interface ToastAction {
  label: string
  run: () => void
}

export interface Toast {
  id: number
  message: string
  title?: string
  variant: ToastVariant
  /** ms until auto-dismiss; 0 keeps it until dismissed manually. */
  duration: number
  action?: ToastAction
}

export interface ToastOptions {
  title?: string
  /** Override the auto-dismiss delay (ms); pass 0 to make it sticky. */
  duration?: number
  action?: ToastAction
}

/**
 * The surface callers use. `success`/`error` match the ad-hoc `ToastApi` type
 * that several pages already declare locally for `$toast`, so wiring the plugin
 * up makes all of those existing (previously dead) calls light up.
 */
export interface ToastApi {
  success: (message: string, options?: ToastOptions) => number
  error: (message: string, options?: ToastOptions) => number
  info: (message: string, options?: ToastOptions) => number
  warning: (message: string, options?: ToastOptions) => number
  show: (message: string, variant?: ToastVariant, options?: ToastOptions) => number
  dismiss: (id: number) => void
  clear: () => void
  toasts: Ref<Toast[]>
}

// Shared singleton state — one queue for the whole app.
const toasts = ref<Toast[]>([])
const timers = new Map<number, ReturnType<typeof setTimeout>>()
let seq = 0

const DEFAULT_DURATION = 5000
// Errors stay a little longer so the user can actually read them.
const ERROR_DURATION = 8000
// Cap the queue so a burst (e.g. a failed import loop) can't stack forever.
const MAX_TOASTS = 5

function clearTimer(id: number) {
  const t = timers.get(id)
  if (t) {
    clearTimeout(t)
    timers.delete(id)
  }
}

function dismiss(id: number) {
  clearTimer(id)
  const i = toasts.value.findIndex((t) => t.id === id)
  if (i !== -1) toasts.value.splice(i, 1)
}

function clear() {
  for (const id of timers.keys()) clearTimeout(id)
  timers.clear()
  toasts.value = []
}

function show(
  message: string,
  variant: ToastVariant = 'info',
  options: ToastOptions = {}
): number {
  const id = ++seq
  const duration =
    options.duration ??
    (variant === 'error' ? ERROR_DURATION : DEFAULT_DURATION)

  toasts.value.push({
    id,
    message,
    title: options.title,
    variant,
    duration,
    ...(options.action ? { action: options.action } : {}),
  })

  // Drop the oldest if we exceed the cap.
  while (toasts.value.length > MAX_TOASTS) {
    const dropped = toasts.value.shift()
    if (dropped) clearTimer(dropped.id)
  }

  // Auto-dismiss only in the browser; on the server (or in a non-DOM test)
  // there is nothing to render and no timer to run.
  if (duration > 0 && typeof setTimeout !== 'undefined') {
    timers.set(
      id,
      setTimeout(() => dismiss(id), duration)
    )
  }

  return id
}

const api: ToastApi = {
  success: (message, options) => show(message, 'success', options),
  error: (message, options) => show(message, 'error', options),
  info: (message, options) => show(message, 'info', options),
  warning: (message, options) => show(message, 'warning', options),
  show,
  dismiss,
  clear,
  toasts,
}

export function useToast(): ToastApi {
  return api
}
