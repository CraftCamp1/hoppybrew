<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Edit Batch</DialogTitle>
        <DialogDescription>Update batch information</DialogDescription>
      </DialogHeader>

      <div class="space-y-4">
        <div>
          <label class="text-sm font-medium">Batch Name</label>
          <Input v-model="formData.batch_name" />
        </div>
        <div>
          <label class="text-sm font-medium">Brewer</label>
          <Input v-model="formData.brewer" />
        </div>
        <div>
          <label class="text-sm font-medium">Batch Size (L)</label>
          <Input v-model="formData.batch_size" type="number" min="0" step="0.1" />
          <p class="mt-1 text-xs text-muted-foreground">
            A new size scales every malt, hop and misc amount with it.
          </p>
        </div>
        <div>
          <label class="text-sm font-medium">Brew Date</label>
          <Input v-model="formData.brew_date" type="datetime-local" />
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="$emit('update:open', false)"
          >Cancel</Button
        >
        <Button :disabled="busy" @click="save">
          {{ busy ? 'Saving…' : 'Save' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { toLocalInput } from '@/composables/batchAnnotations'
import type { Batch } from '@/composables/useBatches'

const props = defineProps<{
  open: boolean
  batch: Batch | null
  /** A save is in flight: the page closes the dialog when it is done (#636). */
  busy?: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  save: [data: Partial<Batch>]
}>()

const formData = ref({
  batch_name: '',
  brewer: '',
  batch_size: 0,
  brew_date: '',
})

watch(
  () => props.batch,
  (newBatch) => {
    if (newBatch) {
      formData.value = {
        batch_name: newBatch.batch_name || '',
        brewer: newBatch.brewer || '',
        batch_size: newBatch.batch_size || 0,
        // The box is an `<input type="datetime-local">`: it shows and returns
        // local wall-clock time. It used to be filled from `toISOString()`,
        // the UTC clock, so in Central Europe a 09:00 brew read 08:00 (07:00 in
        // summer) -- and Save sent that back, moving the brew date an hour
        // earlier every time the dialog was saved, even for a renamed batch.
        // `toLocalInput` is the helper the reading and note dialogs use.
        brew_date: toLocalInput(newBatch.brew_date),
      }
    }
  },
  { immediate: true }
)

const save = () => {
  // A brew date nobody touched is left out, so the stored value keeps its
  // seconds: the box only holds minutes, and sending it back would round
  // every batch's brew date on an unrelated edit. An emptied box is left out
  // too -- the column is NOT NULL.
  const { brew_date, ...rest } = formData.value
  const untouched = brew_date === toLocalInput(props.batch?.brew_date)
  emit('save', brew_date && !untouched ? { ...rest, brew_date } : rest)
}
</script>
