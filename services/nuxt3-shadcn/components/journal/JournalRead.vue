<script setup lang="ts">
/**
 * "Read the photo" in the sheet of a drink, and what was read.
 *
 * One drink: its fields next to what is in the boxes, taken one by one or all
 * the empty ones together. Several, as on a tap list: tick the ones you had,
 * and each becomes a drink of its own. Until then nothing is changed or kept.
 */
import { computed, ref, watch } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import JournalConsent from '@/components/journal/JournalConsent.vue'
import { useJournal } from '@/composables/useJournal'
import { ReadingFailed, useJournalReading } from '@/composables/useJournalReading'
import { errorMessage } from '@/lib/errors'
import type { JournalFields, JournalPhoto } from '@/lib/journal/entries'
import type { JournalForm } from '@/lib/journal/form'
import { readingLine, suggestionsFor, uploadedPhotos, type Suggestion } from '@/lib/journal/reading'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{
  photos: readonly JournalPhoto[]
  form: JournalForm
  /** Where and when this drink was: the ticked ones were there too. */
  at: Pick<JournalFields, 'place' | 'trip' | 'tasted_at'>
}>()
const emit = defineEmits<{ use: [values: Partial<JournalForm>] }>()

const { create } = useJournal()
const { enabled, connected, agreed, to, readings, added, busy, read, stop, withdraw } = useJournalReading()

/** The photo that is asked for, or whose reading is on screen. */
const current = ref<string | null>(null)
const asking = ref(false)
const failure = ref('')
const ticked = ref<number[]>([])
const adding = ref(false)

const uploaded = computed(() => uploadedPhotos(props.photos))
const target = computed(() => uploaded.value.find(({ id }) => !readings.value[id]) ?? uploaded.value[0] ?? null)
const reading = computed(() => (current.value ? readings.value[current.value] ?? null : null))
const working = computed(() => busy.value !== null && busy.value === current.value)
const number = (id: string) => props.photos.findIndex((photo) => photo.id === id) + 1
const label = computed(() => {
  if (target.value && readings.value[target.value.id]) return tx('Show what was read')
  return props.photos.length > 1 && target.value ? tx('Read photo {0}', [number(target.value.id)]) : tx('Read the photo')
})
const wait = computed(() => {
  if (!connected.value) return tx('Reading a photo needs a connection.')
  return target.value ? '' : tx('You can have it read once it is uploaded.')
})
const offered = computed(() => !working.value && !asking.value && !reading.value && (target.value !== null || uploaded.value.length < props.photos.length))

function clear() {
  asking.value = false
  failure.value = ''
  ticked.value = []
}
// Another drink. What was read on it before is shown again while it has no name.
watch(
  () => props.photos.map(({ id }) => id).join(),
  () => {
    if (props.photos.some(({ id }) => id === current.value)) return
    clear()
    const known = uploaded.value.find(({ id }) => readings.value[id] || busy.value === id)
    current.value = known && !props.form.drink_name ? known.id : null
  },
  { immediate: true }
)

async function start(photoId: string) {
  clear()
  current.value = photoId
  if (!agreed.value && !readings.value[photoId]) {
    asking.value = true
    return
  }
  try {
    await read(photoId)
  } catch (error) {
    if (current.value !== photoId) return
    // The AI was changed since: ask again instead of an error.
    if (error instanceof ReadingFailed && error.code === 'consent') asking.value = true
    else failure.value = (error as Error).message
  }
}
defineExpose({ start })

function close() {
  current.value = null
  clear()
}

// -- one drink --------------------------------------------------------------------

const single = computed(() => (reading.value?.drinks.length === 1 ? reading.value.drinks[0] : null))
const rows = computed(() => (single.value ? suggestionsFor(single.value.fields, props.form) : []))
const empty = computed(() => rows.value.filter(({ now }) => !now))
const use = (some: Suggestion[]) =>
  emit('use', Object.fromEntries(some.map(({ name, value }) => [name, value])) as Partial<JournalForm>)

// -- several ----------------------------------------------------------------------

const list = computed(() => (reading.value && reading.value.drinks.length > 1 ? reading.value.drinks : []))

const taken = computed(() => (current.value && added.value[current.value]) || [])

async function add() {
  const photoId = current.value!
  adding.value = true
  failure.value = ''
  try {
    for (const index of [...ticked.value].sort((a, b) => a - b)) {
      await create({ ...props.at, ...list.value[index].fields })
      ticked.value = ticked.value.filter((one) => one !== index)
      added.value[photoId] = [...(added.value[photoId] ?? []), index]
    }
  } catch {
    failure.value = tx('This phone could not keep them all. It may be full.')
  } finally {
    adding.value = false
  }
}

async function dontSend() {
  try {
    await withdraw()
  } catch (error) {
    failure.value = errorMessage(error, tx('That did not work. Try again.'))
  }
}
</script>

<template>
  <div v-if="enabled && photos.length" class="space-y-2" data-testid="journal-read">
    <template v-if="offered">
      <Button type="button" variant="outline" class="h-11" :disabled="!!wait || busy !== null" data-testid="journal-read-start" @click="target && start(target.id)">
        <Icon name="lucide:scan-text" class="mr-2 h-4 w-4" aria-hidden="true" />
        {{ label }}
      </Button>
      <p v-if="wait" class="text-xs text-muted-foreground" data-testid="journal-read-wait">{{ wait }}</p>
    </template>

    <JournalConsent v-if="asking" @agreed="current && start(current)" @cancel="asking = false" />

    <div v-if="working" class="flex items-center gap-3 text-sm" data-testid="journal-reading">
      <Icon name="lucide:loader-circle" class="h-5 w-5 shrink-0 animate-spin" aria-hidden="true" />
      <span class="flex-1" role="status">Reading the photo. This can take a minute.</span>
      <Button type="button" variant="outline" class="h-11" data-testid="journal-read-stop" @click="stop">Stop</Button>
    </div>

    <p v-if="failure" class="text-sm text-destructive" role="alert" data-testid="journal-read-failure">{{ failure }}</p>

    <section v-if="reading" class="space-y-3 rounded-lg border p-3" aria-label="Read on the photo" data-testid="journal-read-result">
      <div class="flex items-start gap-2">
        <div class="min-w-0 flex-1 pt-1">
          <p class="text-sm font-semibold">
            {{ list.length ? `${list.length} drinks on the photo` : rows.length || single?.label_says.length ? 'On the photo' : 'Nothing could be read' }}
          </p>
          <p class="text-xs text-muted-foreground">
            {{ list.length ? 'Tick the ones you had. Each becomes a drink of its own, with the same place, trip and date.' : rows.length ? 'The AI can misread. Take what is right.' : 'Try a sharper photo, closer to the label.' }}
          </p>
        </div>
        <Button type="button" variant="ghost" size="icon" class="h-11 w-11 shrink-0" aria-label="Close" data-testid="journal-read-close" @click="close">
          <Icon name="lucide:x" class="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>

      <template v-if="rows.length">
        <ul class="divide-y divide-border">
          <li v-for="row in rows" :key="row.name" class="flex items-center gap-2 py-1.5" :data-testid="`journal-read-${row.name}`">
            <div class="min-w-0 flex-1 text-sm">
              <span class="block text-xs text-muted-foreground">{{ row.label }}</span>
              <span class="block break-words">{{ row.value }}</span>
              <span v-if="row.now && !row.same" class="block break-words text-xs text-muted-foreground">You have: {{ row.now }}</span>
            </div>
            <span v-if="row.same" class="flex h-11 items-center gap-1 px-2 text-xs text-muted-foreground">
              <Icon name="lucide:check" class="h-4 w-4" aria-hidden="true" />
              Filled in
            </span>
            <Button v-else type="button" variant="outline" class="h-11" :aria-label="`${row.now ? 'Replace' : 'Use'} ${row.label}`" @click="use([row])">
              {{ row.now ? 'Replace' : 'Use' }}
            </Button>
          </li>
        </ul>
        <Button v-if="empty.length > 1" type="button" class="h-11 w-full sm:w-auto" data-testid="journal-read-all" @click="use(empty)">
          {{ empty.length === rows.length ? 'Use all' : `Fill in the ${empty.length} empty ones` }}
        </Button>
      </template>
      <p v-if="single?.label_says.length" class="text-sm" data-testid="journal-label-says">
        <span class="font-medium">The label says:</span> {{ single.label_says.join(', ') }}.
        <span class="text-muted-foreground">What you taste may be different.</span>
      </p>

      <template v-if="list.length">
        <ul class="max-h-80 divide-y divide-border overflow-y-auto">
          <li v-for="(drink, index) in list" :key="index">
            <label class="flex min-h-11 cursor-pointer items-center gap-3 py-1.5 text-sm">
              <Icon v-if="taken.includes(index)" name="lucide:check" class="h-5 w-5 shrink-0" aria-label="Added" />
              <input v-else v-model="ticked" type="checkbox" :value="index" :disabled="adding" class="h-5 w-5 shrink-0 rounded" data-testid="journal-read-tick">
              <span class="min-w-0">
                <span class="block break-words">{{ drink.fields.drink_name }}</span>
                <span v-if="readingLine(drink.fields)" class="block break-words text-xs text-muted-foreground">{{ readingLine(drink.fields) }}</span>
              </span>
            </label>
          </li>
        </ul>
        <p v-if="reading.more" class="text-sm" data-testid="journal-read-more">There is more on the photo than this. Take a photo of the rest to read that too.</p>
        <p v-if="taken.length" class="text-sm" role="status" data-testid="journal-read-added">{{ plural(taken.length, 'drink') }} added to your journal.</p>
        <Button type="button" class="h-11 w-full sm:w-auto" :disabled="!ticked.length || adding" data-testid="journal-read-add" @click="add">
          {{ ticked.length ? `Add ${plural(ticked.length, 'drink')}` : 'Add the ticked ones' }}
        </Button>
      </template>

      <p class="text-xs text-muted-foreground">
        Read by {{ to }}.
        <button v-if="agreed" type="button" class="underline hover:no-underline pointer-coarse:py-2" data-testid="journal-read-withdraw" @click="dontSend">Ask me again next time</button>
      </p>
    </section>
  </div>
</template>
