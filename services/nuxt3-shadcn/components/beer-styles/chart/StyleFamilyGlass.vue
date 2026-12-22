<script setup lang="ts">
/** A family's picture: its glass in the family's middle colour, or for ciders the drink's own icon. */
import BeerGlass from '@/components/BeerGlass.vue'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import type { StyleFamily } from '@/lib/styleFamilies'

defineProps<{ family: StyleFamily; colour: string }>()
</script>

<template>
  <span class="flex h-8 w-7 shrink-0 items-center justify-center overflow-hidden" aria-hidden="true">
    <Icon v-if="family.key === 'cider'" :name="beverageTypeDefinition('cider').icon" class="h-6 w-6 text-muted-foreground" />
    <BeerGlass v-else :glass-type="family.glass" :fill-color="colour" :size="26" />
  </span>
</template>
