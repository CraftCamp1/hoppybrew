<script setup lang="ts">
/**
 * The app's own "Are you sure?" (#709), in place of the browser's
 * `confirm()`. The browser's box ignores dark mode, looks foreign on a phone
 * and can be switched off by the browser for the whole site.
 *
 * Put one `<ConfirmDialog ref="confirmDialog" />` in the component and ask
 * from code:
 *
 *   if (!(await confirmDialog.value?.ask({ title: 'Delete this step?' })))
 *     return
 *
 * `ask` answers once the dialog has closed and focus is back on the button
 * that opened it, so the code after it runs as it did after `confirm()`:
 * focus it moves (to the next row, say) is not taken back by the dialog.
 * Cancel, Escape and a click outside answer false.
 */
import { onBeforeUnmount, ref } from 'vue'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'

export interface ConfirmRequest {
  /** The question, e.g. "Delete this step?". */
  title: string
  /** What happens, in a sentence or two. */
  description?: string
  /** The confirming button. "Delete" when not given. */
  confirmLabel?: string
  /** The confirming button is red unless this is false. */
  destructive?: boolean
}

const open = ref(false)
const request = ref<ConfirmRequest>({ title: '' })
let confirmed = false
let settle: ((ok: boolean) => void) | null = null
let opener: HTMLElement | null = null

function ask(next: ConfirmRequest): Promise<boolean> {
  // A question still open is answered no: only one is asked at a time.
  settle?.(false)
  const active = document.activeElement
  opener =
    active instanceof HTMLElement && active !== document.body ? active : null
  request.value = next
  confirmed = false
  open.value = true
  return new Promise<boolean>((resolve) => {
    settle = resolve
  })
}

function confirm() {
  confirmed = true
  open.value = false
}

// Cancel, Escape or a click outside.
function onOpenChange(value: boolean) {
  open.value = value
}

// The dialog has gone: focus back to its opener, then answer.
function onCloseAutoFocus(event: Event) {
  event.preventDefault()
  const target = opener
  opener = null
  if (target?.isConnected) target.focus()
  const done = settle
  settle = null
  done?.(confirmed)
}

onBeforeUnmount(() => {
  settle?.(false)
  settle = null
})

defineExpose({ ask })
</script>

<template>
  <AlertDialog :open="open" @update:open="onOpenChange">
    <AlertDialogContent
      data-testid="confirm-dialog"
      @close-auto-focus="onCloseAutoFocus"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>{{ request.title }}</AlertDialogTitle>
        <AlertDialogDescription v-if="request.description">
          {{ request.description }}
        </AlertDialogDescription>
      </AlertDialogHeader>
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        <Button
          :variant="request.destructive === false ? 'default' : 'destructive'"
          data-testid="confirm-dialog-confirm"
          @click="confirm"
        >
          {{ request.confirmLabel ?? 'Delete' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>
