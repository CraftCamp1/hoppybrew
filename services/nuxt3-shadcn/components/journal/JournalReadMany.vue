<script setup lang="ts">
/**
 * After a trip: read the photos of all drinks without a name, one by one, and
 * then say which readings are right. Says first how many photos go out, and
 * never sends more than are left of today's questions. Only empty fields are
 * filled in, and only for the ticked drinks.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import JournalConsent from '@/components/journal/JournalConsent.vue'
import JournalPhotoImage from '@/components/journal/JournalPhotoImage.vue'
import { useJournal } from '@/composables/useJournal'
import { ReadingFailed, useJournalReading } from '@/composables/useJournalReading'
import type { JournalEntry, JournalPhoto } from '@/lib/journal/entries'
import { fillsIn, readingLine, toRead, type PhotoReading } from '@/lib/journal/reading'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{ open: boolean; entries: readonly JournalEntry[] }>()
const emit = defineEmits<{
  close: []
  /** This one needs a choice: open it. */
  choose: [id: string]
  /** So many drinks got their fields. */
  filled: [count: number]
}>()

const { entries: all, save } = useJournal()
const { agreed, to, left, readings, read, stop } = useJournalReading()

interface Row {
  id: string
  photo: JournalPhoto
  reading: PhotoReading | null
  problem: string
}

const rows = ref<Row[]>([])
const step = ref<'before' | 'consent' | 'reading' | 'after'>('before')
const done = ref(0)
const planned = ref(0)
const ticked = ref<string[]>([])
const failure = ref('')
let halted = true

watch(() => props.open, (open) => {
  halt()
  if (!open) return
  rows.value = toRead(props.entries).map(({ entry, photo }) => ({ id: entry.id, photo, reading: readings.value[photo.id] ?? null, problem: '' }))
  step.value = 'before'
  failure.value = ''
  ticked.value = []
}, { immediate: true })
onBeforeUnmount(halt)

const unread = computed(() => rows.value.filter(({ reading }) => !reading))
/** So many photos go out: what is not read yet, as far as today's questions go. */
const going = computed(() => Math.min(unread.value.length, left.value))

async function start() {
  if (going.value && !agreed.value) {
    step.value = 'consent'
    return
  }
  step.value = 'reading'
  halted = false
  done.value = 0
  const queue = unread.value.slice(0, going.value)
  planned.value = queue.length
  for (const row of queue) {
    if (halted) break
    try {
      row.reading = await read(row.photo.id)
    } catch (error) {
      if (!(error instanceof ReadingFailed) || !error.onlyThisOne) {
        // The next one would fare the same.
        failure.value = (error as Error).message
        break
      }
      row.problem = error.message
    }
    done.value += 1
  }
  halted = true
  if (!props.open) return
  ticked.value = rows.value.filter((row) => useful(row)).map(({ id }) => id)
  step.value = 'after'
}

/** A reading that somebody started elsewhere is left alone. */
function halt() {
  if (!halted) stop()
  halted = true
}

/** The one drink on it, when there is one with something to fill in. */
const fieldsOf = ({ reading }: Row) => (reading?.drinks.length === 1 ? reading.drinks[0].fields : null)
const useful = (row: Row) => Object.keys(fieldsOf(row) ?? {}).length > 0
const shown = computed(() => rows.value.filter(({ reading, problem }) => reading || problem))

async function fill() {
  let filled = 0
  try {
    for (const row of rows.value) {
      // As it is now: it may have been filled in on another device meanwhile.
      const entry = all.value.find(({ id }) => id === row.id)
      const fields = fieldsOf(row)
      if (!entry || !fields || !ticked.value.includes(row.id)) continue
      await save(row.id, fillsIn(fields, entry))
      filled += 1
    }
  } catch {
    failure.value = tx('This phone could not keep them all. It may be full.')
    return
  }
  emit('filled', filled)
  emit('close')
}
</script>

<template>
  <AlertDialog :open="open" @update:open="(value: boolean) => { if (!value) emit('close') }">
    <AlertDialogContent class="max-h-[90dvh] overflow-y-auto" data-testid="journal-read-many">
      <AlertDialogHeader>
        <AlertDialogTitle>{{ step === 'after' ? 'Is this right?' : 'Read the photos' }}</AlertDialogTitle>
        <AlertDialogDescription v-if="step === 'before'">
          {{ rows.length === 1 ? '1 drink has a photo and no name yet.' : `${rows.length} drinks have a photo and no name yet.` }}
        </AlertDialogDescription>
        <AlertDialogDescription v-else-if="step === 'after'">
          {{ shown.some(useful) ? 'The AI can misread. Untick what is wrong. Only empty fields are filled in.' : shown.length ? 'There is nothing to fill in.' : 'No photo was read.' }}
        </AlertDialogDescription>
        <AlertDialogDescription v-else class="sr-only">Reading the photos of drinks without a name.</AlertDialogDescription>
      </AlertDialogHeader>

      <template v-if="step === 'before'">
        <p v-if="!left" class="text-sm" data-testid="journal-many-none">You have no AI questions left today. The photos can be read tomorrow.</p>
        <p v-else class="text-sm" data-testid="journal-many-count">
          {{ going === 1 ? `1 photo goes to ${to}, one of each drink.` : `${going} photos go to ${to}, one of each drink.` }}
          {{ left === 1 ? 'You have 1 AI question left today' : `You have ${left} AI questions left today` }}{{ going < unread.length ? ', so the rest can be read tomorrow' : '' }}.
        </p>
        <div class="flex gap-2 sm:justify-end">
          <Button type="button" variant="outline" class="h-11 flex-1 sm:flex-none" @click="emit('close')">Cancel</Button>
          <Button type="button" class="h-11 flex-1 sm:flex-none" :disabled="!going" data-testid="journal-many-start" @click="start">Read {{ plural(going, 'photo') }}</Button>
        </div>
      </template>

      <JournalConsent v-else-if="step === 'consent'" @agreed="start" @cancel="step = 'before'" />

      <template v-else-if="step === 'reading'">
        <p class="text-sm" role="status" data-testid="journal-many-progress">Reading photo {{ Math.min(done + 1, planned) }} of {{ planned }}. Keep the app open.</p>
        <div class="h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true">
          <div class="h-full bg-primary transition-[width]" :style="{ width: `${(100 * done) / (planned || 1)}%` }" />
        </div>
        <div class="flex sm:justify-end">
          <Button type="button" variant="outline" class="h-11 flex-1 sm:flex-none" data-testid="journal-many-stop" @click="halt">Stop here</Button>
        </div>
      </template>

      <template v-else>
        <p v-if="failure" class="text-sm text-destructive" role="alert" data-testid="journal-many-failure">{{ failure }}</p>
        <ul v-if="shown.length" class="divide-y divide-border">
          <li v-for="row in shown" :key="row.id" data-testid="journal-many-row">
            <component :is="useful(row) ? 'label' : 'div'" class="flex min-h-16 items-center gap-3 py-2 text-sm">
              <input v-if="useful(row)" v-model="ticked" type="checkbox" :value="row.id" class="h-5 w-5 shrink-0 rounded">
              <JournalPhotoImage :photo="row.photo" alt="" class="h-14 w-14 shrink-0 rounded-md" />
              <span v-if="useful(row)" class="min-w-0 flex-1">
                <span class="block break-words font-medium">{{ fieldsOf(row)?.drink_name ?? 'No name on it' }}</span>
                <span class="block break-words text-xs text-muted-foreground">{{ readingLine(fieldsOf(row)!) }}</span>
              </span>
              <template v-else-if="row.reading && row.reading.drinks.length > 1">
                <span class="min-w-0 flex-1">{{ row.reading.drinks.length }} drinks on this photo.</span>
                <Button type="button" variant="outline" class="h-11" @click="emit('choose', row.id)">Choose</Button>
              </template>
              <span v-else class="min-w-0 flex-1 text-muted-foreground">{{ row.problem || 'Nothing could be read.' }}</span>
            </component>
          </li>
        </ul>
        <div class="flex gap-2 sm:justify-end">
          <Button type="button" variant="outline" class="h-11 flex-1 sm:flex-none" @click="emit('close')">{{ shown.some(useful) ? 'Cancel' : 'Close' }}</Button>
          <Button v-if="shown.some(useful)" type="button" class="h-11 flex-1 sm:flex-none" :disabled="!ticked.length" data-testid="journal-many-fill" @click="fill">Fill in {{ plural(ticked.length, 'drink') }}</Button>
        </div>
      </template>
    </AlertDialogContent>
  </AlertDialog>
</template>
