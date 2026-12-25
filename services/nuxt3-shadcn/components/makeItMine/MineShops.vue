<script setup lang="ts">
/**
 * Where to buy it: which shops count, up to three ways to buy, and the parcels
 * of the way chosen, with delivery. Prices are what the shops had when their
 * catalogue was last read.
 */
import { computed } from 'vue'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { typedQuantity } from '@/composables/batchStockList'
import { useCurrency } from '@/composables/useCurrency'
import { useHomeCountry } from '@/composables/useHomeCountry'
import type { MakeItMine } from '@/composables/useMakeItMine'
import { formatDate } from '@/lib/dates'
import { leftOut, type BuyLine } from '@/lib/makeItMine/shops'
import { oldText, packsText } from '@/lib/makeItMine/words'
import { plural } from '@/lib/plural'

const props = defineProps<{ mine: MakeItMine }>()
const { formatPrice } = useCurrency()
const { home } = useHomeCountry()
const euros = (value: number) => formatPrice(value, 'EUR')

const plan = computed(() => props.mine.plan.value!)
const { choices, ways, way, wayKey } = props.mine
const nameOf = (id: string) => plan.value.needs.find((need) => need.id === id)?.name ?? id
const missing = computed(() => way.value?.buying.missing.map(nameOf) ?? [])

function setPacks(line: BuyLine, event: Event) {
  const typed = typedQuantity((event.target as HTMLInputElement).value)
  if (typed !== null) choices.packs = { ...choices.packs, [line.offer.product_id]: line.offer.loose ? typed : Math.ceil(typed) }
}
</script>

<template>
  <div class="space-y-4">
    <fieldset v-if="plan.shops.length" class="flex flex-wrap gap-2">
      <legend class="mb-2 text-sm text-muted-foreground">The shops to compare</legend>
      <label
        v-for="shop in plan.shops"
        :key="shop.id"
        class="flex min-h-10 cursor-pointer items-center gap-2 rounded-md border bg-card px-3 py-1.5 text-sm"
        :data-testid="`shop-${shop.id}`"
      >
        <input type="checkbox" class="h-4 w-4 accent-primary" :checked="choices.shops.includes(shop.id)" @change="mine.toggleShop(shop.id)" >
        <span>
          {{ shop.name }}
          <span class="block text-xs text-muted-foreground">{{ leftOut(plan, shop, home) ?? `Prices from ${formatDate(shop.prices_from)}` }}</span>
        </span>
      </label>
    </fieldset>
    <p v-else class="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground" data-testid="no-shops">
      No shop in your catalogue sells any of this yet.
      <NuxtLink to="/suppliers" class="font-medium underline underline-offset-4">Add a shop</NuxtLink>
    </p>

    <template v-if="way && way.buying.parcels.length">
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" role="group" aria-label="Ways to buy it">
        <button
          v-for="{ key, title, buying } in ways"
          :key="key"
          type="button"
          class="rounded-lg border bg-card p-4 text-left hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :class="key === way.key ? 'border-primary ring-1 ring-primary' : ''"
          :aria-pressed="key === way.key"
          :data-testid="`way-${key}`"
          @click="wayKey = key"
        >
          <span class="block text-sm font-medium">{{ title }}</span>
          <span class="block text-2xl font-bold">{{ euros(buying.sum) }}</span>
          <span class="block text-sm text-muted-foreground">
            {{ euros(buying.goods) }} + {{ euros(buying.fee) }} delivery{{ buying.unknownFee ? ', one shop’s not known' : '' }}
          </span>
          <span class="mt-1 block text-sm">{{ buying.parcels.map(({ shop }) => shop.name).join(' + ') }}</span>
          <span v-if="buying.missing.length" class="mt-1 block text-sm text-bad">{{ plural(buying.missing.length, 'item') }} missing</span>
          <span v-if="buying.old" class="mt-1 block text-sm text-warn">{{ plural(buying.old, 'item') }} of old stock</span>
        </button>
      </div>

      <Card v-for="parcel in way.buying.parcels" :key="parcel.shop.id" class="p-4" :data-testid="`parcel-${parcel.shop.id}`">
        <div class="flex flex-wrap items-baseline justify-between gap-x-4">
          <h3 class="font-semibold">{{ parcel.shop.name }}</h3>
          <p class="text-sm text-muted-foreground">
            {{ parcel.weight.toFixed(1) }} kg{{ parcel.count > 1 ? ` in ${parcel.count} parcels` : '' }},
            <template v-if="parcel.fee !== null">delivery {{ euros(parcel.fee) }}</template>
            <NuxtLink v-else :to="`/suppliers/${parcel.shop.id}`" class="underline underline-offset-4">delivery price not entered</NuxtLink>
          </p>
        </div>
        <ul class="mt-2 divide-y">
          <li v-for="line in parcel.lines" :key="line.offer.product_id" class="flex items-center gap-3 py-2 text-sm">
            <Input
              :model-value="String(line.packs)"
              type="text"
              inputmode="decimal"
              autocomplete="off"
              class="h-10 w-16 shrink-0 text-right"
              :aria-label="`How many of ${line.offer.name}`"
              @change="setPacks(line, $event)"
            />
            <span class="min-w-0 flex-1">
              <a :href="line.offer.url" target="_blank" rel="noopener noreferrer" class="break-words hover:underline">{{ line.offer.name }}</a>
              <span class="block text-xs text-muted-foreground">
                {{ packsText(line, plan.groups[line.group].unit) }}<template v-if="oldText(line.offer)"> · <span class="text-warn">{{ oldText(line.offer) }}</span></template>
              </span>
            </span>
            <span class="shrink-0 tabular-nums">{{ euros(line.cost) }}</span>
          </li>
        </ul>
      </Card>
    </template>
    <p v-else-if="plan.shops.length" class="text-sm text-muted-foreground">Nothing to buy from the shops you chose.</p>

    <p v-if="missing.length" class="text-sm" data-testid="missing">
      <span class="font-medium text-bad">Not in your shops:</span> {{ missing.join(', ') }}. They go on the shopping list without a shop. You can also choose another ingredient above.
    </p>
  </div>
</template>
