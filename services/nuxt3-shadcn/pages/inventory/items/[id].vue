<script setup lang="ts">
definePageMeta({ layout: 'default' })

const route = useRoute()
const itemId = computed(() => Number(route.params.id))
</script>

<template>
  <InventoryItemDetail :item-id="itemId" />
</template>

