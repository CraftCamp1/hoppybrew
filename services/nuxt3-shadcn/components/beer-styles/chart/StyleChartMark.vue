<script setup lang="ts">
/**
 * The mark of a recipe: a round dot for the brewer's own, a diamond for a
 * shared one. Told apart by shape first; the two colours are a pair that stays
 * apart for colour-blind readers too, in light and dark. The ring in the
 * card's colour keeps a mark visible on a bar of any beer colour.
 */
defineProps<{ mine: boolean }>()
</script>

<template>
  <span
    class="block shrink-0 ring-2 ring-card"
    :class="mine ? 'h-2.5 w-2.5 rounded-full bg-[#0d8fd1]' : 'h-[9px] w-[9px] rotate-45 rounded-[1px] bg-[#d6336c]'"
    aria-hidden="true"
  ></span>
</template>
