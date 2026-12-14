<script setup lang="ts">
/**
 * Match All, with its threshold (#607 item 4). Match All links many of a
 * supplier's products to library items in one go, so it asks first, and says
 * from what confidence a match is linked without review. The route took that
 * as `auto_link_threshold` all along; the app never sent one, so it was
 * always 90.
 *
 * Opened by the Match All buttons of the supplier's products dialog
 * (pages/suppliers.vue) and of the product catalog (pages/products). The
 * page runs the match on `confirm` and says what it did in a toast.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  MATCH_ALL_DEFAULT_THRESHOLD,
  MATCH_ALL_MIN_THRESHOLD,
  parseMatchAllThreshold,
} from '@/composables/supplierPage'

const open = defineModel<boolean>('open', { default: false })
defineProps<{ supplierName?: string; matching: boolean }>()
const emit = defineEmits<{ confirm: [threshold: number] }>()

// Each opening starts at the default: a lower threshold is a one-off choice.
const typed = ref<string | number>(MATCH_ALL_DEFAULT_THRESHOLD)
watch(open, (isOpen) => {
  if (isOpen) typed.value = MATCH_ALL_DEFAULT_THRESHOLD
})

const threshold = computed(() => parseMatchAllThreshold(typed.value))

const run = () => {
  if (threshold.value === null) return
  emit('confirm', threshold.value)
  open.value = false
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md" data-testid="match-all-dialog">
      <DialogHeader>
        <DialogTitle>Match All</DialogTitle>
        <DialogDescription>
          Compares each of {{ supplierName || 'the supplier' }}'s unlinked products with the ingredient library.
        </DialogDescription>
      </DialogHeader>

      <form class="space-y-2" @submit.prevent="run">
        <Label for="match-all-threshold">Link automatically from</Label>
        <div class="flex items-center gap-2">
          <Input
            id="match-all-threshold" v-model="typed" type="number" inputmode="decimal"
            :min="MATCH_ALL_MIN_THRESHOLD" max="100" step="1" class="w-24"
            :aria-invalid="threshold === null" aria-describedby="match-all-threshold-help" />
          <span class="text-sm text-muted-foreground">% confidence</span>
        </div>
        <p
          id="match-all-threshold-help" class="text-sm"
          :class="threshold === null ? 'text-destructive' : 'text-muted-foreground'">
          <template v-if="threshold === null">
            Enter a number from {{ MATCH_ALL_MIN_THRESHOLD }} to 100.
          </template>
          <template v-else>
            A match this sure or more is linked. One from {{ MATCH_ALL_MIN_THRESHOLD }}% up to it is
            left for you to review, and anything lower counts as no match. Default
            {{ MATCH_ALL_DEFAULT_THRESHOLD }}%.
          </template>
        </p>
      </form>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="matching || threshold === null" data-testid="match-all-run" @click="run">
          <Icon name="lucide:link" class="w-4 h-4 mr-2" />
          Match All
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
