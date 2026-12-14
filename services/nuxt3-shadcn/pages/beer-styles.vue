<script setup lang="ts">
/**
 * Beer Styles Parent Layout
 * 
 * This is the parent layout for all beer-styles nested routes.
 * Uses <NuxtPage /> to render nested child routes:
 * - /beer-styles → renders index.vue (style browser with cards)
 * - /beer-styles/:id → renders [id].vue (style detail page)
 */

definePageMeta({
  layout: 'default'
})
</script>

<template>
  <!-- Render nested child routes -->
  <NuxtPage />
</template>
