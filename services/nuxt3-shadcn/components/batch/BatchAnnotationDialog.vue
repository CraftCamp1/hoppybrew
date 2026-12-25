<template>
  <!-- Add or change a note on the fermentation timeline (0076). Opened from
       the chart ("Add note here", time and fermenter filled in), from the
       Notes view, and from the readings table's "Hide and add a note", where
       the readings decide the time and the fermenters and only the words are
       asked for. One of HoppyBrew's own notes takes text only: its time and
       title follow the fact it records. -->
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>{{ heading }}</DialogTitle>
        <DialogDescription>{{ description }}</DialogDescription>
      </DialogHeader>

      <form class="space-y-3" data-testid="note-form" @submit.prevent="save">
        <div>
          <label for="note-title" class="text-sm font-medium">Title</label>
          <Input
            id="note-title"
            v-model="form.title"
            data-testid="note-title"
            maxlength="120"
            placeholder="Heat belt on"
            :disabled="isSystem"
          />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label for="note-kind" class="text-sm font-medium">Kind</label>
            <select
              id="note-kind"
              v-model="form.kind"
              data-testid="note-kind"
              :disabled="isSystem"
              :class="selectClass"
            >
              <option v-if="isSystem" value="auto">HoppyBrew</option>
              <option v-for="k in USER_ANNOTATION_KINDS" :key="k.key" :value="k.key">{{ k.label }}</option>
            </select>
          </div>
          <div>
            <label for="note-fermenter" class="text-sm font-medium">Fermenter</label>
            <select
              id="note-fermenter"
              v-model="form.device"
              data-testid="note-fermenter"
              :disabled="isSystem || mode === 'hide'"
              :class="selectClass"
            >
              <option value="">Whole batch</option>
              <option v-for="d in devices" :key="d.id" :value="String(d.id)">{{ d.name }}</option>
            </select>
          </div>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label for="note-start" class="text-sm font-medium">{{ form.end ? 'From' : 'When' }}</label>
            <Input
              id="note-start"
              v-model="form.start"
              data-testid="note-start"
              type="datetime-local"
              :disabled="isSystem || mode === 'hide'"
            />
          </div>
          <div>
            <label for="note-end" class="text-sm font-medium">Until (optional)</label>
            <Input
              id="note-end"
              v-model="form.end"
              data-testid="note-end"
              type="datetime-local"
              :disabled="isSystem || mode === 'hide'"
            />
          </div>
        </div>
        <div>
          <label for="note-body" class="text-sm font-medium">Text (optional)</label>
          <Textarea
            id="note-body"
            v-model="form.body"
            data-testid="note-body"
            rows="3"
            placeholder="A was at 17.4 °C, controller set to 19 °C"
          />
        </div>
        <p v-if="mode === 'hide'" class="text-xs text-muted-foreground" data-testid="note-hide-hint">
          The readings are hidden from the chart (they stay in the table) and the
          note covers them: one per fermenter if they come from more than one.
        </p>
        <p v-if="isSystem" class="text-xs text-muted-foreground">
          Written by HoppyBrew. Its time and title follow the batch; add your own
          text, or delete it to hide it.
        </p>
        <p v-if="error || localError" class="text-sm text-destructive" data-testid="note-error">{{ error || localError }}</p>

        <DialogFooter class="gap-2 sm:justify-between">
          <Button
            v-if="note"
            type="button"
            variant="destructive"
            data-testid="note-delete"
            :disabled="busy"
            @click="emit('delete', note)"
          >
            <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
            Delete
          </Button>
          <span v-else></span>
          <div class="flex gap-2">
            <Button type="button" variant="outline" @click="emit('update:open', false)">Cancel</Button>
            <Button type="submit" data-testid="note-save" :disabled="busy">
              {{ mode === 'hide' ? 'Hide and save note' : note ? 'Update' : 'Save' }}
            </Button>
          </div>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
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
import { Textarea } from '@/components/ui/textarea'
import {
  USER_ANNOTATION_KINDS,
  fromLocalInput,
  toLocalInput,
  type AnnotationDraft,
  type AnnotationKind,
  type AnnotationPayload,
  type BatchAnnotation,
} from '@/composables/batchAnnotations'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    open: boolean
    /** The note being changed; null for a new one. */
    note?: BatchAnnotation | null
    draft?: AnnotationDraft | null
    /** The batch's fermenters, by the device in each. */
    devices?: { id: number; name: string }[]
    /** `hide`: the readings table's "Hide and add a note". */
    mode?: 'note' | 'hide'
    busy?: boolean
    error?: string | null
    /** The dialog's sentence for a note, where it is not opened from the chart (the Brew Log). */
    noteDescription?: string | null
  }>(),
  { note: null, draft: null, devices: () => [], mode: 'note', busy: false, error: null, noteDescription: null }
)

const emit = defineEmits<{
  'update:open': [value: boolean]
  /** The payload to POST (new), PUT (changed: only what may change) or send with the hide. */
  save: [payload: AnnotationPayload]
  delete: [note: BatchAnnotation]
}>()

const selectClass =
  'flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-60'

const blank = () => ({
  title: '',
  kind: (props.mode === 'hide' ? 'action' : 'observation') as AnnotationKind,
  device: '',
  start: toLocalInput(Date.now()),
  end: '',
  body: '',
})
const form = ref(blank())
const localError = ref('')

const isSystem = computed(() => props.note?.source === 'system')

const heading = computed(() =>
  props.mode === 'hide' ? tx('Hide readings and add a note') : props.note ? tx('Edit note') : tx('Add note')
)
const description = computed(() =>
  props.mode === 'hide'
    ? tx('Say why these readings are off the chart.')
    : props.noteDescription ?? tx('A note on the fermentation timeline, shown on the chart.')
)

const fill = () => {
  localError.value = ''
  const note = props.note
  if (note) {
    form.value = {
      title: note.title,
      kind: note.kind,
      device: note.device_id != null ? String(note.device_id) : '',
      start: toLocalInput(note.starts_at),
      end: toLocalInput(note.ends_at),
      body: note.body ?? '',
    }
    return
  }
  const draft = props.draft
  form.value = {
    ...blank(),
    device: draft?.deviceId != null ? String(draft.deviceId) : '',
    start: draft ? toLocalInput(draft.startsAt) : toLocalInput(Date.now()),
    end: draft?.endsAt != null ? toLocalInput(draft.endsAt) : '',
  }
}

// Fresh each time it opens, from whatever it was opened for.
watch(
  () => props.open,
  (open) => {
    if (open) fill()
  },
  { immediate: true }
)

const save = () => {
  if (isSystem.value) {
    emit('save', { body: form.value.body.trim() || null })
    return
  }
  if (!form.value.title.trim()) {
    localError.value = tx('Give the note a title.')
    return
  }
  if (props.mode !== 'hide' && !fromLocalInput(form.value.start)) {
    localError.value = tx('Say when it happened.')
    return
  }
  localError.value = ''
  const payload: AnnotationPayload = {
    title: form.value.title.trim(),
    kind: form.value.kind as AnnotationPayload['kind'],
    body: form.value.body.trim() || null,
  }
  if (props.mode !== 'hide') {
    payload.starts_at = fromLocalInput(form.value.start) ?? undefined
    payload.ends_at = fromLocalInput(form.value.end)
    payload.device_id = form.value.device ? Number(form.value.device) : null
  }
  emit('save', payload)
}
</script>
