<script setup lang="ts">
/**
 * The stock count's "Continue your count?" card, shown when an unfinished
 * count is found in this browser. Extracted from pages/inventory/count.vue
 * (#66).
 */
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { plural } from '@/lib/plural'

defineProps<{ count: number; when: string }>()
const emit = defineEmits<{ continue: []; discard: [] }>()
</script>

<template>
  <Card data-testid="count-resume">
    <CardHeader>
      <CardTitle class="text-lg">Continue your count?</CardTitle>
    </CardHeader>
    <CardContent class="space-y-4">
      <p class="text-sm">
        You have an unfinished count with
        <strong>{{ plural(count, 'item') }}</strong> counted<span v-if="when">, last changed {{ when }}</span>. Nothing from it has been saved to the inventory yet.
      </p>
      <div class="grid gap-2 sm:grid-cols-2">
        <Button class="h-11" data-testid="count-resume-continue" @click="emit('continue')">Continue counting</Button>
        <Button class="h-11" variant="outline" data-testid="count-resume-discard" @click="emit('discard')">Discard and start again</Button>
      </div>
    </CardContent>
  </Card>
</template>
