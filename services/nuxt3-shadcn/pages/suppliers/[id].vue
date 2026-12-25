<script setup lang="ts">
/**
 * One supplier (#719): the shop's details, how its catalogue scrape is
 * doing, what has been spent there and the orders placed with it. The
 * supplier links on the order list, the order page, Spending, the shopping
 * list and the product grid all come here; they used to be a 404.
 *
 * The supplier can be edited here too (its delivery prices are asked for from
 * "Make it mine"); its scraper and starting a scrape stay on Supplier
 * Management (/suppliers). The data is `useSupplierDetail`'s.
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import SupplierEditDialog from '@/components/suppliers/SupplierEditDialog.vue'
import { useCurrency } from '@/composables/useCurrency'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { formatMoney } from '@/composables/orderTotals'
import { ORDER_STATUS_CONFIG, formatOrderDate } from '@/composables/orderDetail'
import { formatSupplierDate, formatSupplierStat, scraperLogStatusClass, supplierCurrencyOptions } from '@/composables/supplierPage'
import { parseSupplierId, supplierVatText, useSupplierDetail } from '@/composables/useSupplierDetail'
import { useSupplierScraper, type ScrapingSupplier } from '@/composables/useSupplierScraper'
import { errorMessage } from '~/lib/errors'
import { useHomeCountry } from '@/composables/useHomeCountry'
import { countryName } from '~/lib/countries'
import { deliveryLines } from '~/lib/makeItMine/delivery'
import { deliveryCountries } from '~/lib/shops'
import { plural } from '~/lib/plural'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const route = useRoute()
const { getCountryFlag, updateSupplier, formatPrice } = useSupplierScraper()

const supplierId = computed(() => parseSupplierId(route.params.id))
const {
  loading,
  error,
  notFound,
  supplier,
  lastScrape,
  scrapeError,
  catalogue,
  catalogueError,
  spending,
  spendingError,
  orders,
  ordersError,
  vatRates,
  vatUnknownRows,
  load,
} = useSupplierDetail(supplierId)

const { home, loadHome } = useHomeCountry()
onMounted(() => { load(); loadHome() })
watch(supplierId, load)

const { canWrite } = useCurrentUser()
const { supportedCurrencies } = useCurrency()
const { $toast: toast } = useNuxtApp()
const currencyOptions = supplierCurrencyOptions(supportedCurrencies)

/** The copy the dialog edits; the page keeps what is stored. */
const edited = ref<ScrapingSupplier | null>(null)
const editOpen = ref(false)
const edit = () => {
  edited.value = supplier.value && { ...supplier.value }
  editOpen.value = true
}
async function save() {
  if (!edited.value?.id) return
  try {
    supplier.value = await updateSupplier(edited.value.id, edited.value)
    editOpen.value = false
  } catch (e) {
    toast.error(errorMessage(e, tx('Failed to save the supplier')))
  }
}

/** What a parcel costs, one line each. */
const delivery = computed(() => {
  const shop = supplier.value
  return shop?.delivery ? deliveryLines(shop.delivery, (value) => formatPrice(value, shop.currency)) : []
})

const productsLink = computed(() => `/products?supplier=${supplierId.value}`)

/** "27%" from the orders; nothing to say without an order. */
const vatText = computed(() => supplierVatText(vatRates.value))

/** "running" -> "Running" for the badge. */
const statusWord = (status: string) => status.charAt(0).toUpperCase() + status.slice(1)
</script>

<template>
  <div class="w-full py-6 max-w-4xl space-y-6">
    <NuxtLink to="/suppliers" class="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground w-fit">
      <Icon name="lucide:arrow-left" class="h-4 w-4" /> Back to suppliers
    </NuxtLink>

    <div v-if="loading && !supplier" class="flex items-center justify-center py-20" data-testid="supplier-loading">
      <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
    </div>

    <Alert v-else-if="notFound" data-testid="supplier-not-found">
      <Icon name="lucide:search-x" class="h-4 w-4" />
      <AlertTitle>No such supplier</AlertTitle>
      <AlertDescription>
        It may have been deleted. <NuxtLink to="/suppliers" class="underline">See all suppliers</NuxtLink>
      </AlertDescription>
    </Alert>

    <Alert v-else-if="error" variant="destructive" data-testid="supplier-error">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" />
      <AlertTitle>Could not load the supplier</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>

    <template v-else-if="supplier">
      <!-- Header -->
      <header class="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div class="min-w-0">
          <h1 class="flex flex-wrap items-center gap-x-3 gap-y-1 text-2xl font-bold tracking-tight" data-testid="supplier-name">
            <span class="text-3xl" aria-hidden="true">{{ getCountryFlag(supplier.country_code) }}</span>
            <span class="break-words">{{ supplier.name }}</span>
            <Badge :variant="supplier.is_active ? 'default' : 'secondary'">
              {{ supplier.is_active ? 'Active' : 'Inactive' }}
            </Badge>
          </h1>
          <a
            v-if="supplier.website_url" :href="supplier.website_url" target="_blank" rel="noopener noreferrer"
            class="mt-1 inline-flex max-w-full items-center gap-1 text-sm text-muted-foreground hover:text-primary hover:underline"
            data-testid="supplier-website">
            <span class="truncate">{{ supplier.website_url }}</span>
            <Icon name="lucide:external-link" class="h-3.5 w-3.5 shrink-0" />
          </a>
        </div>
        <div class="flex shrink-0 flex-col gap-2 sm:flex-row">
          <Button v-if="canWrite" variant="outline" data-testid="supplier-edit" @click="edit">
            <Icon name="lucide:edit" class="mr-2 h-4 w-4" />
            Edit
          </Button>
          <NuxtLink :to="productsLink" data-testid="supplier-products-link">
            <Button variant="outline" class="w-full sm:w-auto">
              <Icon name="lucide:package" class="mr-2 h-4 w-4" />
              Products from this supplier
            </Button>
          </NuxtLink>
        </div>
      </header>

      <div class="grid gap-4 md:grid-cols-2">
        <!-- Details -->
        <Card data-testid="supplier-details">
          <CardHeader class="pb-2">
            <CardTitle class="text-base">Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl class="grid grid-cols-[auto,1fr] gap-x-4 gap-y-2 text-sm">
              <dt class="text-muted-foreground">Country</dt>
              <dd data-testid="supplier-country">
                <span aria-hidden="true">{{ getCountryFlag(supplier.country_code) }}</span> {{ supplier.country_code }}
              </dd>
              <dt class="text-muted-foreground">Currency</dt>
              <dd data-testid="supplier-currency">{{ supplier.currency }}</dd>
              <dt class="text-muted-foreground">VAT</dt>
              <dd data-testid="supplier-vat">
                <template v-if="vatText">
                  {{ vatText }} <span class="text-muted-foreground">on your orders</span>
                  <!-- A row with no rate is not guessed at 20 % (#766) -->
                  <span v-if="vatUnknownRows" class="text-muted-foreground" data-testid="supplier-vat-unknown">
                    · {{ plural(vatUnknownRows, 'row') }} with no VAT rate
                  </span>
                </template>
                <span v-else-if="vatUnknownRows" class="text-muted-foreground" data-testid="supplier-vat-unknown">
                  Unknown: {{ plural(vatUnknownRows, 'row') }} with no VAT rate
                </span>
                <span v-else class="text-muted-foreground">No orders yet</span>
              </dd>
              <dt class="text-muted-foreground">Delivers to</dt>
              <dd data-testid="supplier-delivers-to-list">{{ deliveryCountries(supplier, home).map(countryName).join(', ') || 'Nowhere' }}</dd>
              <dt class="text-muted-foreground">Delivery</dt>
              <dd data-testid="supplier-delivery-prices">
                <span v-for="line in delivery" :key="line" class="block">{{ line }}</span>
                <span v-if="!delivery.length" class="text-muted-foreground">Not entered</span>
              </dd>
              <template v-if="supplier.contact_email">
                <dt class="text-muted-foreground">Email</dt>
                <dd class="break-all"><a :href="`mailto:${supplier.contact_email}`" class="hover:underline">{{ supplier.contact_email }}</a></dd>
              </template>
              <template v-if="supplier.contact_phone">
                <dt class="text-muted-foreground">Phone</dt>
                <dd>{{ supplier.contact_phone }}</dd>
              </template>
            </dl>
            <p v-if="supplier.notes" class="mt-3 whitespace-pre-line text-sm text-muted-foreground">{{ supplier.notes }}</p>
          </CardContent>
        </Card>

        <!-- Scrape -->
        <Card data-testid="supplier-scrape">
          <CardHeader class="pb-2">
            <CardTitle class="text-base">Catalogue scrape</CardTitle>
          </CardHeader>
          <CardContent class="space-y-3 text-sm">
            <p v-if="catalogueError" class="text-destructive">{{ catalogueError }}</p>
            <div v-else-if="catalogue" class="flex flex-wrap gap-x-6 gap-y-1" data-testid="supplier-catalogue">
              <span><span class="text-lg font-semibold tabular-nums">{{ formatSupplierStat(catalogue.products) }}</span> {{ catalogue.products === 1 ? 'product' : 'products' }}</span>
              <span><span class="text-lg font-semibold tabular-nums">{{ formatSupplierStat(catalogue.inStock) }}</span> in stock</span>
            </div>

            <p v-if="scrapeError" class="text-destructive">{{ scrapeError }}</p>
            <div v-else-if="lastScrape" class="space-y-1" data-testid="supplier-last-scrape">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-muted-foreground">Last scrape</span>
                <span
                  class="rounded-full px-2 py-0.5 text-xs font-medium"
                  :class="scraperLogStatusClass(lastScrape)"
                  data-testid="supplier-scrape-status">{{ statusWord(lastScrape.status) }}</span>
              </div>
              <p data-testid="supplier-scrape-started">Started {{ formatSupplierDate(lastScrape.started_at) }}</p>
              <p data-testid="supplier-scrape-found">
                {{ plural(lastScrape.products_found, 'product') }} found{{ lastScrape.status === 'running' ? ' so far' : '' }}<template v-if="lastScrape.status !== 'running'">: {{ lastScrape.products_created }} new, {{ lastScrape.products_updated }} updated</template>
              </p>
              <p v-if="lastScrape.log_message" class="text-xs text-muted-foreground break-words">{{ lastScrape.log_message }}</p>
            </div>
            <p v-else class="text-muted-foreground" data-testid="supplier-never-scraped">Never scraped.</p>
          </CardContent>
        </Card>
      </div>

      <SupplierEditDialog v-model:open="editOpen" :supplier="edited" :currency-options="currencyOptions" @save="save" />

      <!-- Spending -->
      <Card data-testid="supplier-spending">
        <CardHeader class="flex flex-row items-center justify-between gap-2 pb-2">
          <CardTitle class="text-base">What you have spent here</CardTitle>
          <NuxtLink to="/inventory/spending" class="text-sm text-muted-foreground hover:text-primary hover:underline">All spending</NuxtLink>
        </CardHeader>
        <CardContent class="text-sm">
          <p v-if="spendingError" class="text-destructive">{{ spendingError }}</p>
          <div v-else-if="spending" class="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <div class="text-muted-foreground">Incl. VAT</div>
              <div class="text-lg font-semibold tabular-nums" data-testid="supplier-spent-gross">{{ formatMoney(spending.gross) }}</div>
            </div>
            <div>
              <div class="text-muted-foreground">Excl. VAT</div>
              <div class="text-lg font-semibold tabular-nums" data-testid="supplier-spent-ex-vat">{{ formatMoney(spending.ex_vat) }}</div>
            </div>
            <div>
              <div class="text-muted-foreground">VAT</div>
              <div class="text-lg font-semibold tabular-nums" data-testid="supplier-spent-vat">{{ formatMoney(spending.vat) }}</div>
            </div>
            <div>
              <div class="text-muted-foreground">Orders</div>
              <div class="text-lg font-semibold tabular-nums" data-testid="supplier-spent-orders">{{ spending.orders }}</div>
            </div>
          </div>
          <p v-else class="text-muted-foreground" data-testid="supplier-no-spending">Nothing spent here yet.</p>
        </CardContent>
      </Card>

      <!-- Orders -->
      <Card data-testid="supplier-orders">
        <CardHeader class="pb-2">
          <CardTitle class="text-base">
            Orders<span v-if="orders.length" class="font-normal text-muted-foreground"> · {{ orders.length }}</span>
          </CardTitle>
        </CardHeader>
        <CardContent class="text-sm">
          <p v-if="ordersError" class="text-destructive">{{ ordersError }}</p>
          <p v-else-if="!orders.length" class="text-muted-foreground" data-testid="supplier-no-orders">No orders from this supplier yet.</p>
          <ul v-else class="divide-y">
            <li v-for="order in orders" :key="order.key">
              <NuxtLink
                :to="order.path"
                class="flex items-center gap-3 py-3 hover:bg-muted/40 -mx-2 px-2 rounded-md"
                :data-testid="`supplier-order-${order.ref}`">
                <div class="min-w-0 flex-1">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="font-medium break-all">{{ order.ref }}</span>
                    <Badge :class="ORDER_STATUS_CONFIG[order.status].color">
                      {{ ORDER_STATUS_CONFIG[order.status].label }}
                    </Badge>
                  </div>
                  <div class="mt-0.5 text-xs text-muted-foreground">
                    {{ formatOrderDate(order.ordered_at) }} · {{ plural(order.items.length, 'item') }}
                  </div>
                </div>
                <div class="text-right shrink-0">
                  <div class="font-semibold tabular-nums">{{ formatMoney(order.total_gross) }}</div>
                  <div v-if="order.original_total" class="text-xs text-muted-foreground">{{ order.original_total }}</div>
                </div>
                <Icon name="lucide:chevron-right" class="h-4 w-4 shrink-0 text-muted-foreground" />
              </NuxtLink>
            </li>
          </ul>
        </CardContent>
      </Card>
    </template>
  </div>
</template>
