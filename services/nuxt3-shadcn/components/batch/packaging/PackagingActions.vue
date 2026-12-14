<script setup lang="ts">
/**
 * The packaging sheet's sticky action bar: the server's refusal, Cancel and
 * Save. Extracted from BatchPackagingSheet.vue (#66); saving and the error
 * live in the sheet (`usePackagingSheet`).
 */
import { AlertDialogFooter } from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'

defineProps<{
  saving: boolean
  saveError: string | null
}>()

const emit = defineEmits<{ cancel: []; save: [] }>()
</script>

<template>
  <!--
    Cancel and Save, reachable at any scroll position at 390x844 -- the
    device form's failure, where they ended up below the fold with no way to get
    at them.

    Sticky inside the dialog, which is the scroll container. `-mx-6`
    cancels its side padding so the bar spans the full width; the
    background and the top border keep it readable over the inputs
    scrolling underneath.

    The dialog drops its *bottom* padding on the phone (`pb-0`, in
    BatchPackagingSheet.vue), and that is what makes this work rather than a
    cosmetic nicety. A sticky element cannot leave its containing block,
    which here is the dialog's content box: with the usual `pb-6` the bar
    comes to rest 24px above the bottom of a full-screen sheet and a sliver
    of the form shows through underneath it. `fixed` is not the answer
    either -- the dialog carries a transform, so a fixed child is positioned
    against the dialog's padding box and then scrolls away with the content.
    The padding comes back from `sm` up, where the dialog is a centred box
    and its own bottom padding is what you want below the bar.
  -->
  <div
    class="sticky bottom-0 z-10 -mx-6 border-t border-border
           bg-background px-6 py-4 sm:-mb-6"
    data-testid="packaging-actions"
  >
    <!--
      The server's own sentence lives *in* the bar, not at the end of the
      form. Below the Note it was off the bottom of a 1440x900 dialog and
      half behind the bar at 390x844 after a refused save -- shown, in the
      sense that it was in the DOM, and invisible to the person who had
      just pressed Save.
    -->
    <p
      v-if="saveError"
      class="mb-3 text-sm text-destructive"
      data-testid="packaging-error"
    >
      {{ saveError }}
    </p>
    <AlertDialogFooter class="gap-2">
      <Button
        type="button"
        variant="outline"
        class="h-11 w-full sm:w-auto"
        data-testid="packaging-cancel"
        @click="emit('cancel')"
      >
        Cancel
      </Button>
      <Button
        type="button"
        class="h-11 w-full sm:w-auto"
        :disabled="saving"
        data-testid="packaging-save"
        @click="emit('save')"
      >
        {{ saving ? 'Saving...' : 'Save packaging' }}
      </Button>
    </AlertDialogFooter>
  </div>
</template>
