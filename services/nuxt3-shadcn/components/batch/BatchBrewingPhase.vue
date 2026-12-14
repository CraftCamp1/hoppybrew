<template>
  <div class="space-y-6">
    <!-- Guided brew-day workflow (Initialization → Mashing → Boil → Chilling → Cleaning) -->
    <BatchBrewDayWorkflow :batch="batch" @update-batch="$emit('update-batch', $event)" />

    <!-- Brew Day Header -->
    <Card>
      <CardHeader>
        <div class="flex items-center justify-between">
          <div>
            <CardTitle class="text-xl" data-testid="brew-day-title">{{ brewDayTitle }}</CardTitle>
            <CardDescription
              >Active brewing session for
              {{ batch.batch_name }}</CardDescription
            >
          </div>
          <div class="flex gap-2">
            <Button @click="$emit('start-fermentation')">
              <Icon name="mdi:flask" class="mr-2 h-4 w-4" />
              Start Fermentation
            </Button>
          </div>
        </div>
      </CardHeader>
    </Card>

    <!-- Brew Log: the batch's timeline notes (#548), the same ones the
         fermentation tracker's Notes view and chart show. It used to show
         three made-up rows on every batch and keep typed notes in memory. -->
    <Card data-testid="brew-log">
      <CardHeader>
        <CardTitle class="flex items-center gap-2">
          <Icon name="mdi:note-text" class="h-5 w-5" />
          Brew Log
        </CardTitle>
        <CardDescription>
          This batch's notes, yours and the ones HoppyBrew writes (status changes, the pitch).
          They also show on the fermentation chart.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <p v-if="loading && notes.length === 0" class="py-4 text-center text-sm text-muted-foreground">
          Loading notes…
        </p>
        <p v-else-if="loadError" class="py-2 text-sm text-red-600" data-testid="brew-log-error">
          {{ loadError }}
        </p>
        <BatchAnnotationsList
          v-if="!loading || notes.length > 0"
          :notes="notes"
          :empty-hint="loadError ? 'No notes to show.' : 'No notes yet. Add one, or type a quick note below.'"
          @add="openAdd"
          @edit="openEdit"
          @delete="remove"
        />

        <!-- Quick note: saved as a note at this moment -->
        <div class="mt-4">
          <Textarea
            v-model="quickNote"
            data-testid="brew-log-quick-note"
            placeholder="Add brew day notes..."
            class="min-h-[80px]"
            :disabled="quickNoteBusy"
            @keydown.ctrl.enter="saveQuickNote"
          />
          <p v-if="quickNoteError" class="mt-1 text-sm text-red-600" data-testid="brew-log-quick-note-error">
            {{ quickNoteError }}
          </p>
          <div class="flex justify-between mt-2">
            <p class="text-xs text-muted-foreground">Ctrl+Enter to save</p>
            <Button
              size="sm"
              data-testid="brew-log-quick-note-save"
              :disabled="!quickNote.trim() || quickNoteBusy"
              @click="saveQuickNote"
            >
              Save Note
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>

    <BatchAnnotationDialog
      v-model:open="dialog.open"
      :note="dialog.note"
      :busy="dialog.busy"
      :error="dialog.error"
      note-description="A note on this batch's timeline, shown in the Brew Log and on the fermentation chart."
      @save="save"
      @delete="remove"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onActivated, onMounted, watch } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Icon } from '#components'
import BatchAnnotationsList from '@/components/batch/BatchAnnotationsList.vue'
import BatchAnnotationDialog from '@/components/batch/BatchAnnotationDialog.vue'
import { useBrewLog } from '@/composables/useBrewLog'
import { calendarDay } from '@/composables/calendarDay'
import type { BrewDayWorkflowBatch } from '@/composables/brewDay'
import type { Batch } from '@/composables/useBatches'

const props = defineProps<{
  /** The batch page's batch; `id` as the workflow reads it, a number or a numeric string. */
  batch: BrewDayWorkflowBatch & Omit<Partial<Batch>, 'id'>
  /** Bumped by the page when it saved a note from the header menu (#550). */
  notesRevision?: number
}>()

defineEmits<{
  'start-fermentation': []
  'update-batch': [data: Partial<Batch>]
}>()

const {
  notes,
  loading,
  loadError,
  load,
  dialog,
  openAdd,
  openEdit,
  save,
  remove,
  quickNote,
  quickNoteBusy,
  quickNoteError,
  saveQuickNote,
} = useBrewLog(() => props.batch?.id)

onMounted(load)
// The page keeps this phase alive while another is shown, so a note written
// on the fermentation tracker meanwhile is fetched when it comes back. The
// first activation is the mount itself, which has just loaded.
let activated = false
onActivated(() => {
  if (activated) load()
  activated = true
})
// A note saved from the page's header menu while this phase is shown.
watch(
  () => props.notesRevision,
  () => load()
)

/**
 * "Brew Day - 06/12/2026", from the batch's brew date (#550): the day on the
 * brewer's calendar (`calendarDay`, so an imported 22:00Z brew date is not a
 * day early). It used to print today's date, whenever the page was opened.
 * `brew_date` is NOT NULL in the database, so the plain "Brew Day" only shows
 * for a batch object without a readable one -- never today's date instead.
 */
const brewDayTitle = computed(() => {
  const day = calendarDay(props.batch?.brew_date)
  if (!day) return 'Brew Day'
  const [y, m, d] = day.split('-')
  return `Brew Day - ${d}/${m}/${y}`
})
</script>
