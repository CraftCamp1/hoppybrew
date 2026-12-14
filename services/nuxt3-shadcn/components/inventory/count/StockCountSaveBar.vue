<script setup lang="ts">
/**
 * The stock count's sticky save bar, always within reach of the thumb:
 * what will change, a way to the first count that is not a number, and
 * Review and save. Extracted from pages/inventory/count.vue (#66).
 */
import { Button } from '@/components/ui/button'
import type { StockCountProgress } from '@/composables/stockCount'

defineProps<{ progress: StockCountProgress; hasInvalid: boolean }>()
const emit = defineEmits<{ fix: []; review: [] }>()
</script>

<template>
  <div class="sticky bottom-0 z-20 -mx-4 mt-4 border-t border-border bg-background px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
    <button v-if="hasInvalid" type="button" class="mb-2 flex min-h-11 w-full items-center gap-2 rounded-md bg-destructive/10 px-3 text-left text-sm font-medium text-destructive" data-testid="count-fix-invalid" @click="emit('fix')">
      <Icon name="lucide:triangle-alert" class="h-4 w-4 shrink-0" />
      {{ progress.invalid === 1 ? 'One count is not a number.' : `${progress.invalid} counts are not numbers.` }} Show me
    </button>
    <div class="flex items-center justify-between gap-3">
      <p class="min-w-0 text-sm text-muted-foreground" data-testid="count-summary">
        <template v-if="progress.counted === 0">Nothing counted yet</template>
        <template v-else>
          <span class="font-medium text-foreground">{{ progress.changed }}</span> to change · <span class="font-medium text-foreground">{{ progress.same }}</span> same
        </template>
      </p>
      <Button class="h-11 shrink-0 px-4" :disabled="progress.counted === 0 || progress.invalid > 0" data-testid="count-review" @click="emit('review')">Review and save</Button>
    </div>
  </div>
</template>
