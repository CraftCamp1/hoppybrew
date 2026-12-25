<script setup lang="ts">
/** Every address no other page has. Inside the layout, so the menu stays. */
import { tx } from '@/lib/translate'

const route = useRoute()

useHead({ title: tx('Page not found') })
</script>

<template>
  <div class="flex min-h-[70vh] items-center justify-center">
    <div class="flex max-w-md flex-col items-center gap-4 text-center">
      <BeerGlass :srm="6" :size="96" />
      <h1 class="text-2xl font-semibold">Page not found</h1>
      <p class="text-muted-foreground">
        There is nothing at <span class="break-all font-medium text-foreground">{{ route.path }}</span>.
        The link may be old, or the address has a typing mistake.
      </p>
      <Button as-child>
        <NuxtLink to="/dashboard">Go to the dashboard</NuxtLink>
      </Button>
    </div>
  </div>
</template>
