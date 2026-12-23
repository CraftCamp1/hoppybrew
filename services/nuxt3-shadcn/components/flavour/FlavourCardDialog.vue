<script setup lang="ts">
/**
 * A flavour's card over the page: a sheet on a phone, a box on a desktop.
 * `v-model:flavour` is the key shown, null when closed; a link inside the card
 * moves it to the next flavour. The slot, above the card, gets the flavour
 * shown: what the page knows about it here ("Why expected here").
 */
import { computed, nextTick, ref, watch } from 'vue'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import FlavourCard from '@/components/flavour/FlavourCard.vue'
import { useDialogFocusReturn } from '@/composables/useDialogFocusReturn'
import { flavourByKey } from '@/lib/flavours'

const key = defineModel<string | null>('flavour', { default: null })
const flavour = computed(() => flavourByKey(key.value))

const { rememberOpener, returnFocus } = useDialogFocusReturn()
const top = ref<HTMLElement | null>(null)
watch(
  key,
  async (now, before) => {
    if (now && !before) rememberOpener()
    // The next card starts at its top, not where the last one was scrolled to.
    if (now && before) {
      await nextTick()
      top.value?.scrollIntoView?.({ block: 'end' })
    }
  },
  { flush: 'sync', immediate: true }
)
</script>

<template>
  <Dialog :open="!!flavour" @update:open="(open: boolean) => { if (!open) key = null }">
    <DialogContent
      v-if="flavour"
      class="sm:max-h-[90dvh] sm:max-w-xl sm:overflow-y-auto"
      data-testid="flavour-dialog"
      @close-auto-focus="returnFocus"
    >
      <DialogHeader>
        <span ref="top" class="block h-0" aria-hidden="true" />
        <DialogTitle>{{ flavour.name }}</DialogTitle>
        <DialogDescription class="sr-only">What this flavour is, where it comes from and what to do about it.</DialogDescription>
      </DialogHeader>
      <slot :flavour="flavour" />
      <FlavourCard :flavour="flavour" @open="key = $event" />
    </DialogContent>
  </Dialog>
</template>
