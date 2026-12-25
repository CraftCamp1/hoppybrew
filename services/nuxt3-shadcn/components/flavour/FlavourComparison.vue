<script setup lang="ts">
/**
 * The expected flavours of two beers next to each other: the original and the
 * version made from it. The wheel is the version, with the original outlined;
 * the list says what is gone, weaker, stronger, new and kept, and why.
 *
 * The rules come with this component (`lib/flavours/expected`), so load it
 * only where it is shown.
 */
import { computed, ref } from 'vue'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import FlavourStrengthBars from '@/components/flavour/FlavourStrengthBars.vue'
import FlavourWheel from '@/components/flavour/FlavourWheel.vue'
import { flavourByKey, flavourName } from '@/lib/flavours'
import { compareFlavours, type FlavourChange } from '@/lib/flavours/compare'
import { expectedFlavours, recipeFlavourInput, type ExpectedFlavour, type FlavourInput } from '@/lib/flavours/expected'
import { tx } from '@/lib/translate'

const props = defineProps<{
  /** The recipe it was made from, as the API sends it. */
  original: object
  /** The version: a recipe, or a batch's own input. */
  yours: object | FlavourInput
  /** `yours` is a `FlavourInput` already. */
  ready?: boolean
}>()

const before = computed(() => expectedFlavours(recipeFlavourInput(props.original)))
const after = computed(() => expectedFlavours(props.ready ? (props.yours as FlavourInput) : recipeFlavourInput(props.yours)))
const comparison = computed(() => compareFlavours(before.value.expected, after.value.expected))

const TITLE: Record<FlavourChange, string> = { gone: tx('Gone'), weaker: tx('Weaker'), stronger: tx('Stronger'), new: tx('New'), kept: tx('The same') }
const headline = computed(() => {
  const { kept, of } = comparison.value
  if (!of) return tx('There is not enough in the original to compare with.')
  if (kept === of && comparison.value.groups.length === 1) return tx('It should taste like the original.')
  return tx("{0} of the original's {1} flavours stay the same.", [kept, of])
})
const lit = (list: readonly ExpectedFlavour[]) => Object.fromEntries(list.map(({ key, strength }) => [key, strength]))
const unknown = computed(() => [...new Set([...before.value.unknown, ...after.value.unknown])])

const zoom = ref<string | null>(null)
const opened = ref<string | null>(null)
</script>

<template>
  <div class="space-y-4" data-testid="flavour-comparison">
    <div>
      <p class="font-semibold" data-testid="comparison-headline">{{ headline }}</p>
      <p class="text-sm text-muted-foreground">An estimate from the ingredients. Your beer can taste different.</p>
    </div>
    <div class="grid items-start gap-6 lg:grid-cols-2">
      <FlavourWheel v-model:zoom="zoom" :expected="lit(after.expected)" :original="lit(before.expected)" @select="opened = $event" />
      <div class="min-w-0 space-y-4">
        <section v-for="{ change, flavours } in comparison.groups" :key="change" :data-testid="`comparison-${change}`">
          <h3 class="mb-1 text-sm font-semibold">{{ TITLE[change] }}</h3>
          <ul :class="change === 'kept' ? 'flex flex-wrap gap-1.5' : 'divide-y'">
            <li v-for="flavour in flavours" :key="flavour.key" class="min-w-0">
              <button
                type="button"
                :disabled="!flavourByKey(flavour.key)"
                class="rounded-md text-left enabled:hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                :class="change === 'kept' ? 'inline-flex min-h-8 items-center gap-2 border px-2 text-sm pointer-coarse:min-h-10' : 'block w-full py-2'"
                @click="opened = flavour.key"
              >
                <span v-if="change === 'kept'">{{ flavourName(flavour.key) }}</span>
                <span v-else class="flex flex-wrap items-baseline justify-between gap-x-3">
                  <span class="text-sm font-medium">{{ flavourName(flavour.key) }}</span>
                  <span class="inline-flex items-center gap-2">
                    <FlavourStrengthBars v-if="flavour.original" :strength="flavour.original" />
                    <span v-else class="text-xs text-muted-foreground">Not there</span>
                    <Icon name="lucide:arrow-right" class="h-3.5 w-3.5 text-muted-foreground" aria-label="becomes" />
                    <FlavourStrengthBars v-if="flavour.yours" :strength="flavour.yours" />
                    <span v-else class="text-xs text-muted-foreground">Not there</span>
                  </span>
                </span>
                <span v-if="change === 'kept'" class="text-xs text-muted-foreground"><FlavourStrengthBars :strength="flavour.yours!" /></span>
                <span v-else class="block text-xs text-muted-foreground">{{ change === 'gone' ? 'In the original: ' : '' }}{{ flavour.reason }}</span>
              </button>
            </li>
          </ul>
        </section>
        <p v-if="unknown.length" class="text-xs text-muted-foreground">Not known to HoppyBrew, so not counted: {{ unknown.join(', ') }}.</p>
      </div>
    </div>
    <FlavourCardDialog v-model:flavour="opened" />
  </div>
</template>
