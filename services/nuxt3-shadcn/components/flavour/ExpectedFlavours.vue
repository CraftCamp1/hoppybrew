<script setup lang="ts">
/**
 * What this beer should taste of: the flavour wheel with the expected
 * flavours lit, and the same flavours as a list, each with its reason. When
 * something was tasted, the list is in three groups: expected and found,
 * expected and not found, found and not expected.
 *
 * The rules are in `lib/flavours/expected` (docs/expected-flavours.md) and
 * come with this component, so load it only where it is shown. It takes a
 * batch or a recipe as `input` and knows nothing of either.
 */
import { computed, ref } from 'vue'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import FlavourStrengthBars from '@/components/flavour/FlavourStrengthBars.vue'
import FlavourWheel from '@/components/flavour/FlavourWheel.vue'
import { flavourByKey, flavourName } from '@/lib/flavours'
import { compareTasting, expectedFlavours, type FlavourInput, type FlavourStrength, type TastedFlavour } from '@/lib/flavours/expected'
import { beverageNoun } from '@/lib/beverageTypes'

const props = withDefaults(
  defineProps<{
    input: FlavourInput
    /** What was tasted, from `tastedFlavours`. */
    tasted?: readonly TastedFlavour[]
  }>(),
  { tasted: () => [] }
)

const noun = computed(() => beverageNoun(props.input.beverageType))
const result = computed(() => expectedFlavours(props.input))
const lit = computed(() => Object.fromEntries(result.value.expected.map(({ key, strength }) => [key, strength])))
const tastedKeys = computed(() => props.tasted.map(({ key }) => key))

interface Row {
  key: string
  strength: FlavourStrength | null
  reason: string
}
const rowsOf = (list: readonly { key: string; strength?: FlavourStrength | null; reasons?: string[] }[]): Row[] =>
  list.map(({ key, strength, reasons }) => ({ key, strength: strength ?? null, reason: reasons?.[0] ?? '' }))

const groups = computed(() => {
  if (!props.tasted.length) return [{ key: 'expected', title: '', rows: rowsOf(result.value.expected) }]
  const { found, missed, surprises } = compareTasting(result.value.expected, props.tasted)
  return [
    { key: 'found', title: 'Expected and found', rows: rowsOf(found) },
    { key: 'missed', title: 'Expected, not found', rows: rowsOf(missed) },
    { key: 'surprises', title: 'Found, not expected', rows: rowsOf(surprises) },
  ].filter((group) => group.rows.length)
})

/** "banana and clove": names inside a sentence. */
const listed = (names: readonly string[]) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`)
const surprising = computed(() => listed(result.value.notExpected.map((key) => flavourName(key).toLowerCase())))
const unknown = computed(() => (result.value.unknown.length ? `Not known to HoppyBrew, so not counted: ${result.value.unknown.join(', ')}.` : ''))

const opened = ref<string | null>(null)
const zoom = ref<string | null>(null)
const expectedHere = (key: string) => result.value.expected.find((entry) => entry.key === key) ?? null
</script>

<template>
  <div class="space-y-4" data-testid="expected-flavours">
    <p class="text-sm text-muted-foreground" data-testid="expected-note">
      An estimate from the recipe. Your {{ noun }} can taste different.
    </p>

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
        <p v-else>Not expected from this recipe.</p>
      </section>
    </FlavourCardDialog>
  </div>
</template>
