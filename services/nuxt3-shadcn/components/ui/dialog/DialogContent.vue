<template>
  <DialogPortal>
    <DialogOverlay
      class="fixed inset-0 z-50 bg-black/80 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
    <!--
      Below `sm` the dialog is a bottom sheet (#303). It used to be the same
      centred box as on a desktop, with no height limit and no scrolling, so a
      form taller than a phone screen ran off both ends of it and its buttons
      could not be reached. Every `max-sm:` class below belongs to that mode;
      from `sm` up nothing here changes.

        - anchored to the bottom edge, the full width of the screen (also for a
          caller that asks for `!w-[80vw]`: the `!` variants here come later in
          the stylesheet and win);
        - never taller than the visible screen (`dvh`, so the browser's own
          bars are not counted) and scrolling inside itself;
        - `DialogFooter` sticks to the bottom of the sheet and the close button
          to the top, so both stay on screen while the content scrolls.

      For a finger (`pointer-coarse:`, at any width) the close button is at
      least 40px each way, the cross centred in it (#180, #644): it was 32px on
      a phone and 16px on a touch tablet. From `sm` up the 40px box reaches
      12px past the cross to the right and the top, so the cross itself stays
      where it was. A mouse sees none of this.

      A phone on its side (#180) is wider than `sm` but only ~390px tall, so
      it gets the centred box, which had no height limit: a form taller than
      the screen lost its title and its buttons off both edges. On a screen
      at most 500px tall the box is capped at the visible height and scrolls
      inside itself. A desktop window is taller than that and sees no change.

      The close button's rail is a zero-height first row of the sheet; with the
      sheet's 0.5rem top padding and the 1rem row gap the content still starts
      1.5rem down, exactly as `p-6` puts it on a desktop. That row is declared
      (`grid-rows-[0px]`) so that a dialog with a fixed height cannot stretch
      it along with its real rows. `top-0` is the sheet's content edge, i.e.
      below that 0.5rem of padding, which is where the rail already is.
    -->
    <DialogContent :class="cn(
      'fixed left-[50%] top-[50%] z-50 grid w-full max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%] sm:rounded-lg',
      'max-sm:bottom-0 max-sm:top-auto max-sm:translate-y-0 max-sm:!w-full max-sm:!max-w-none max-sm:max-h-[100dvh] max-sm:overflow-y-auto max-sm:overscroll-contain max-sm:scroll-pb-24 max-sm:grid-rows-[0px] max-sm:rounded-t-xl max-sm:pt-2 max-sm:data-[state=closed]:slide-out-to-bottom max-sm:data-[state=open]:slide-in-from-bottom',
      '[@media(max-height:500px)]:max-h-[100dvh] [@media(max-height:500px)]:overflow-y-auto [@media(max-height:500px)]:overscroll-contain',
      className
    )
      " v-bind="$attrs">
      <slot />
      <div
        data-dialog-close-rail
        class="sm:contents max-sm:sticky max-sm:top-0 max-sm:z-20 max-sm:order-first max-sm:h-0">
        <DialogClose
          class="absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:pointer-events-none data-[state=open]:bg-accent data-[state=open]:text-muted-foreground max-sm:-right-4 max-sm:top-0 max-sm:rounded-full max-sm:bg-background max-sm:p-2 max-sm:opacity-100 pointer-coarse:flex pointer-coarse:items-center pointer-coarse:justify-center pointer-coarse:min-h-10 pointer-coarse:min-w-10 sm:pointer-coarse:-mr-3 sm:pointer-coarse:-mt-3">
          <Icon name="lucide:x" class="h-4 w-4 max-sm:opacity-70" />
          <span class="sr-only">Close</span>
        </DialogClose>
      </div>
    </DialogContent>
  </DialogPortal>
</template>

<script setup lang="ts">
import { DialogPortal, DialogOverlay, DialogContent, DialogClose } from 'radix-vue'
import { cn } from '~/lib/utils'

interface Props {
  className?: string
}

defineProps<Props>()
</script>
