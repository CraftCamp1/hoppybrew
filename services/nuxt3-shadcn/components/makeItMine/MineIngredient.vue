<script setup lang="ts">
/**
 * One thing the recipe asks for, and what the version uses for it: the thing
 * itself or a replacement, bought or from the shelf. "Change" opens the boxes.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { typedQuantity } from '@/composables/batchStockList'
import type { MakeItMine } from '@/composables/useMakeItMine'
import { onShelf, partAmount, rowsOf, shelfUnit } from '@/lib/makeItMine/amounts'
import { plainName, type Resolved } from '@/lib/makeItMine/version'
import { STATE_CLASS, STATE_WORD, amountText, oldText, optionText, packsText, shelfText, stateOf, usedText } from '@/lib/makeItMine/words'
import { tx } from '@/lib/translate'

const props = defineProps<{ line: Resolved; mine: MakeItMine }>()

const DOT = { fermentable: 'bg-malt', hop: 'bg-hop', yeast: 'bg-yeast', misc: 'bg-extra' } as const

const plan = computed(() => props.mine.plan.value!)
const need = computed(() => props.line.need)
const choice = computed(() => props.mine.choices.needs[need.value.id] ?? {})
const state = computed(() => stateOf(props.line))
const editing = ref(false)

const askedAmount = computed(() => {
  if (need.value.kind === 'yeast') return ''
  const [part] = need.value.options[0].parts
  return amountText(partAmount(plan.value, { ...props.mine.choices, needs: {} }, need.value, part), plan.value.groups[part.group].unit)
})
const asked = computed(() => {
  const times = rowsOf(plan.value, need.value).length
  return [askedAmount.value, times > 1 ? tx('in {0} additions', [times]) : ''].filter(Boolean).join(' ')
})
const used = computed(() => (props.line.option.fit === 'same' ? need.value.name : props.line.parts.map(({ group }) => plainName(group.name)).join(' + ')))

const lines = computed(() => props.mine.way.value?.buying.parcels.flatMap(({ shop, lines: own }) => own.map((line) => ({ shop, line }))) ?? [])
const details = computed(() =>
  props.line.parts.map(({ group, offer, amount, shelf }) => {
    const inBeer = usedText(group, amount, offer?.liquid ?? false)
    // All of it from the shelf, or nothing to say about where from: the state says it.
    const words = [props.line.missing && inBeer === askedAmount.value ? '' : inBeer]
    const taken = choice.value.shelf?.[`${group.kind}:${group.key}`]
    if (shelf > 0 && taken && offer) words.push(tx('{0} from your shelf', [shelfText(group, taken)]))
    const bought = offer && lines.value.find(({ line }) => line.offer.product_id === offer.product_id)
    if (bought) words.push(tx('buy {0} at {1}', [packsText(bought.line, group.unit), bought.shop.name]))
    else if (group.grocery && !shelf) words.push(tx('buy it at the supermarket'))
    const old = offer ? oldText(offer) : ''
    if (old) words.push(old)
    const text = words.filter(Boolean).join(' · ')
    return props.line.parts.length > 1 ? `${plainName(group.name)}: ${text}` : text
  })
)

/** The option that could come from the shelf: the one used, else any there is some of. */
const shelved = computed(() =>
  [props.line.option, ...need.value.options].find((option) => option.parts.every(({ group }) => onShelf(plan.value, props.mine.choices, group, need.value.id) > 0))
)
const shelfLabel = computed(() => {
  if (!shelved.value) return ''
  const [part] = shelved.value.parts
  const group = plan.value.groups[part.group]
  return shelved.value.id === props.line.option.id || shelved.value.fit === 'same' ? tx('Use mine') : tx('Use my {0}', [plainName(group.name).toLowerCase()])
})
const have = computed(() => {
  if (!shelved.value) return ''
  const group = shelved.value.parts[0].group
  return tx('You have {0}', [shelfText(plan.value.groups[group], onShelf(plan.value, props.mine.choices, group, need.value.id))])
})
const fromShelf = computed(() => Object.keys(choice.value.shelf ?? {}).length > 0)

// --- The boxes -----------------------------------------------------------------

const first = computed(() => props.line.parts[0])
const unit = computed(() => (first.value.offer?.liquid ? 'pkg' : first.value.group.unit))
const shown = (value: number | null) => (value === null ? '' : String(Number(value.toFixed(unit.value === 'kg' ? 3 : 1))))

/** The amount in the beer, kept as a share of the automatic one so that it follows the size. */
function setAmount(event: Event) {
  const typed = typedQuantity((event.target as HTMLInputElement).value)
  const now = first.value.amount
  if (!typed || !now) return
  props.mine.change(need.value, { ...choice.value, option: props.line.option.id, share: ((choice.value.share ?? 1) * typed) / now })
}
function setShelf(event: Event) {
  const typed = typedQuantity((event.target as HTMLInputElement).value)
  if (typed === null) return
  const key = first.value.part.group
  const taken = Math.min(typed, onShelf(plan.value, props.mine.choices, key, need.value.id))
  const others = Object.fromEntries(Object.entries(choice.value.shelf ?? {}).filter(([group]) => group !== key))
  const shelf = taken > 0 ? { ...others, [key]: taken } : others
  props.mine.change(need.value, { ...choice.value, shelf: Object.keys(shelf).length ? shelf : undefined })
}
</script>

<template>
  <li class="space-y-2 py-3" :data-testid="`need-${need.id}`">
    <div class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 md:gap-x-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_14rem] md:items-center">
      <div class="min-w-0">
        <h3 class="flex items-baseline gap-2 font-medium">
          <span class="h-2.5 w-2.5 shrink-0 rounded-full" :class="DOT[need.kind]" aria-hidden="true" />
          <span class="min-w-0 break-words">{{ need.name }}</span>
        </h3>
        <p v-if="asked" class="pl-[1.125rem] text-sm text-muted-foreground">{{ asked }}</p>
      </div>
      <div class="order-last col-span-2 min-w-0 pl-[1.125rem] md:order-none md:col-span-1 md:pl-0">
        <p class="break-words text-sm">
          <template v-if="line.option.fit !== 'same'">{{ used }} · </template>
          <span class="font-semibold" :class="STATE_CLASS[state]" data-testid="need-state">{{ STATE_WORD[state] }}</span>
        </p>
        <p v-for="detail in details.filter(Boolean)" :key="detail" class="break-words text-sm text-muted-foreground">{{ detail }}</p>
        <p v-if="line.option.note" class="break-words text-xs text-muted-foreground">{{ line.option.note }}</p>
        <p v-if="!need.sure && line.option.fit === 'same'" class="text-xs text-muted-foreground">
          {{ need.options.length > 1 ? 'Matched by its name. Check that it is the right one.' : 'HoppyBrew does not know this one, so it cannot look for it.' }}
        </p>
      </div>
      <div class="flex flex-wrap items-start justify-end gap-1">
        <Button v-if="fromShelf" variant="outline" size="sm" @click="mine.buyAll(need)">Buy it all</Button>
        <Button v-else-if="shelved" variant="outline" size="sm" :title="have" data-testid="use-mine" @click="mine.takeFromShelf(need, shelved.id)">{{ shelfLabel }}</Button>
        <Button variant="ghost" size="sm" :aria-expanded="editing" :aria-label="`Change ${need.name}`" @click="editing = !editing">
          Change
          <Icon name="lucide:chevron-down" class="ml-1 h-4 w-4 transition-transform" :class="editing ? 'rotate-180' : ''" aria-hidden="true" />
        </Button>
      </div>
    </div>

    <div v-if="editing" class="flex flex-wrap items-end gap-3 rounded-md bg-muted/40 p-3">
      <label v-if="need.options.length > 1" class="min-w-0 flex-[1_1_14rem] text-sm">
        <span class="mb-1 block text-muted-foreground">Use</span>
        <select
          class="h-10 w-full min-w-0 rounded-md border border-input bg-card px-2 text-sm dark:bg-secondary"
          :value="choice.option ?? ''"
          @change="mine.useOption(need, ($event.target as HTMLSelectElement).value || null)"
        >
          <option value="">Choose for me</option>
          <option v-for="option in need.options" :key="option.id" :value="option.id">{{ optionText(plan, mine.choices.shops, option, need.name) }}</option>
        </select>
      </label>
      <label v-if="first.amount" class="text-sm">
        <span class="mb-1 block text-muted-foreground">In the beer</span>
        <span class="flex items-center gap-2">
          <Input :model-value="shown(first.amount)" type="text" inputmode="decimal" autocomplete="off" class="h-10 w-24 text-right" @change="setAmount" />
          {{ unit === 'pkg' ? 'packs' : unit }}
        </span>
      </label>
      <label v-if="onShelf(plan, mine.choices, first.part.group, need.id) > 0" class="text-sm">
        <span class="mb-1 block text-muted-foreground">From your shelf</span>
        <span class="flex items-center gap-2">
          <Input :model-value="String(choice.shelf?.[first.part.group] ?? 0)" type="text" inputmode="decimal" autocomplete="off" class="h-10 w-24 text-right" @change="setShelf" />
          {{ shelfUnit(first.group) === 'pkg' ? 'packs' : shelfUnit(first.group) }}
        </span>
      </label>
      <p v-if="first.group.about && line.option.fit !== 'same'" class="basis-full text-xs text-muted-foreground">{{ first.group.about }}</p>
      <p v-if="have" class="basis-full text-xs text-muted-foreground">{{ have }} of {{ plainName(plan.groups[shelved!.parts[0].group].name).toLowerCase() }}.</p>
    </div>
  </li>
</template>
