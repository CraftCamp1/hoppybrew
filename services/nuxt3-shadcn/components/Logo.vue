<script setup lang="ts">
// Single source of truth for the app's brand lockup so the logo is identical
// everywhere it appears in full (sidebar/burger header, login page). The
// phone app bar (Sidebar/index.vue) is one 48px line and uses the same mark
// and name at a smaller size.
// The mark is the hop mug (/logo-mark.svg: a beer mug with a hop cone on a dark
// green tile, in the bolder cut made for small sizes), plus the name in the
// logo's lettering (LogoName.vue). The sources of every size and the README
// emblem live in documents/images/brand/. lucide:hop stays the icon for hops as
// an ingredient.
withDefaults(defineProps<{ showName?: boolean }>(), { showName: true })
</script>

<template>
  <div class="flex items-center gap-3">
    <img src="/logo-mark.svg" alt="" class="w-10 h-10 rounded-lg shrink-0" data-testid="logo-mark">
    <div v-if="showName" class="flex flex-col">
      <LogoName class="h-[22px] self-start" />
      <slot name="subtitle" />
    </div>
  </div>
</template>
