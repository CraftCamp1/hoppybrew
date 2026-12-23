<script setup lang="ts">
/** The flavours a recipe should give; its ingredients are all it needs. */
import { computed } from 'vue'
import ExpectedFlavours from '@/components/flavour/ExpectedFlavours.vue'
import { recipeFlavourInput } from '@/lib/flavours/expected'
import type { Recipe } from '@/types/recipe'

const props = defineProps<{ recipe: Recipe }>()
const input = computed(() => recipeFlavourInput(props.recipe))
</script>

<template>
  <ExpectedFlavours :input="input" />
</template>
