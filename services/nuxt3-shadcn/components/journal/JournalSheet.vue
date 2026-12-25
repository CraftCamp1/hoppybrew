<script setup lang="ts">
/**
 * One drink of the journal, to fill in and to look back at.
 *
 * There is no Save: what is typed is kept on this phone a fifth of a second
 * later, and at once when the app goes out of view. Somebody with a glass in
 * the other hand puts the phone away in the middle of a sentence.
 *
 * Looking at a photo and picking flavours take over the sheet, as in the
 * tasting sheet of a batch, instead of opening a second one on top of it.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Icon } from '#components'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import FlavourPicker from '@/components/flavour/FlavourPicker.vue'
import FlavourStrength from '@/components/flavour/FlavourStrength.vue'
import JournalPhotoImage from '@/components/journal/JournalPhotoImage.vue'
import JournalRead from '@/components/journal/JournalRead.vue'
import { calendarDay } from '@/composables/calendarDay'
import { useJournal } from '@/composables/useJournal'
import { useJournalReading } from '@/composables/useJournalReading'
import { flavourName } from '@/lib/flavours'
import type { FlavourStrength as Strength } from '@/lib/flavours/tasted'
import {
  DRINK_AGAIN,
  PHOTO_KINDS,
  noFields,
  saysSomething,
  type JournalEntry,
  type JournalFields,
  type PhotoKind,
} from '@/lib/journal/entries'
import { changedFields, formOf, readForm, type JournalForm } from '@/lib/journal/form'
import { tx } from '@/lib/translate'

const props = defineProps<{
  open: boolean
  /** The drink; null for a new one without a photo. */
  entry: JournalEntry | null
  /** "Saving photo 2 of 5", while it does. */
  busy: string | null
  /** The day the photo gave this drink; null when that is today or was typed. */
  dated: string | null
  /** Names used before, offered with one tap. */
  trips: readonly string[]
  places: readonly string[]
  styles: readonly string[]
}>()

const emit = defineEmits<{
  close: []
  /** A drink without a photo got its first words, and an id. */
  created: [id: string]
  /** Photos to add to this drink. */
  photos: [files: File[]]
  /** The next one, at the same place. */
  next: [at: { place: string | null; trip: string | null }]
}>()

const { save, create, setPhotoKind, removePhoto, remove, retry, waitingPicture } = useJournal()
const { enabled: canRead, connected } = useJournalReading()
const { buildUrl } = useApiConfig()

const SAVE_DELAY = 200

const form = ref<JournalForm>(formOf(noFields()))
/** What the boxes said when they were last kept. */
let before: Partial<JournalFields> = {}
let id: string | null = null
let timer: ReturnType<typeof setTimeout> | undefined
/** One save after the other, or a first word could make two drinks. */
let saving: Promise<unknown> = Promise.resolve()

const more = ref(false)
const picking = ref(false)
const confirming = ref(false)
const viewing = ref<string | null>(null)
const failure = ref<string | null>(null)
const body = ref<HTMLElement | null>(null)
const camera = ref<HTMLInputElement | null>(null)
const album = ref<HTMLInputElement | null>(null)

const today = ref('')
/** The moment behind the day in the date box, as it was when the sheet opened. */
const moment = ref<string | null>(null)
const read = computed(() => readForm(form.value, moment.value))
const photos = computed(() => props.entry?.photos ?? [])
const empty = computed(() => !saysSomething(read.value.fields, photos.value.length))
const takenOver = computed(() => picking.value || viewing.value !== null)

function start() {
  const { entry } = props
  id = entry?.id ?? null
  today.value = calendarDay(new Date()) ?? ''
  moment.value = entry ? entry.tasted_at : new Date().toISOString()
  form.value = formOf(entry ?? { ...noFields(), tasted_at: moment.value })
  before = entry ? read.value.fields : {}
  more.value = !!entry && !!(entry.brewery || entry.style || entry.abv !== null || entry.ibu !== null || entry.hops || entry.beverage_type)
  picking.value = false
  confirming.value = false
  viewing.value = null
  failure.value = null
}

// Not when a new drink gets its id: that is this sheet's own doing.
watch(
  () => [props.open, props.entry?.id ?? null] as const,
  ([open, now]) => {
    if (open && (now !== id || now === null)) start()
  },
  { immediate: true }
)
watch(() => props.open, (open) => {
  if (!open) id = null
})

async function keep() {
  clearTimeout(timer)
  timer = undefined
  if (empty.value) return
  const { fields } = read.value
  const changed = changedFields(fields, before)
  if (!Object.keys(changed).length) return
  before = { ...before, ...fields }
  try {
    if (id) return await save(id, changed)
    id = await create(fields)
    emit('created', id)
    failure.value = null
  } catch {
    before = {}
    failure.value = tx('This phone could not keep it. It may be full. Keep this page open and try again.')
  }
}
const keepNow = () => (saving = saving.then(keep))

// Not put off by the next key: somebody who types on is saved in between.
watch(form, () => {
  if (props.open) timer ??= setTimeout(keepNow, SAVE_DELAY)
}, { deep: true })
onMounted(() => {
  document.addEventListener('visibilitychange', keepNow)
  window.addEventListener('pagehide', keepNow)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', keepNow)
  window.removeEventListener('pagehide', keepNow)
  keepNow()
})

async function close() {
  await keepNow()
  if (!failure.value) emit('close')
}

// The camera opens only from the tap itself, so this does not wait.
function next() {
  keepNow()
  emit('next', { place: form.value.place.trim() || null, trip: form.value.trip.trim() || null })
}

/** On the sheet, not on its first button: that would look chosen. */
function focusSheet(event: Event) {
  event.preventDefault()
  ;(event.currentTarget as HTMLElement | null)?.focus()
}

async function top() {
  await nextTick()
  const sheet = body.value?.parentElement
  if (sheet) sheet.scrollTop = 0
}
function setPicking(on: boolean) {
  picking.value = on
  top()
}

function setStrength(key: string, strength: Strength | null) {
  form.value.flavours = form.value.flavours.map((one) => (one.key === key ? { key, strength } : one))
}
function removeFlavour(key: string) {
  form.value.flavours = form.value.flavours.filter((one) => one.key !== key)
}

// -- photos ----------------------------------------------------------------------

function chosen(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  if (files.length) emit('photos', files)
}

const kindLabel = (kind: PhotoKind) => PHOTO_KINDS.find(({ value }) => value === kind)?.label ?? tx('Other')
const viewed = computed(() => photos.value.find((photo) => photo.id === viewing.value) ?? null)
const picture = ref('')
const pictureFailed = ref(false)
const large = ref(false)
let local: string | null = null

function forgetPicture() {
  if (local) URL.revokeObjectURL(local)
  local = null
  picture.value = ''
}
onBeforeUnmount(forgetPicture)

async function view(photoId: string | null) {
  forgetPicture()
  viewing.value = photoId
  large.value = false
  pictureFailed.value = false
  top()
  if (!photoId) return
  const data = viewed.value?.thumb ? await waitingPicture(photoId) : null
  if (viewing.value !== photoId) return
  if (data) local = URL.createObjectURL(new Blob([data], { type: 'image/jpeg' }))
  picture.value = local ?? buildUrl(`/journal/photos/${photoId}/picture`)
}

/** The only thing an entry has cannot be taken out of it. */
const lastOne = computed(() => photos.value.length === 1 && !saysSomething(read.value.fields, 0))

async function dropPhoto() {
  if (!props.entry || !viewed.value) return
  // The name first, when it was only just typed: an entry is never empty.
  await keepNow()
  await removePhoto(props.entry.id, viewed.value.id)
  await view(null)
}

/** What was accepted of a reading. From here on it is as if it was typed. */
function useRead(values: Partial<JournalForm>) {
  Object.assign(form.value, values)
  if (Object.keys(values).some((name) => name !== 'drink_name')) more.value = true
}
const reader = ref<InstanceType<typeof JournalRead> | null>(null)
async function readViewed() {
  const photoId = viewing.value
  await view(null)
  if (photoId) reader.value?.start(photoId)
}

async function dropEntry() {
  clearTimeout(timer)
  timer = undefined
  if (props.entry) await remove(props.entry.id)
  id = null
  form.value = formOf(noFields())
  // Emptied, not changed: there is nothing to keep of it.
  before = read.value.fields
  emit('close')
}
</script>

<template>
  <AlertDialog :open="open" @update:open="(value: boolean) => { if (!value) close() }">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none pb-0
             grid-rows-[auto_1fr_auto] sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6 focus:outline-none"
      @open-auto-focus="focusSheet"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>{{ picking ? 'Pick flavours' : viewed ? 'Photo' : form.drink_name.trim() || 'What are you drinking?' }}</AlertDialogTitle>
        <AlertDialogDescription v-if="picking">Tick what you smell and taste. Search for a word, open a part of the list, or let a few questions help you.</AlertDialogDescription>
        <AlertDialogDescription v-else-if="viewed">Tap it to see it larger.</AlertDialogDescription>
        <AlertDialogDescription v-else>Fill in what you want, now or later. It saves by itself.</AlertDialogDescription>
      </AlertDialogHeader>

      <div ref="body" data-testid="journal-sheet">
        <FlavourPicker v-if="picking" v-model="form.flavours" class="py-4" />

        <div v-else-if="viewed" class="space-y-4 py-4" data-testid="journal-viewer">
          <div class="overflow-auto rounded-md border bg-muted" :class="large ? 'max-h-[70dvh]' : ''">
            <p v-if="pictureFailed" class="p-6 text-center text-sm text-muted-foreground">This photo is on the server. Look again when there is a connection.</p>
            <button
              v-else
              type="button"
              class="block focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              :class="large ? 'w-max' : 'w-full'"
              :aria-label="large ? 'Smaller' : 'Larger'"
              @click="large = !large"
            >
              <img v-if="picture" :src="picture" :alt="`${kindLabel(viewed.kind)} of ${form.drink_name || 'this drink'}`" :class="large ? 'max-w-none' : 'mx-auto max-h-[60dvh] max-w-full'" @error="pictureFailed = true">
            </button>
          </div>
          <div class="space-y-2">
            <p id="journal-kind" class="text-sm font-medium leading-none">What does it show?</p>
            <div class="flex flex-wrap gap-2" role="group" aria-labelledby="journal-kind">
              <Button
                v-for="{ value, label } in PHOTO_KINDS"
                :key="value"
                type="button"
                class="h-11"
                :variant="viewed.kind === value ? 'default' : 'outline'"
                :aria-pressed="viewed.kind === value"
                :data-testid="`journal-kind-${value}`"
                @click="setPhotoKind(entry!.id, viewed.id, value)"
              >
                {{ label }}
              </Button>
            </div>
          </div>
          <Button v-if="canRead && connected && !viewed.thumb && photos.length > 1" type="button" variant="outline" class="h-11 w-full sm:w-auto" data-testid="journal-read-viewed" @click="readViewed">
            <Icon name="lucide:scan-text" class="mr-2 h-4 w-4" aria-hidden="true" />
            Read this photo
          </Button>
          <p v-if="viewed.problem" class="text-sm text-destructive" role="alert">{{ viewed.problem }}</p>
          <p v-if="lastOne" class="text-sm text-muted-foreground">This is all there is of this drink. Give it a name first, or delete the drink.</p>
          <Button v-else type="button" variant="ghost" class="h-11 w-full text-destructive hover:text-destructive sm:w-auto" data-testid="journal-photo-delete" @click="dropPhoto">
            <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" aria-hidden="true" />
            Delete this photo
          </Button>
        </div>

        <div v-show="!takenOver" class="space-y-6 py-4">
          <div v-if="entry?.problem" class="space-y-2 rounded-lg border border-destructive/50 p-3 text-sm" role="alert" data-testid="journal-problem">
            <p class="font-medium text-destructive">Not uploaded: {{ entry.problem }}</p>
            <Button type="button" variant="outline" class="h-11" @click="retry(entry.id)">Try again</Button>
          </div>

          <div v-if="entry" class="space-y-2">
            <ul v-if="photos.length" class="grid grid-cols-3 gap-2 sm:grid-cols-4" aria-label="Photos">
              <li v-for="(photo, index) in photos" :key="photo.id">
                <button
                  type="button"
                  class="relative block w-full overflow-hidden rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  data-testid="journal-photo"
                  @click="view(photo.id)"
                >
                  <JournalPhotoImage :photo="photo" :alt="`Photo ${index + 1}: ${kindLabel(photo.kind)}`" class="aspect-square w-full" />
                  <span v-if="photo.kind !== 'other'" class="absolute inset-x-0 bottom-0 bg-background/80 px-1 py-0.5 text-xs">{{ kindLabel(photo.kind) }}</span>
                  <Icon v-if="photo.problem" name="lucide:circle-alert" class="absolute right-1 top-1 h-5 w-5 rounded-full bg-background text-destructive" aria-label="Not uploaded" role="img" />
                </button>
              </li>
            </ul>
            <input ref="camera" type="file" accept="image/*" capture="environment" class="sr-only" tabindex="-1" aria-hidden="true" @change="chosen">
            <input ref="album" type="file" accept="image/*" multiple class="sr-only" tabindex="-1" aria-hidden="true" data-testid="journal-more-photos" @change="chosen">
            <p v-if="busy" class="text-sm text-muted-foreground" aria-live="polite">{{ busy }}</p>
            <p v-else-if="dated" class="text-sm text-muted-foreground" data-testid="journal-dated">Dated {{ dated }}, from the photo. You can change it below.</p>
            <div class="flex gap-2">
              <Button type="button" variant="outline" class="h-11" :disabled="!!busy" @click="camera?.click()">
                <Icon name="lucide:camera" class="mr-2 h-4 w-4" aria-hidden="true" />
                Add a photo
              </Button>
              <Button type="button" variant="outline" class="h-11" :disabled="!!busy" aria-label="Add photos from this phone" @click="album?.click()">
                <Icon name="lucide:images" class="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
            <JournalRead
              ref="reader"
              :photos="photos"
              :form="form"
              :at="{ place: read.fields.place ?? null, trip: read.fields.trip ?? null, tasted_at: read.fields.tasted_at ?? null }"
              @use="useRead"
            />
          </div>

          <div class="space-y-2">
            <Label for="journal-name">Name</Label>
            <Input id="journal-name" v-model="form.drink_name" class="h-11" maxlength="200" autocomplete="off" placeholder="As on the label or the list" data-testid="journal-name" />
            <p v-if="empty" class="text-xs text-muted-foreground" data-testid="journal-empty">A name, a comment or a photo is needed to keep it.</p>
          </div>

          <div class="space-y-2">
            <p id="journal-again" class="text-sm font-medium leading-none">Drink it again?</p>
            <div class="grid grid-cols-3 gap-2" role="group" aria-labelledby="journal-again">
              <Button
                v-for="{ value, label, icon } in DRINK_AGAIN"
                :key="value"
                type="button"
                class="h-12"
                :variant="form.drink_again === value ? 'default' : 'outline'"
                :aria-pressed="form.drink_again === value"
                :data-testid="`journal-again-${value}`"
                @click="form.drink_again = form.drink_again === value ? null : value"
              >
                <Icon :name="icon" class="mr-2 h-4 w-4" aria-hidden="true" />
                {{ label }}
              </Button>
            </div>
          </div>

          <div class="space-y-2">
            <Label for="journal-notes">Comment</Label>
            <Textarea id="journal-notes" v-model="form.notes" rows="3" maxlength="10000" placeholder="What did you notice?" data-testid="journal-notes" />
          </div>

          <div class="space-y-2" data-testid="journal-flavours">
            <p class="text-sm font-medium leading-none">Flavours</p>
            <ul v-if="form.flavours.length" class="divide-y divide-border" aria-label="Flavours">
              <li v-for="tasted in form.flavours" :key="tasted.key" class="flex flex-wrap items-center gap-x-1 gap-y-1 py-1.5">
                <span class="min-w-0 flex-1 basis-24 text-sm">{{ flavourName(tasted.key) }}</span>
                <FlavourStrength :tasted="tasted" @change="setStrength(tasted.key, $event)" />
                <button
                  type="button"
                  class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-11 pointer-coarse:w-11"
                  :aria-label="`Remove ${flavourName(tasted.key)}`"
                  @click="removeFlavour(tasted.key)"
                >
                  <Icon name="lucide:x" class="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            </ul>
            <Button type="button" variant="outline" class="h-11 w-full sm:w-auto" data-testid="journal-pick" @click="setPicking(true)">
              <Icon name="lucide:chart-pie" class="mr-2 h-4 w-4" aria-hidden="true" />
              {{ form.flavours.length ? 'Change flavours' : 'Pick flavours' }}
            </Button>
          </div>

          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="journal-rating">Rating out of 100</Label>
              <Input id="journal-rating" v-model="form.rating" class="h-11" inputmode="numeric" autocomplete="off" placeholder="e.g. 81" :aria-invalid="!!read.problems.rating" data-testid="journal-rating" />
              <p v-if="read.problems.rating" class="text-xs text-destructive" role="alert">{{ read.problems.rating }}</p>
            </div>
            <div class="space-y-2">
              <Label for="journal-date">Date</Label>
              <Input id="journal-date" v-model="form.day" type="date" :max="today" class="h-11" data-testid="journal-date" />
            </div>
          </div>

          <div
            v-for="box in ([
              { name: 'place', label: 'Place', hint: 'Brewery, bar or shop', used: places },
              { name: 'trip', label: 'Trip', hint: 'A name for the whole trip', used: trips },
            ] as const)"
            :key="box.name"
            class="space-y-2"
          >
            <Label :for="`journal-${box.name}`">{{ box.label }}</Label>
            <Input :id="`journal-${box.name}`" v-model="form[box.name]" class="h-11" :maxlength="box.name === 'trip' ? 120 : 200" autocomplete="off" :placeholder="box.hint" :data-testid="`journal-${box.name}`" />
            <div v-if="!form[box.name].trim() && box.used.length" class="flex flex-wrap gap-2">
              <button
                v-for="value in box.used"
                :key="value"
                type="button"
                class="min-h-9 max-w-full truncate rounded-full border bg-card px-3 text-sm hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11"
                :data-testid="`journal-${box.name}-used`"
                @click="form[box.name] = value"
              >
                {{ value }}
              </button>
            </div>
          </div>

          <div class="space-y-4">
            <button
              type="button"
              class="flex min-h-11 w-full items-center justify-between rounded-md text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              :aria-expanded="more"
              aria-controls="journal-more"
              data-testid="journal-more"
              @click="more = !more"
            >
              Brewery, style, ABV and more
              <Icon name="lucide:chevron-down" class="h-4 w-4 transition-transform" :class="{ 'rotate-180': more }" aria-hidden="true" />
            </button>
            <div v-show="more" id="journal-more" class="space-y-4">
              <div class="grid grid-cols-2 gap-2" role="group" aria-label="Beer or cider">
                <Button
                  v-for="type in (['beer', 'cider'] as const)"
                  :key="type"
                  type="button"
                  class="h-11 capitalize"
                  :variant="form.beverage_type === type ? 'default' : 'outline'"
                  :aria-pressed="form.beverage_type === type"
                  :data-testid="`journal-type-${type}`"
                  @click="form.beverage_type = form.beverage_type === type ? null : type"
                >
                  {{ type }}
                </Button>
              </div>
              <div class="space-y-2">
                <Label for="journal-brewery">Brewery</Label>
                <Input id="journal-brewery" v-model="form.brewery" class="h-11" maxlength="200" autocomplete="off" data-testid="journal-brewery" />
              </div>
              <div class="space-y-2">
                <Label for="journal-style">Style</Label>
                <Input id="journal-style" v-model="form.style" class="h-11" maxlength="120" autocomplete="off" list="journal-styles" data-testid="journal-style" />
                <datalist id="journal-styles">
                  <option v-for="style in styles" :key="style" :value="style" />
                </datalist>
              </div>
              <div class="grid grid-cols-2 gap-4">
                <div class="space-y-2">
                  <Label for="journal-abv">ABV %</Label>
                  <Input id="journal-abv" v-model="form.abv" class="h-11" inputmode="decimal" autocomplete="off" :aria-invalid="!!read.problems.abv" data-testid="journal-abv" />
                  <p v-if="read.problems.abv" class="text-xs text-destructive" role="alert">{{ read.problems.abv }}</p>
                </div>
                <div class="space-y-2">
                  <Label for="journal-ibu">Bitterness (IBU)</Label>
                  <Input id="journal-ibu" v-model="form.ibu" class="h-11" inputmode="decimal" autocomplete="off" :aria-invalid="!!read.problems.ibu" data-testid="journal-ibu" />
                  <p v-if="read.problems.ibu" class="text-xs text-destructive" role="alert">{{ read.problems.ibu }}</p>
                </div>
              </div>
              <div class="space-y-2">
                <Label for="journal-hops">Hops</Label>
                <Input id="journal-hops" v-model="form.hops" class="h-11" maxlength="500" autocomplete="off" data-testid="journal-hops" />
              </div>
            </div>
          </div>

          <Button v-if="entry && !confirming" type="button" variant="ghost" class="h-11 w-full text-destructive hover:text-destructive sm:w-auto" data-testid="journal-delete" @click="confirming = true">
            <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" aria-hidden="true" />
            Delete this drink
          </Button>
        </div>
      </div>

      <!-- Reachable at any scroll position, as in the tasting sheet of a batch. -->
      <div class="sticky bottom-0 z-10 -mx-6 border-t border-border bg-background px-6 py-4 sm:-bottom-6 sm:-mb-6">
        <p v-if="failure" class="mb-3 text-sm text-destructive" role="alert" data-testid="journal-failure">{{ failure }}</p>
        <AlertDialogFooter v-if="picking">
          <Button type="button" class="h-11 w-full sm:w-auto" data-testid="flavours-done" @click="setPicking(false)">
            Done{{ form.flavours.length ? ` (${form.flavours.length})` : '' }}
          </Button>
        </AlertDialogFooter>
        <AlertDialogFooter v-else-if="viewed">
          <Button type="button" class="h-11 w-full sm:w-auto" data-testid="journal-viewer-back" @click="view(null)">Back to the drink</Button>
        </AlertDialogFooter>
        <template v-else-if="confirming">
          <p class="mb-3 text-sm" role="alert">{{ photos.length ? 'Delete this drink and its photos? You cannot get it back.' : 'Delete this drink? You cannot get it back.' }}</p>
          <div class="flex gap-2 sm:justify-end">
            <Button type="button" variant="outline" class="h-11 flex-1 sm:flex-none" @click="confirming = false">Keep it</Button>
            <Button type="button" variant="destructive" class="h-11 flex-1 sm:flex-none" data-testid="journal-delete-confirm" @click="dropEntry">Delete</Button>
          </div>
        </template>
        <div v-else class="flex gap-2 sm:justify-end">
          <Button v-if="entry" type="button" variant="outline" class="h-11 flex-1 sm:flex-none" :disabled="!!busy" data-testid="journal-next" @click="next">
            <Icon name="lucide:camera" class="mr-2 h-4 w-4" aria-hidden="true" />
            Next drink
          </Button>
          <Button type="button" class="h-11 flex-1 sm:flex-none" data-testid="journal-done" @click="close">Done</Button>
        </div>
      </div>
    </AlertDialogContent>
  </AlertDialog>
</template>
