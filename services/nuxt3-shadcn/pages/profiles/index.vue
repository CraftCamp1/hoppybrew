<script setup lang="ts">
// The profiles "hub" was a landing page of navigation cards that pointed at
// the same four profile lists the sidebar's Profiles group already opens, plus
// a Custom Styles card that led to an unfinished stub page. Each list shows
// its own count, so the hub's counts added nothing either (#122). It has been
// removed, like the inventory and library hubs before it (#130, #177); this
// route now redirects to the first profile list so existing links and
// bookmarks keep working.
definePageMeta({
  middleware() {
    return navigateTo('/profiles/equipment', { replace: true })
  },
})
</script>

<template>
  <div />
</template>
