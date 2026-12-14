<script setup lang="ts">
// "Custom Styles" never got past a placeholder that rendered the word "Hello",
// and its only way in was a card on the profiles hub, which is gone (#122).
// Beer styles live on the Beer Styles page, so an old link or bookmark to
// this address goes there instead of to a blank page.
definePageMeta({
  middleware() {
    return navigateTo('/beer-styles', { replace: true })
  },
})
</script>

<template>
  <div />
</template>
