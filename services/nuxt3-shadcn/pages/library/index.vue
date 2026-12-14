<script setup lang="ts">
// The library "hub" was a low-value landing page of navigation cards (with
// hard-coded counts) that just pointed at its own sub-pages (#122). It has
// been removed; this route now redirects to the video library, the one
// library page with real content (the Recipe Collection and Articles pages
// were invented placeholders and are gone until there is real content).
// Existing links/bookmarks keep working.
definePageMeta({
  middleware() {
    return navigateTo('/library/videos', { replace: true })
  },
})
</script>

<template>
  <div />
</template>
