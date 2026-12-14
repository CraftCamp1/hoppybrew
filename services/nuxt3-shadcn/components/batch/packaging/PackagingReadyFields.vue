<script setup lang="ts">
/**
 * The ready-to-drink date with its suggestion line, and the note. Extracted
 * from BatchPackagingSheet.vue (#66). Editing the date by hand is reported
 * up (`touch-ready-date`): from then on the sheet stops moving it with the
 * packaging date and the method.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import type { PackagingForm } from '@/composables/packagingSheet'

defineProps<{
  form: PackagingForm
  readyDateHint: string
}>()

const emit = defineEmits<{ 'touch-ready-date': [] }>()
</script>

<template>
  <!-- Ready to drink ------------------------------------------------ -->
  <div class="space-y-2">
    <Label for="pkg-ready-date">Ready to drink</Label>
    <Input
      id="pkg-ready-date"
      v-model="form.ready_to_drink_date"
      type="date"
      class="h-11"
      @update:model-value="emit('touch-ready-date')"
    />
    <p class="text-xs text-muted-foreground">
      {{ readyDateHint }}
    </p>
  </div>

  <div class="space-y-2">
    <Label for="pkg-notes">Note</Label>
    <Textarea
      id="pkg-notes"
      v-model="form.notes"
      rows="3"
      placeholder="Anything worth remembering about this packaging run"
    />
  </div>
</template>
