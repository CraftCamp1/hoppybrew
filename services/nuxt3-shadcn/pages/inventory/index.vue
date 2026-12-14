<script setup lang="ts">
// The standalone inventory "overview" duplicated the dashboard's inventory
// stat cards (#130). It has been removed; this route now redirects to the
// functional Manage Inventory page so existing links/bookmarks keep working.
definePageMeta({
  middleware() {
    return navigateTo('/inventory/manage', { replace: true })
  },
})
</script>

<template>
  <div />
</template>
