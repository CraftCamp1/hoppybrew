<script setup lang="ts">
// Single source of truth for the app's brand lockup so the logo is identical
// everywhere it appears in full (sidebar/burger header, login page). The
// phone app bar (Sidebar/index.vue) is one 48px line and uses just the mark
// and the word, at a smaller size.
// The mark is the HoppyBrew hop icon (/hop-mark.svg: a cream hop cone on an
// amber tile, the same artwork as the home-screen and favicon icons), plus the
// "HoppyBrew" wordmark. Its source and the README emblem live in
// documents/images/brand/. lucide:hop stays the icon for hops as an ingredient.
withDefaults(defineProps<{ showName?: boolean }>(), { showName: true })
</script>

<template>
  <div class="flex items-center gap-3">
    <img src="/hop-mark.svg" alt="" class="w-10 h-10 rounded-lg shrink-0" data-testid="logo-mark">
    <div v-if="showName" class="flex flex-col">
      <span class="font-semibold text-lg leading-tight">HoppyBrew</span>
      <slot name="subtitle" />
    </div>
  </div>
</template>
