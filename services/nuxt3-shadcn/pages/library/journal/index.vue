<script setup lang="ts">
/**
 * Library - Tasting Journal: what you drank somewhere else, with photos.
 *
 * Made for a phone in one hand and for places without a connection: a photo is
 * a drink, and everything else can be added now or later. Private to the
 * person who writes it (docs/tasting-journal.md).
 *
 * `?trip=` shows one trip with its summary, `?entry=` opens a drink (`new` for
 * one without a photo), so the phone's Back button closes it.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Icon } from '#components'
import JournalAdd from '@/components/journal/JournalAdd.vue'
import JournalCard from '@/components/journal/JournalCard.vue'
import JournalReadMany from '@/components/journal/JournalReadMany.vue'
import JournalSheet from '@/components/journal/JournalSheet.vue'
import JournalStatus from '@/components/journal/JournalStatus.vue'
import JournalTrip from '@/components/journal/JournalTrip.vue'
import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAiChat } from '@/composables/useAiChat'
import { useJournal } from '@/composables/useJournal'
import { useJournalReading } from '@/composables/useJournalReading'
import { useJournalStyles } from '@/composables/useJournalStyles'
import { useToast } from '@/composables/useToast'
import { calendarDay } from '@/composables/calendarDay'
import { formatDate } from '@/lib/dates'
import { flavourName } from '@/lib/flavours'
import { DRINK_AGAIN, filterEntries, groupEntries, lastUsed, latestFirst } from '@/lib/journal/entries'
import { PhotoRefused } from '@/lib/journal/photo'
import { toRead } from '@/lib/journal/reading'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })
useHead({ title: tx('Tasting Journal') })

const { entries, loaded, owner, kept, unsaved, waiting, lastEnd, load, sync, prepare, addPhotos } = useJournal()
const { styles, loadStyles } = useJournalStyles(entries)
const { buildUrl } = useApiConfig()
const toast = useToast()

const route = useRoute()
const router = useRouter()
const inQuery = (name: string) => (typeof route.query[name] === 'string' ? (route.query[name] as string) : null)
const go = (change: Record<string, string | undefined>, how: 'push' | 'replace' = 'push') =>
  router[how]({ query: { ...route.query, ...change } })

onMounted(async () => {
  await load()
  // After the journal: signed out, any other request would leave this page.
  if (lastEnd.value === 'done') loadStyles()
})

/** The connection is back. What waits is sent by the plugin; this is for a list with nothing to send. */
function lookAgain() {
  if (loaded.value && lastEnd.value !== 'done' && !waiting.value && document.visibilityState === 'visible') sync()
}
onMounted(() => {
  window.addEventListener('online', lookAgain)
  document.addEventListener('visibilitychange', lookAgain)
})
onBeforeUnmount(() => {
  window.removeEventListener('online', lookAgain)
  document.removeEventListener('visibilitychange', lookAgain)
})

// -- the list ---------------------------------------------------------------------

const trip = computed(() => inQuery('trip'))
const inTrip = computed(() => (trip.value === null ? entries.value : entries.value.filter((entry) => entry.trip === trip.value)))

const search = ref('')
const again = ref('all')
const flavour = ref('all')
const filtering = computed(() => !!search.value.trim() || again.value !== 'all' || flavour.value !== 'all')
function clearFilters() {
  search.value = ''
  again.value = 'all'
  flavour.value = 'all'
}
const found = computed(() => filterEntries(inTrip.value, { search: search.value, again: again.value, flavour: flavour.value }))
const groups = computed(() => groupEntries(found.value))
/** The flavours there are to filter by. */
const flavours = computed(() =>
  [...new Set(inTrip.value.flatMap((entry) => entry.flavours.map(({ key }) => key)))]
    .sort((a, b) => flavourName(a).localeCompare(flavourName(b)))
)
const count = computed(() => {
  if (!entries.value.length) return undefined
  return filtering.value ? tx('{0} of {1}', [found.value.length, plural(inTrip.value.length, 'drink')]) : plural(inTrip.value.length, 'drink')
})

// -- adding -----------------------------------------------------------------------

const add = ref<InstanceType<typeof JournalAdd> | null>(null)
const busy = ref<string | null>(null)
/** Files that are no photo, or could not be read. */
const refused = ref<string[]>([])

/** A drink that got another date than today from its photo, to say so once. */
const photoDay = ref<{ entry: string; day: string } | null>(null)

const RECENT = 3 * 24 * 3_600_000
/** Where the last drink was, while it may still be the same place. */
const same = computed(() => {
  const last = latestFirst(inTrip.value)[0]
  if (!last?.tasted_at || Date.now() - Date.parse(last.tasted_at) > RECENT) return null
  return last.place || last.trip ? { place: last.place, trip: last.trip } : null
})
/** Set when "Next drink" in a sheet asks for the place of that drink. */
let nextAt: { place: string | null; trip: string | null } | null = null

/** One photo after the other: a phone has not the memory for all at once. */
async function addFiles(files: File[], how: { to?: string; keep?: boolean; each?: boolean }) {
  // A trip that is on screen is where a new drink belongs.
  const fields = { ...(how.keep ? nextAt ?? same.value : null), ...(trip.value && !how.keep ? { trip: trip.value } : null) }
  nextAt = null
  refused.value = []
  const added: string[] = []
  const otherDays = new Set<string>()
  let entry = how.to ?? null
  for (const [index, file] of files.entries()) {
    busy.value = files.length > 1 ? tx('Saving photo {0} of {1}', [index + 1, files.length]) : tx('Saving the photo')
    try {
      const photo = await prepare(file)
      const day = calendarDay(photo.takenAt)
      if (day && day !== calendarDay(new Date()) && !how.to) otherDays.add(day)
      const id = await addPhotos(how.each ? null : entry, [photo], fields)
      if (!how.each) entry = id
      if (!added.includes(id)) added.push(id)
    } catch (error) {
      const why = error instanceof PhotoRefused ? error.message : tx('This photo could not be added.')
      refused.value = [...refused.value, files.length > 1 ? `${file.name}: ${why}` : why]
    }
  }
  busy.value = null
  // One there was no room for is not in the list; its warning is on the page.
  if (how.to || !added.some((id) => entries.value.some((one) => one.id === id))) return
  if (added.length === 1) {
    photoDay.value = otherDays.size ? { entry: added[0], day: formatDate([...otherDays][0]) } : null
    await go({ entry: added[0] }, opened.value ? 'replace' : 'push')
  } else {
    toast.success(otherDays.size ? tx('{0} added, dated from the photos.', [plural(added.length, 'drink')]) : tx('{0} added.', [plural(added.length, 'drink')]))
  }
}

// -- one drink ---------------------------------------------------------------------

const opened = computed(() => inQuery('entry'))
const entry = computed(() => entries.value.find((one) => one.id === opened.value) ?? null)
const sheetOpen = computed(() => loaded.value && (opened.value === 'new' ? owner.value !== null : entry.value !== null))

function close() {
  photoDay.value = null
  go({ entry: undefined }, 'replace')
}
function next(at: { place: string | null; trip: string | null }) {
  nextAt = at
  add.value?.take(true)
}

const trips = computed(() => lastUsed(entries.value, 'trip'))
const places = computed(() => lastUsed(entries.value, 'place'))

// -- the AI, where there is one ------------------------------------------------------

const { enabled: hasAi, connected, readings } = useJournalReading()
const ai = useAiChat()
const readingMany = ref(false)
/** Drinks with a photo to read. One alone is read in its own sheet. */
const unnamed = computed(() =>
  hasAi.value && connected.value ? toRead(inTrip.value).filter(({ photo }) => !readings.value[photo.id]).length : 0
)

/** Into the question box, not sent: it can be changed first, and nothing leaves by itself. */
function askForRecipe() {
  ai.newChat()
  ai.draft.value = tx('Suggest a recipe based on what I liked on my trip "{0}". Look in my Tasting Journal.', [trip.value])
  ai.open.value = true
}

// A photo that is only in this page's memory is lost when it closes.
const atRisk = computed(() => unsaved.value.length > 0 || !!busy.value || (!kept.value && waiting.value > 0))
const warn = (event: BeforeUnloadEvent) => event.preventDefault()
watch(atRisk, (risk) => {
  if (risk) window.addEventListener('beforeunload', warn)
  else window.removeEventListener('beforeunload', warn)
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', warn))

const exportUrl = computed(
  () => buildUrl('/journal/export') + (trip.value ? `?trip=${encodeURIComponent(trip.value)}` : '')
)
</script>

<template>
  <ListPage
    :title="trip ?? 'Tasting Journal'"
    :icon="trip ? 'lucide:map-pin' : 'lucide:notebook-pen'"
    :description="trip || entries.length ? undefined : 'Beers and ciders you try somewhere else. Only you can see this.'"
    :count="trip ? undefined : count"
    :loading="!loaded"
    loading-label="Opening your journal…"
    :empty="inTrip.length === 0"
    :no-matches="found.length === 0"
    empty-icon="lucide:notebook-pen"
    :empty-title="trip ? 'No drinks in this trip' : 'No drinks yet'"
    empty-description="Take a photo of a bottle, a label or a tap list. That is enough for a start."
    no-matches-title="No drinks match"
    @clear-filters="clearFilters"
  >
    <template #notices>
      <div class="space-y-4">
        <Button v-if="trip !== null" variant="ghost" class="-ml-3 h-11" data-testid="journal-all" @click="go({ trip: undefined })">
          <Icon name="lucide:arrow-left" class="mr-2 h-4 w-4" aria-hidden="true" />
          All drinks
        </Button>
        <JournalStatus />
        <JournalAdd ref="add" :same="same" :busy="busy" :disabled="!loaded || owner === null" @photos="addFiles" @write="go({ entry: 'new' })" />
        <Alert v-if="refused.length" variant="destructive" data-testid="journal-photo-refused">
          <Icon name="lucide:circle-alert" class="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Not added</AlertTitle>
          <AlertDescription>
            <p v-for="why in refused" :key="why" class="break-words">{{ why }}</p>
          </AlertDescription>
        </Alert>
        <Button v-if="unnamed > 1" type="button" variant="outline" class="h-11 w-full sm:w-auto" data-testid="journal-read-unnamed" @click="readingMany = true">
          <Icon name="lucide:scan-text" class="mr-2 h-4 w-4" aria-hidden="true" />
          Read the photos of {{ unnamed }} drinks without a name
        </Button>
        <JournalTrip v-if="trip !== null && inTrip.length" :entries="inTrip" :ai="hasAi" @open="go({ entry: $event })" @recipe="askForRecipe" />
      </div>
    </template>

    <template v-if="inTrip.length > 3 || filtering" #toolbar>
      <ListToolbar v-model:search="search" placeholder="Search by name, place, flavour..." search-label="Search the journal">
        <Select v-model="again">
          <SelectTrigger class="w-full sm:w-[170px]" aria-label="Drink it again?" data-testid="journal-filter-again">
            <SelectValue placeholder="Again?" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Again: all</SelectItem>
            <SelectItem v-for="one in DRINK_AGAIN" :key="one.value" :value="one.value">Again: {{ one.label.toLowerCase() }}</SelectItem>
            <SelectItem value="unsaid">Again: not said</SelectItem>
          </SelectContent>
        </Select>
        <Select v-if="flavours.length" v-model="flavour">
          <SelectTrigger class="w-full sm:w-[190px]" aria-label="Flavour" data-testid="journal-filter-flavour">
            <SelectValue placeholder="Flavour" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All flavours</SelectItem>
            <SelectItem v-for="key in flavours" :key="key" :value="key">{{ flavourName(key) }}</SelectItem>
          </SelectContent>
        </Select>
        <template v-if="filtering" #end>
          <Button variant="ghost" size="icon" aria-label="Clear filters" title="Clear filters" @click="clearFilters">
            <Icon name="lucide:x" class="h-4 w-4" />
          </Button>
        </template>
      </ListToolbar>
    </template>

    <div class="space-y-8" data-testid="journal-list">
      <section v-for="(group, index) in groups" :key="group.trip ?? `none-${index}`" class="space-y-4">
        <h2 v-if="group.trip !== null && trip === null" class="text-lg font-semibold">
          <NuxtLink :to="{ query: { trip: group.trip } }" class="inline-flex min-h-11 max-w-full items-center gap-2 hover:underline" data-testid="journal-trip-link">
            <Icon name="lucide:map-pin" class="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span class="min-w-0 truncate">{{ group.trip }}</span>
            <span class="shrink-0 text-sm font-normal text-muted-foreground">{{ plural(group.count, 'drink') }}</span>
            <Icon name="lucide:chevron-right" class="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          </NuxtLink>
        </h2>
        <div v-for="day in group.days" :key="day.day ?? 'unknown'" class="space-y-2">
          <h3 class="text-sm font-medium text-muted-foreground">{{ formatDate(day.day, { empty: 'Date unknown' }) }}</h3>
          <ul class="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
            <li v-for="one in day.entries" :key="one.id">
              <JournalCard :entry="one" @open="go({ entry: one.id })" />
            </li>
          </ul>
        </div>
      </section>

      <p class="text-sm text-muted-foreground">
        Only you can see this.
        <a :href="exportUrl" download class="underline hover:no-underline" data-testid="journal-export">Download {{ trip === null ? 'everything' : 'this trip' }}</a>
        as a zip with your photos and a table{{ waiting ? '. What still waits on this phone is not in it' : '' }}.
      </p>
    </div>

    <template #dialogs>
      <JournalSheet
        :open="sheetOpen"
        :entry="entry"
        :busy="busy"
        :dated="photoDay && photoDay.entry === opened ? photoDay.day : null"
        :trips="trips"
        :places="places"
        :styles="styles"
        @close="close"
        @created="go({ entry: $event }, 'replace')"
        @photos="addFiles($event, { to: entry?.id })"
        @next="next"
      />
      <JournalReadMany
        :open="readingMany"
        :entries="inTrip"
        @close="readingMany = false"
        @choose="readingMany = false; go({ entry: $event })"
        @filled="toast.success(`${plural($event, 'drink')} filled in.`)"
      />
    </template>
  </ListPage>
</template>
