<script setup lang="ts">
/**
 * Edit and Remove for one ingredient row of a recipe block (Fermentables,
 * Hops, Yeast, Miscellaneous), shown only while the recipe is being edited by
 * someone who may change it. Always visible, not on hover: a phone has none.
 * Stacked on a phone, side by side from `sm` up, so a narrow row keeps its
 * width for the name and the amount.
 */
import { Button } from '@/components/ui/button'

const props = defineProps<{
  /** The ingredient's name, for the buttons' accessible names. */
  name?: string | null
  /** `hop-12`: what the test ids end in. */
  testId: string
}>()

const emit = defineEmits<{ edit: []; remove: [] }>()

const label = (verb: string) => `${verb} ${props.name || 'ingredient'}`
</script>

<template>
  <div class="flex flex-col sm:flex-row gap-1 flex-shrink-0">
    <Button
      variant="ghost"
      size="icon"
      class="h-10 w-10"
      :aria-label="label('Edit')"
      :title="label('Edit')"
      :data-testid="`ingredient-edit-${testId}`"
      @click="emit('edit')"
    >
      <Icon name="lucide:pencil" class="w-4 h-4" />
    </Button>
    <Button
      variant="ghost"
      size="icon"
      class="h-10 w-10 text-destructive hover:text-destructive"
      :aria-label="label('Remove')"
      :title="label('Remove')"
      :data-testid="`ingredient-remove-${testId}`"
      @click="emit('remove')"
    >
      <Icon name="lucide:trash-2" class="w-4 h-4" />
    </Button>
  </div>
</template>
