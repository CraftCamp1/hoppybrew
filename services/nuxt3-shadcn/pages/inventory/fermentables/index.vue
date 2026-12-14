<script setup lang="ts">
definePageMeta({
  middleware: () =>
    navigateTo('/inventory/manage?category=fermentable', { replace: true }),
})
</script>

<template>
  <div class="p-6 text-center text-muted-foreground">Redirecting…</div>
</template>
