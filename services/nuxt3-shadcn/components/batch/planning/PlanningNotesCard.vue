<template>
  <Card>
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2">
        <Icon name="mdi:note-text" class="h-5 w-5 text-muted-foreground" />
        Planning Notes
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Textarea
        v-model="notes"
        data-testid="batch-notes"
        :readonly="readOnly"
        placeholder="Add any planning notes, modifications, or reminders for brew day..."
        class="min-h-[100px]"
        @blur="emit('blur')"
      />
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * The batch's planning notes (#403, T8). The box's rules -- follow the saved
 * notes without eating an unsaved edit, save on blur -- are the page's
 * (`useBatchNotesBox`); this only lays the box out. Extracted from
 * BatchPlanningPhase.vue (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { Icon } from '#components'

defineProps<{ readOnly?: boolean }>()

/** The notes as typed: `v-model`, straight into the page's notes box. */
const notes = defineModel<string>({ required: true })

const emit = defineEmits<{ blur: [] }>()
</script>
