<template>
  <!-- The Notes view: every note on the batch's fermentation timeline (0076),
       oldest first, compact -- one line each, the text under it. Filter by
       fermenter and kind; change or delete from the row. The same notes are
       the markers on the Trend chart. -->
  <div class="space-y-3" data-testid="notes-view">
    <div class="flex flex-wrap items-end justify-between gap-3 text-sm">
      <div class="flex flex-wrap items-end gap-3">
        <div v-if="!plain">
          <label for="notes-fermenter" class="block text-xs text-muted-foreground">Fermenter</label>
          <select
            id="notes-fermenter"
            v-model="filter.fermenter"
            data-testid="notes-fermenter-filter"
            class="h-9 rounded-md border border-input bg-card dark:bg-secondary px-2 text-sm"
          >
            <option value="all">All</option>
            <option value="batch">Whole batch</option>
            <option v-for="f in fermenters" :key="f.key" :value="f.key">{{ f.name }}</option>
          </select>
        </div>
        <div>
          <label for="notes-kind" class="block text-xs text-muted-foreground">Kind</label>
          <select
            id="notes-kind"
            v-model="filter.kind"
            data-testid="notes-kind-filter"
            class="h-9 rounded-md border border-input bg-card dark:bg-secondary px-2 text-sm"
          >
            <option value="all">All</option>
            <option v-for="k in ANNOTATION_KINDS" :key="k.key" :value="k.key">{{ k.label }}</option>
          </select>
        </div>
      </div>
      <Button v-if="!readOnly" size="sm" data-testid="notes-add" @click="emit('add')">
        <Icon name="mdi:plus" class="mr-1 h-4 w-4" />
        Add note
      </Button>
    </div>

    <!-- The Notes tab's own glyph: @nuxt/icon bundles only names it finds in
         .vue files, and the tab list lives in a .ts file. -->
    <p v-if="notes.length === 0" class="py-4 text-center text-muted-foreground" data-testid="notes-empty">
      <Icon name="mdi:note-text-outline" class="mx-auto mb-1 block h-6 w-6" />
      {{ emptyHint ?? 'No notes yet. Click the chart where something happened to add one there.' }}
    </p>
    <p v-else-if="shown.length === 0" class="py-4 text-center text-muted-foreground">
      No notes match these filters.
    </p>
    <ul v-else class="divide-y rounded-md border" data-testid="notes-list">
      <li
        v-for="note in shown"
        :key="note.id"
        class="flex items-start gap-3 p-2 text-sm"
        :data-testid="`note-row-${note.id}`"
      >
        <span
          class="mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full"
          :style="{ backgroundColor: colorOf(note) }"
          aria-hidden="true"
        ></span>
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-baseline gap-x-2">
            <span class="tabular-nums text-muted-foreground">{{ when(note) }}</span>
            <span class="font-medium" data-testid="note-row-title">{{ note.title }}</span>
            <span class="rounded bg-muted px-1.5 text-xs text-muted-foreground" data-testid="note-kind">
              {{ kindLabel(note.kind) }}
            </span>
            <span v-if="!plain" class="text-xs text-muted-foreground">{{ fermenterOf(note) }}</span>
          </div>
          <p v-if="note.body" class="whitespace-pre-line text-muted-foreground">{{ note.body }}</p>
        </div>
        <div v-if="!readOnly" class="flex shrink-0 gap-1">
          <Button
            size="sm"
            variant="ghost"
            :aria-label="`Edit note ${note.title}`"
            data-testid="note-edit"
            @click="emit('edit', note)"
          >
            <Icon name="mdi:pencil" class="h-4 w-4" />
          </Button>
          <Button
            size="sm"
            variant="ghost"
            :aria-label="`Delete note ${note.title}`"
            data-testid="note-remove"
            @click="emit('delete', note)"
          >
            <Icon name="mdi:delete" class="h-4 w-4" />
          </Button>
        </div>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  ANNOTATION_KINDS,
  filterAnnotations,
  kindLabel,
  NEUTRAL_NOTE_COLOR,
  type AnnotationFilter,
  type BatchAnnotation,
} from '@/composables/batchAnnotations'
import { tx, uiLocale } from '@/lib/translate'

const props = defineProps<{
  notes: BatchAnnotation[]
  /** Source key (`device-<id>`) -> the chart's colour for that fermenter. */
  colors?: Record<string, string>
  /** Device id (as string) -> name. */
  deviceNames?: Record<string, string>
  dark?: boolean
  /** The empty list's sentence, where there is no chart to click (the Brew Log). */
  emptyHint?: string
  /**
   * No fermenters to tell apart (the conditioning page: the beer is in kegs
   * or bottles): no fermenter filter and no fermenter on each row.
   */
  plain?: boolean
  /** Look, not change: no Add, Edit or Delete. */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  add: []
  edit: [note: BatchAnnotation]
  delete: [note: BatchAnnotation]
}>()

const filter = ref<AnnotationFilter>({ fermenter: 'all', kind: 'all' })

const shown = computed(() => filterAnnotations(props.notes, filter.value))

/** Fermenters that have notes, or are on the chart, in device-id order. */
const fermenters = computed(() => {
  const ids = new Set<number>()
  for (const n of props.notes) if (n.device_id != null) ids.add(n.device_id)
  for (const id of Object.keys(props.deviceNames ?? {})) ids.add(Number(id))
  return [...ids]
    .sort((a, b) => a - b)
    .map((id) => ({ key: `device-${id}`, name: props.deviceNames?.[String(id)] ?? tx('Device {0}', [id]) }))
})

const neutral = computed(() => (props.dark ? NEUTRAL_NOTE_COLOR.dark : NEUTRAL_NOTE_COLOR.light))
const colorOf = (note: BatchAnnotation) =>
  note.device_id == null ? neutral.value : props.colors?.[`device-${note.device_id}`] ?? neutral.value

const fermenterOf = (note: BatchAnnotation) =>
  note.device_id == null
    ? tx('Whole batch')
    : note.device_name ?? props.deviceNames?.[String(note.device_id)] ?? tx('Device {0}', [note.device_id])

const stamp = (iso: string) =>
  new Date(iso).toLocaleString(uiLocale(), {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
const when = (note: BatchAnnotation) =>
  note.ends_at ? `${stamp(note.starts_at)} – ${stamp(note.ends_at)}` : stamp(note.starts_at)
</script>
