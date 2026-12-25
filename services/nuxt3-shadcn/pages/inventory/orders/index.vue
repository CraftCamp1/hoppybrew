<script setup lang="ts">
/**
 * Orders: the shopping list's rows grouped into orders by their supplier and
 * order reference (#701), newest first, with the totals with and without VAT.
 * Each order is a link to its page (#697). Cancelled orders are listed apart
 * on request and left out of the totals. Laid out by the shared list-page
 * scaffold (#122).
 */
import { errorMessage } from '~/lib/errors'
import { plural } from '~/lib/plural'
import { formatDate as formatAppDate } from '~/lib/dates'
import type { WantedItem } from '~/composables/useInventoryLedger'
import { groupOrders, orderListTotals, type VirtualOrder } from '~/composables/orderList'
import { formatShoppingListCurrency, linkedProductImageMap } from '@/composables/shoppingList'
import ListPage from '@/components/list/ListPage.vue'
import ListTotalCard from '@/components/list/ListTotalCard.vue'
import OrderListCard from '@/components/inventory/order/OrderListCard.vue'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const router = useRouter()
const inventoryLedger = useInventoryLedger()
const { buildUrl } = useApiConfig()

const loading = ref(true)
const error = ref<string | null>(null)
const allItems = ref<WantedItem[]>([])

onMounted(async () => {
    try {
        await loadItems()
    } catch (e) {
        error.value = errorMessage(e, tx('Failed to load orders'))
    } finally {
        loading.value = false
    }
})

const loadItems = async () => {
    // Received rows too (#613): an order stays in the history once its
    // items have arrived, with its total. Cancelled ones too (#701), shown
    // apart.
    allItems.value = await inventoryLedger.fetchOrderItems({ cancelled: true })
}

// The rows' own linked products (#722.1), stored pictures first; the first
// 1000 products of the catalogue were loaded for them before.
const productImageById = computed(() => linkedProductImageMap(allItems.value, buildUrl))

const getItemImage = (item: WantedItem) =>
    item.product_id ? (productImageById.value.get(item.product_id) ?? null) : null

const getItemName = (item: WantedItem) =>
    item.custom_name || item.product_name || item.stock_item_name || tx('Unknown Item')

// Orders by (supplier, reference) (#701); a cancelled order is listed apart
// and in no total.
const allOrders = computed(() => groupOrders(allItems.value))
const orders = computed(() => allOrders.value.filter(o => o.status !== 'cancelled'))
const cancelledOrders = computed(() => allOrders.value.filter(o => o.status === 'cancelled'))
const showCancelled = ref(false)

// Each row at its own VAT rate (#688); a row from before is 20 %.
const orderTotals = computed(() => orderListTotals(orders.value))

const statusConfig = {
    ordered:            { label: tx('Ordered'),            color: 'bg-malt text-malt-foreground', textColor: 'text-malt', icon: 'lucide:clock' },
    partially_shipped:  { label: tx('Partially Shipped'),  color: 'bg-water text-water-foreground', textColor: 'text-water', icon: 'lucide:truck' },
    shipped:            { label: tx('Shipped'),             color: 'bg-water text-water-foreground', textColor: 'text-water', icon: 'lucide:truck' },
    received:           { label: tx('Received'),            color: 'bg-good text-good-foreground',  textColor: 'text-good',  icon: 'lucide:circle-check' },
    cancelled:          { label: tx('Cancelled'),           color: 'bg-neutral text-neutral-foreground',   textColor: 'text-muted-foreground',   icon: 'lucide:circle-x' },
} satisfies Record<VirtualOrder['status'], unknown>

// The shopping list's: euros, "–" for nothing.
const formatCurrency = formatShoppingListCurrency

const vatLines = (incVat: number, exVat: number, label: string) => [
    tx('excl. VAT: {0}', [formatCurrency(exVat)]),
    `${label}: ${formatCurrency(incVat - exVat)}`,
]

// The app's one date format, in the browser's locale (lib/dates).
const formatDate = (date?: string) => formatAppDate(date)
</script>

<template>
    <ListPage
        title="Orders"
        icon="lucide:package"
        description="Purchase orders grouped by supplier and reference"
        :count="plural(orders.length, 'order')"
        :loading="loading"
        loading-label="Loading orders…"
        :error="error"
        :empty="allOrders.length === 0"
        empty-icon="lucide:package"
        empty-title="No orders yet"
        empty-description="Orders appear here once you mark items as ordered with an order reference.">
        <template #actions>
            <Button variant="outline" @click="router.push('/inventory/spending')">
                <Icon name="lucide:chart-column" class="w-4 h-4 mr-2" />
                Spending
            </Button>
            <Button variant="outline" @click="router.push('/inventory/shopping-list')">
                <Icon name="lucide:shopping-cart" class="w-4 h-4 mr-2" />
                Shopping List
            </Button>
        </template>

        <!-- VAT summary -->
        <template #stats>
            <div v-if="orders.length" class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <ListTotalCard
                    label="Pending"
                    icon="lucide:clock"
                    icon-class="text-malt"
                    :count="orderTotals.pendingCount"
                    :total="formatCurrency(orderTotals.pendingIncVat)"
                    :lines="vatLines(orderTotals.pendingIncVat, orderTotals.pendingExVat, orderTotals.pendingVatLabel)" />
                <ListTotalCard
                    label="Received"
                    icon="lucide:circle-check"
                    icon-class="text-good"
                    :count="orderTotals.receivedCount"
                    :total="formatCurrency(orderTotals.receivedIncVat)"
                    :lines="vatLines(orderTotals.receivedIncVat, orderTotals.receivedExVat, orderTotals.receivedVatLabel)" />
                <ListTotalCard
                    label="Total"
                    icon="lucide:package"
                    :count="orderTotals.totalCount"
                    :total="formatCurrency(orderTotals.totalIncVat)"
                    :lines="vatLines(orderTotals.totalIncVat, orderTotals.totalExVat, orderTotals.totalVatLabel)" />
            </div>
        </template>

        <template #empty-action>
            <Button @click="router.push('/inventory/shopping-list')">
                <Icon name="lucide:shopping-cart" class="w-4 h-4 mr-2" />Go to Shopping List
            </Button>
        </template>

        <!-- Order list: each card is a link to its order (#697) -->
        <div class="space-y-4">
            <OrderListCard
                v-for="order in orders" :key="order.key"
                :order="order"
                :status-label="statusConfig[order.status].label"
                :status-color="statusConfig[order.status].color"
                :total-text="formatCurrency(order.total_gross)"
                :ex-vat-text="formatCurrency(order.total_cost)"
                :date-text="formatDate(order.ordered_at)"
                :item-image="getItemImage"
                :item-name="getItemName" />
        </div>

        <!-- Cancelled orders (#701): apart, and in no total -->
        <section v-if="cancelledOrders.length" class="mt-6 space-y-4" data-testid="cancelled-orders">
            <Button
                variant="ghost" size="sm" :aria-expanded="showCancelled"
                data-testid="cancelled-orders-toggle"
                @click="showCancelled = !showCancelled">
                <Icon :name="showCancelled ? 'lucide:chevron-down' : 'lucide:chevron-right'" class="w-4 h-4 mr-1" />
                {{ showCancelled ? 'Hide' : 'Show' }} cancelled orders ({{ cancelledOrders.length }})
            </Button>
            <template v-if="showCancelled">
                <p class="text-sm text-muted-foreground">Not counted in the totals above.</p>
                <OrderListCard
                    v-for="order in cancelledOrders" :key="order.key"
                    class="opacity-70"
                    :order="order"
                    :status-label="statusConfig[order.status].label"
                    :status-color="statusConfig[order.status].color"
                    :total-text="formatCurrency(order.total_gross)"
                    :ex-vat-text="formatCurrency(order.total_cost)"
                    :date-text="formatDate(order.ordered_at)"
                    :item-image="getItemImage"
                    :item-name="getItemName" />
            </template>
        </section>
    </ListPage>
</template>
