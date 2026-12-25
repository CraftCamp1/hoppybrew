<script setup lang="ts">
/**
 * What age does to this beer: the slider, what has faded or grown at the
 * chosen moment, and what may appear. The rules are in
 * `lib/flavours/expected/ageing.ts` (docs/expected-flavours.md).
 *
 * What may appear, and what a young beer may still have, are faults: they are
 * named here and never among the expected flavours.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import AgeSlider, { type AgeMark } from '@/components/flavour/AgeSlider.vue'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { formatKegTemp } from '@/lib/carbonationGuide'
import { flavourName } from '@/lib/flavours'
import { LAST_DAY, type AgeForecast, type AgedFlavours, type BatchAge, type ComparedTasting } from '@/lib/flavours/expected'
import { bestText, byReason, firstWeeksText, momentText, tastingPlace, tastingText } from '@/lib/flavours/expected/ageWords'
import { tx } from '@/lib/translate'

const props = defineProps<{
  age: BatchAge
  forecast: AgeForecast
  /** The beer at the chosen day. */
  moment: AgedFlavours
  /** The latest first. */
  tastings: readonly ComparedTasting[]
  /** The one that is compared at the chosen day. */
  shown: ComparedTasting | null
}>()
defineEmits<{ open: [key: string] }>()
const day = defineModel<number>('day', { required: true })

const { preferences } = useUserPreferences()

/** Null when the batch is older than the slider. */
const today = computed(() => (props.age.today <= LAST_DAY ? props.age.today : null))
const marks = computed<AgeMark[]>(() => (today.value === null ? [] : [{ day: today.value, label: tx('Today') }]))
const when = computed(() => momentText(day.value, today.value))

/** Only days that are known and on the slider get a dot. */
const dots = computed(() => [...new Set(props.tastings.flatMap(({ day: at }) => (at !== null && at >= 0 && at <= LAST_DAY ? [at] : [])))])
const latest = computed(() => props.tastings[0] ?? null)

const MOST_NAMES = 4
const nameOf = (key: string) => flavourName(key).toLowerCase()
/** Commas only: many names have an "and" of their own. */
function listed(keys: readonly string[]): string {
  const names = keys.map(nameOf)
  return names.length > MOST_NAMES ? tx('{0} and {1} more', [names.slice(0, MOST_NAMES - 1).join(', '), names.length - MOST_NAMES + 1]) : names.join(', ')
}

const changes = computed(() => [
  ...byReason(props.moment.faded).map((note) => ({ ...note, title: tx('Faded') })),
  ...byReason(props.moment.grown).map((note) => ({ ...note, title: tx('Grown') })),
])
const watchFor = computed(() => [
  ...byReason(props.moment.young).map((note) => ({ ...note, title: tx('May still be there for a while') })),
  ...byReason(props.moment.risks).map((note) => ({ ...note, title: tx('May appear') })),
])

const keptAt = computed(() => {
  const degrees = formatKegTemp(props.age.celsius, preferences.value?.temperatureUnit === 'fahrenheit' ? 'fahrenheit' : 'celsius')
  if (props.age.source === 'reading') return tx('Counted at {0}, the latest reading.', [degrees])
  if (props.age.source === 'batch') return tx('Counted at {0}, the storage temperature of this batch.', [degrees])
  return tx('This batch has no storage temperature, so {0} is assumed: {1}.', [degrees, props.age.bottles ? tx('bottles in a room') : tx('a keg in a fridge')])
})
</script>

<template>
  <section class="space-y-3" aria-label="Over time" data-testid="flavour-age">
    <div class="max-w-2xl">
      <p class="text-sm font-semibold" aria-live="polite" data-testid="age-moment">{{ when }}</p>
      <AgeSlider v-model:day="day" :marks="marks" :dots="dots" :best="forecast.best" :value-text="shown ? `${when}. You tasted it` : when" />
    </div>

    <p v-if="latest" class="text-sm" data-testid="age-tasting">
      <span class="mr-1.5 inline-block h-2.5 w-2.5 rounded-full bg-foreground" aria-hidden="true" />
      <template v-if="shown">{{ tastingText(shown) }}</template>
      <button
        v-else
        type="button"
        class="rounded-sm underline underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        data-testid="age-show-tasting"
        @click="day = tastingPlace(latest)"
      >Compare with your latest tasting</button>
    </p>

    <p class="text-sm" data-testid="age-best">
      <span class="mr-1.5 inline-block h-1.5 w-4 rounded-full bg-good align-middle" aria-hidden="true" />{{ bestText(forecast.kind, forecast.best) }} {{ firstWeeksText(forecast.kind, day) }}
    </p>

    <ul v-if="changes.length" class="space-y-1 text-sm" data-testid="age-changes">
      <li v-for="change in changes" :key="change.title + change.reason">
        <span class="font-medium">{{ change.title }}:</span> {{ listed(change.keys) }}. {{ change.reason }}.
      </li>
    </ul>

    <ul v-if="watchFor.length" class="space-y-1 text-sm text-muted-foreground" data-testid="age-watch">
      <li v-for="note in watchFor" :key="note.reason" class="flex gap-2">
        <Icon name="lucide:triangle-alert" class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          {{ note.title }}:
          <template v-for="(key, index) in note.keys" :key="key"><template v-if="index">, </template><button
            type="button"
            class="rounded-sm text-foreground underline underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            :data-testid="`age-watch-${key}`"
            @click="$emit('open', key)"
          >{{ nameOf(key) }}</button></template>. {{ note.reason }}.
        </span>
      </li>
    </ul>

    <p class="text-xs text-muted-foreground" data-testid="age-basis">
      <template v-if="today === null">This batch is older than 6 months, which is further than this forecast goes. </template>
      {{ keptAt }} Air that got in at packaging matters a lot, and HoppyBrew cannot measure it.
    </p>
  </section>
</template>
