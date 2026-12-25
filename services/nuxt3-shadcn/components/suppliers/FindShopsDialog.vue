<script setup lang="ts">
/**
 * Find shops: the public list (`GET /shop-directory`), for the country the
 * brewer lives in. The shops ticked are added as suppliers, with what a parcel
 * costs. The list is by name; nobody can be higher in it.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { requestApiJson } from '@/composables/useApi'
import { useHomeCountry } from '@/composables/useHomeCountry'
import { useSupplierScraper, type ScrapingSupplier } from '@/composables/useSupplierScraper'
import { useToast } from '@/composables/useToast'
import { countryFlag, countryName, countryOptions } from '@/lib/countries'
import { formatDate } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import { deliveryLines } from '@/lib/makeItMine/delivery'
import { plural } from '@/lib/plural'
import { safeExternalUrl } from '@/lib/safeUrl'
import { shopHost, supplierFrom, type ListedShop, type ShopDirectory } from '@/lib/shops'
import { tx } from '@/lib/translate'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{
  suppliers: ScrapingSupplier[]
  add: (shop: ReturnType<typeof supplierFrom>) => Promise<unknown>
}>()

const { buildUrl } = useApiConfig()
const { formatPrice } = useSupplierScraper()
const toast = useToast()
const { home, setHome, loadHome } = useHomeCountry()

const list = ref<ShopDirectory | null>(null)
const loading = ref(false)
const adding = ref(false)
const ticked = ref<string[]>([])

async function load() {
  loading.value = true
  ticked.value = []
  try {
    const [answer] = await Promise.all([requestApiJson<ShopDirectory>(buildUrl('/shop-directory')), loadHome()])
    list.value = answer
  } catch {
    list.value = { status: 'unavailable', fetched_at: null, shops: [] }
  }
  loading.value = false
}
watch(open, (now) => { if (now) load() }, { immediate: true })
watch(home, () => { ticked.value = [] })

const options = computed(() => countryOptions(home.value))
const reachable = computed(() => !!list.value && ['fresh', 'cached'].includes(list.value.status))
const shops = computed(() => (home.value ? (list.value?.shops ?? []).filter((shop) => shop.delivers_to.includes(home.value!)) : []))
/** The brewer has it already, whatever they call it. */
const have = computed(() => new Set(props.suppliers.map((supplier) => shopHost(supplier.website_url))))
const isAdded = (shop: ListedShop) => have.value.has(shopHost(shop.website_url))
const tick = ({ website_url }: ListedShop) => {
  ticked.value = ticked.value.includes(website_url) ? ticked.value.filter((other) => other !== website_url) : [...ticked.value, website_url]
}
const linesOf = (shop: ListedShop) => {
  const terms = shop.delivery[home.value ?? '']
  return terms ? deliveryLines(terms, (value) => formatPrice(value, shop.currency)) : []
}

async function addTicked() {
  const chosen = shops.value.filter((shop) => ticked.value.includes(shop.website_url) && !isAdded(shop))
  if (!home.value || !chosen.length) return
  adding.value = true
  let added = 0
  for (const shop of chosen) {
    try {
      await props.add(supplierFrom(shop, home.value))
      added += 1
    } catch (e) {
      toast.error(errorMessage(e, tx('{0} could not be added.', [shop.name])))
    }
  }
  adding.value = false
  if (added) toast.success(tx('{0} added', [plural(added, 'shop')]))
  if (added === chosen.length) open.value = false
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-lg sm:max-h-[90dvh] sm:overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Find shops</DialogTitle>
        <DialogDescription>Shops that sell brewing ingredients and deliver to you.</DialogDescription>
      </DialogHeader>

      <div class="space-y-2">
        <Label for="find-shops-country">Your country</Label>
        <Select :model-value="home ?? ''" @update:model-value="(code) => setHome(String(code))">
          <SelectTrigger id="find-shops-country" class="h-10"><SelectValue placeholder="Choose your country" /></SelectTrigger>
          <SelectContent>
            <SelectItem v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <p v-if="loading" class="text-sm text-muted-foreground">Loading the shops…</p>
      <p v-else-if="!reachable" class="text-sm text-muted-foreground" data-testid="find-shops-unavailable">
        {{ list?.status === 'off' ? 'The list of shops is switched off on this server.' : 'The list of shops cannot be reached right now.' }}
        You can still add a shop yourself.
      </p>
      <p v-else-if="home && !shops.length" class="text-sm text-muted-foreground" data-testid="find-shops-none">
        No shop on the list delivers to you yet. You can add the ones you know yourself.
      </p>
      <ul v-else-if="shops.length" class="divide-y rounded-lg border">
        <li v-for="shop in shops" :key="shop.website_url" class="flex gap-3 p-3" data-testid="listed-shop">
          <input
            :id="`shop-${shopHost(shop.website_url)}`" type="checkbox" class="mt-2.5 h-5 w-5 shrink-0 accent-primary"
            :checked="isAdded(shop) || ticked.includes(shop.website_url)" :disabled="isAdded(shop)" @change="tick(shop)">
          <div class="min-w-0 flex-1 text-sm">
            <label :for="`shop-${shopHost(shop.website_url)}`" class="flex min-h-10 cursor-pointer flex-wrap items-center gap-x-2 font-medium">
              {{ shop.name }}
              <span v-if="isAdded(shop)" class="font-normal text-muted-foreground">Added already</span>
            </label>
            <p class="text-muted-foreground">
              {{ countryFlag(shop.country_code) }} {{ countryName(shop.country_code) }} ·
              <a :href="safeExternalUrl(shop.website_url)" target="_blank" rel="noopener noreferrer" class="underline underline-offset-4 hover:text-foreground">{{ shopHost(shop.website_url) }}</a>
            </p>
            <p v-for="line in linesOf(shop)" :key="line" class="text-muted-foreground">{{ line }}</p>
            <p v-if="!linesOf(shop).length" class="text-muted-foreground">Delivery price not known</p>
            <p v-if="shop.checked" class="text-xs text-muted-foreground">Checked {{ formatDate(shop.checked) }}</p>
          </div>
        </li>
      </ul>
      <p v-if="shops.length" class="text-xs text-muted-foreground">
        By name. The shop's own page has the last word on delivery. What a shop sells is not in the list.
      </p>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="!ticked.length || adding" data-testid="find-shops-add" @click="addTicked">
          {{ ticked.length ? `Add ${plural(ticked.length, 'shop')}` : 'Add shops' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
