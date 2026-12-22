<script setup lang="ts">
// The library "hub" was a low-value landing page of navigation cards (with
// hard-coded counts) that just pointed at its own sub-pages (#122). It has
// been removed; this route redirects to the video library. The other library
// page, Shared Recipes, is not the landing page: opening it makes the server
// contact the public collection, which should be a choice.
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
