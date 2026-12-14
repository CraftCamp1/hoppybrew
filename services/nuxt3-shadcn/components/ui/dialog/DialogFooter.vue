<template>
  <!--
    On a phone the dialog is a sheet that scrolls (see DialogContent, #303) and
    the footer sticks to its bottom edge, so Save and Cancel are on screen
    wherever the form is scrolled to.

    `-mb-6 pb-6` moves the sheet's 1.5rem bottom padding inside the footer, so
    nothing scrolls past underneath the buttons; at rest nothing moves. A
    sticky offset is measured from the sheet's content edge, which is that
    same 1.5rem short of its real edge -- hence `-bottom-6`, not `bottom-0`.
    The margin is marked important because many dialogs put the footer inside
    a `space-y-*` form, whose own rule would otherwise reset it to zero.
    The buttons are stacked on a phone and get a gap they did not have.
  -->
  <div
    class="flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2 max-sm:sticky max-sm:-bottom-6 max-sm:z-10 max-sm:!-mb-6 max-sm:gap-2 max-sm:bg-background max-sm:pb-6 max-sm:pt-2">
    <slot />
  </div>
</template>

<script setup lang="ts"></script>
