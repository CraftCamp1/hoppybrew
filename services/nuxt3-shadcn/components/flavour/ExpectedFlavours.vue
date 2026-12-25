<script setup lang="ts">
/**
 * What this beer should taste of: the flavour wheel with the expected
 * flavours lit, and the same flavours as a list, each with its reason. When
 * something was tasted, the list is in three groups: expected and found,
 * expected and not found, found and not expected.
 *
 * With `age`, for a packaged batch, there is a slider over it from the day it
 * was packaged to six months: the wheel and the list are of the chosen day.
 * A tasting is compared with the day it was tasted, so the three groups are
 * there on such a day, and the slider marks it.
 *
 * The rules are in `lib/flavours/expected` (docs/expected-flavours.md) and
 * come with this component, so load it only where it is shown. It takes a
 * batch or a recipe as `input` and knows nothing of either.
 */
import { computed, ref, watch } from 'vue'
import FlavourAge from '@/components/flavour/FlavourAge.vue'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import FlavourStrengthBars from '@/components/flavour/FlavourStrengthBars.vue'
import FlavourWheel from '@/components/flavour/FlavourWheel.vue'
import { flavourByKey, flavourName } from '@/lib/flavours'
import { LAST_DAY, ageForecast, compareTasting, expectedFlavours, type BatchAge, type ComparedTasting, type ExpectedFlavour, type FlavourInput, type FlavourStrength } from '@/lib/flavours/expected'
import { tastingPlace } from '@/lib/flavours/expected/ageWords'
import { STRENGTH_LABEL } from '@/lib/flavours/expected/strength'
import { beverageNoun } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    input: FlavourInput
    /** What was tasted, from `batchTastings`: the latest first. */
    tastings?: readonly ComparedTasting[]
    /** Since when it is packaged and how it is kept; null before that. */
    age?: BatchAge | null
  }>(),
  { tastings: () => [], age: null }
)

const noun = computed(() => beverageNoun(props.input.beverageType))
const result = computed(() => expectedFlavours(props.input))

const forecast = computed(() => (props.age && result.value.expected.length ? ageForecast(props.input, props.age) : null))
/** Today; a batch older than the slider starts at the day it was packaged. */
const start = computed(() => (props.age && props.age.today <= LAST_DAY ? props.age.today : 0))
const day = ref(start.value)
watch(start, (value) => {
  day.value = value
})
const moment = computed(() => forecast.value?.at(day.value) ?? null)
const expected = computed<ExpectedFlavour[]>(() => moment.value?.expected ?? result.value.expected)

const lit = computed(() => Object.fromEntries(expected.value.map(({ key, strength }) => [key, strength])))
/** The tasting of the chosen day; without a slider, the latest. */
const tasting = computed(() => (forecast.value ? props.tastings.find((one) => tastingPlace(one) === day.value) : props.tastings[0]) ?? null)
const tasted = computed(() => tasting.value?.flavours ?? [])
const tastedKeys = computed(() => tasted.value.map(({ key }) => key))

interface Row {
  key: string
  strength: FlavourStrength | null
  reason: string
  /** How strong it was found, next to how strong it should be. */
  said?: string
}
const rowsOf = (list: readonly { key: string; strength?: FlavourStrength | null; reasons?: string[] }[]): Row[] =>
  list.map(({ key, strength, reasons }) => ({ key, strength: strength ?? null, reason: reasons?.[0] ?? '' }))

const groups = computed(() => {
  if (!tasted.value.length) return [{ key: 'expected', title: '', rows: rowsOf(expected.value) }]
  const { found, missed, surprises } = compareTasting(expected.value, tasted.value)
  const word = (strength: FlavourStrength) => STRENGTH_LABEL[strength].toLowerCase()
  const foundRows = rowsOf(found).map((row) => {
    const said = tasted.value.find(({ key }) => key === row.key)?.strength
    return said && row.strength ? { ...row, said: tx('Expected {0}, you said {1}', [word(row.strength), word(said)]) } : row
  })
  return [
    { key: 'found', title: tx('Expected and found'), rows: foundRows },
    { key: 'missed', title: tx('Expected, not found'), rows: rowsOf(missed) },
    { key: 'surprises', title: tx('Found, not expected'), rows: rowsOf(surprises) },
  ].filter((group) => group.rows.length)
})

/** "banana and clove": names inside a sentence. */
const listed = (names: readonly string[]) => (names.length < 2 ? names.join('') : tx('{0} and {1}', [names.slice(0, -1).join(', '), names.at(-1)]))
const surprising = computed(() => listed(result.value.notExpected.map((key) => flavourName(key).toLowerCase())))
const unknown = computed(() => (result.value.unknown.length ? tx('Not known to HoppyBrew, so not counted: {0}.', [result.value.unknown.join(', ')]) : ''))

const opened = ref<string | null>(null)
const zoom = ref<string | null>(null)
const expectedHere = (key: string) => expected.value.find((entry) => entry.key === key) ?? null
/** What age has to do with it at the chosen day, under the reasons on its card. */
function ofAge(key: string): string | null {
  const now = moment.value
  if (!now) return null
  const find = (notes: readonly { key: string; reason: string }[]) => notes.find((note) => note.key === key)?.reason
  const faded = find(now.faded)
  if (faded) return `${expectedHere(key) ? tx('Weaker than when it was fresh') : tx('Expected when it was fresh, and faded by now')}. ${faded}.`
  const young = find(now.young)
  if (young) return tx('May still be there in a young {0}, and usually goes by itself. {1}.', [noun.value, young])
  const risk = find(now.risks)
  return risk ? tx('May appear at this age. {0}.', [risk]) : null
}
</script>

<template>
  <div class="space-y-4" data-testid="expected-flavours">
    <p class="text-sm text-muted-foreground" data-testid="expected-note">
      An estimate from the recipe{{ forecast ? ' and the age' : '' }}. Your {{ noun }} can taste different.
    </p>

    <FlavourAge v-if="age && forecast && moment" v-model:day="day" :age="age" :forecast="forecast" :moment="moment" :tastings="tastings" :shown="tasting" @open="opened = $event" />

    <div v-if="!result.expected.length && !tasted.length" class="space-y-2 rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground" data-testid="expected-empty">
      <p>There is not enough in the recipe to say what to expect. Add the ingredients, and the flavours show here.</p>
      <p v-if="unknown">{{ unknown }}</p>
    </div>
    <div v-else class="grid items-start gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <FlavourWheel v-model:zoom="zoom" :expected="lit" :tasted="tastedKeys" @select="opened = $event" />

      <div class="min-w-0 space-y-4">
        <section v-for="group in groups" :key="group.key" :data-testid="`expected-group-${group.key}`">
          <h3 v-if="group.title" class="mb-1 text-sm font-semibold">{{ group.title }}</h3>
          <ul class="divide-y" :aria-label="group.title || 'Expected flavours'">
            <li v-for="row in group.rows" :key="row.key">
              <component
                :is="flavourByKey(row.key) ? 'button' : 'div'"
                :type="flavourByKey(row.key) ? 'button' : undefined"
                class="block w-full rounded-sm py-2 text-left"
                :class="flavourByKey(row.key) ? 'hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring' : ''"
                :data-testid="`expected-${row.key}`"
                @click="flavourByKey(row.key) && (opened = row.key)"
              >
                <span class="flex items-baseline justify-between gap-3">
                  <span class="min-w-0 text-sm font-medium">{{ flavourName(row.key) }}</span>
                  <FlavourStrengthBars v-if="row.strength" :strength="row.strength" />
                </span>
                <span v-if="row.reason" class="block text-xs text-muted-foreground">{{ row.reason }}</span>
                <span v-if="row.said" class="block text-xs" data-testid="taste-said">{{ row.said }}</span>
              </component>
            </li>
          </ul>
        </section>

        <p v-if="surprising" class="text-xs text-muted-foreground" data-testid="not-expected">
          Not expected: {{ surprising }}. {{ result.cleanYeast }} is a clean yeast and does not make them.
        </p>
        <p v-if="unknown" class="text-xs text-muted-foreground" data-testid="expected-unknown">{{ unknown }}</p>
      </div>
    </div>

    <FlavourCardDialog v-slot="{ flavour }" v-model:flavour="opened">
      <section class="rounded-md bg-muted px-3 py-2 text-sm" data-testid="why-expected">
        <template v-if="expectedHere(flavour.key)">
          <h3 class="flex items-center justify-between gap-3 font-semibold">
            Why expected here
            <FlavourStrengthBars :strength="expectedHere(flavour.key)!.strength" />
          </h3>
          <ul class="mt-1 space-y-1">
            <li v-for="reason in expectedHere(flavour.key)!.reasons" :key="reason">{{ reason }}.</li>
          </ul>
        </template>
        <p v-else-if="!ofAge(flavour.key)">Not expected from this recipe.</p>
        <p v-if="ofAge(flavour.key)" :class="expectedHere(flavour.key) ? 'mt-1' : ''" data-testid="why-age">{{ ofAge(flavour.key) }}</p>
      </section>
    </FlavourCardDialog>
  </div>
</template>
