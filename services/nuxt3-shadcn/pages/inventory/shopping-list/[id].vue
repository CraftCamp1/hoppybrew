<script setup lang="ts">
import type { WantedItem, WantedItemPriority, MarkAsOrderedInput, MarkAsShippedInput, ReceiveOrderInput } from '~/composables/useInventoryLedger'
import { emptyReceiveForm, productPackLabel, receiveFormFor, shoppingListUnitChoices, wantedRowDeletable, wantedStatusTimeline } from '~/composables/shoppingList'
import type { WantedTimelineState } from '~/composables/shoppingList'
import { isNonStockLine } from '~/composables/orderDetail'
import { formatMoney } from '~/composables/orderTotals'
import { productImageSrc } from '~/composables/productImage'
import { errorMessage } from '~/lib/errors'
import { withIds } from '~/lib/withIds'
import { formatDate as formatAppDate } from '~/lib/dates'

definePageMeta({ layout: 'default' })

const route = useRoute()
const router = useRouter()
const itemId = parseInt(route.params.id as string)
type ToastApi = { success: (m: string) => void; error: (m: string) => void }
const toast = useNuxtApp().$toast as ToastApi | undefined

const inventoryLedger = useInventoryLedger()
const { suppliers, fetchSuppliers } = useSupplierScraper()
const { buildUrl } = useApiConfig()
const { user, load: loadUser } = useCurrentUser()

// A viewer reads the item and the API refuses every change (#589), as on the
// list (#581): no Delete, no workflow steps, the details as text, and a note
// saying so. The suppliers only feed Mark as Ordered, and a viewer may not
// read them, so a viewer does not ask.
const readOnly = computed(() => user.value?.role === 'viewer')

const item = ref<WantedItem | null>(null)
const loading = ref(true)
const saving = ref(false)
const error = ref<string | null>(null)

// The row is asked for by id (#607). It used to be picked out of the list,
// which holds only the active rows, so a row that had just been received --
// or a received or cancelled one opened from the list's status filter -- was
// "not found".
const loadItem = async () => {
    loading.value = true
    error.value = null
    try {
        if (!Number.isInteger(itemId)) throw Object.assign(new Error('Item not found'), { status: 404 })
        item.value = await inventoryLedger.fetchWantedItem(itemId)
    } catch (e) {
        item.value = null
        const missing = typeof e === 'object' && e !== null && 'status' in e && e.status === 404
        error.value = missing ? 'Item not found' : errorMessage(e, 'Failed to load item')
    } finally {
        loading.value = false
    }
}

// After a step the page shows the step's answer: since #613 each one answers
// with the row as `fetchWantedItem` gives it, linked names and all (Receive
// in its `item`). #607 read the row again after every step, because the
// answers had no names and a product row lost its title.

// Received and cancelled are where a row ends: no step is left, and a
// received row's purchase is already on the stock ledger. Such a row is
// shown, with its details as text.
const closed = computed(() => item.value?.status === 'received' || item.value?.status === 'cancelled')
const detailsAsText = computed(() => readOnly.value || closed.value)

// Receive is offered from wanted and ordered too, as the API and the list
// allow (#613): what came in without being marked ordered or shipped. Before
// it is shipped the form waits behind "Receive now", so a wanted row does
// not open with two forms; a shipped row shows it straight away.
const canReceive = computed(() =>
    !readOnly.value && ['wanted', 'ordered', 'shipped'].includes(item.value?.status ?? ''))
const receiveOpen = ref(false)
const showReceiveForm = computed(() => item.value?.status === 'shipped' || receiveOpen.value)

// A shipping, fee, discount or refund line is not goods (#701.2): it is
// marked received with no stock item, as on the order page (#715.3). Receive
// used to make an "other" stock item of it.
const nonStockLine = computed(() => !!item.value && isNonStockLine(item.value))

// A row received into stock cannot be deleted (#613): it is the record of its
// purchase, which is on the stock ledger. A received row with nothing on the
// ledger -- an imported order's, a line received without stock -- can be, as
// on the order page (#701.3, #715.3).
const canDelete = computed(() => !readOnly.value && !!item.value && wantedRowDeletable(item.value))
const onStockLedger = computed(() => item.value?.status === 'received' && !wantedRowDeletable(item.value))

onMounted(async () => {
    // Who is signed in first (cached after the sidebar's call).
    await loadUser()
    await Promise.all([
        loadItem(),
        readOnly.value ? Promise.resolve([]) : fetchSuppliers(),
    ])
})

// --- linked product ---
// It comes with the row (#722.1); it was looked up in the first 1000
// products of the catalogue, and most of a full scrape was not there.
const linkedProduct = computed(() => item.value?.linked_product ?? null)
const linkedProductImage = computed(() => (linkedProduct.value ? productImageSrc(linkedProduct.value, buildUrl) : null))
// In the product's own currency (#719.3): 3,490 HUF read "3.490,00 €".
const linkedProductPrice = computed(() =>
    linkedProduct.value ? formatMoney(linkedProduct.value.price, (linkedProduct.value.currency || 'EUR').toUpperCase()) : '')

// --- editable fields ---
const editForm = ref({
    quantity: 0,
    unit: '',
    priority: 'normal' as WantedItemPriority,
    reason: '',
    notes: '',
    price_notes: '',
    estimated_cost: null as number | null,
})

watch(item, (val) => {
    if (!val) return
    editForm.value = {
        quantity: val.quantity,
        unit: val.unit || '',
        priority: val.priority,
        reason: val.reason || '',
        notes: val.notes || '',
        price_notes: val.price_notes || '',
        estimated_cost: val.estimated_cost ?? null,
    }
}, { immediate: true })

const saveDetails = async () => {
    if (!item.value) return
    saving.value = true
    try {
        // As typed: `updateWantedItem` sends an emptied field as null, which
        // clears it (#538). `|| undefined` left it out, so a cleared reason or
        // note came back on reload, and a cleared cost was sent as '' and
        // refused.
        // A new quantity or unit has its estimate worked out again by the API
        // (#613), unless the estimate was changed here too; the answer shows it.
        item.value = await inventoryLedger.updateWantedItem(item.value.id, {
            quantity: editForm.value.quantity,
            unit: editForm.value.unit,
            priority: editForm.value.priority,
            reason: editForm.value.reason,
            notes: editForm.value.notes,
            estimated_cost: editForm.value.estimated_cost,
        })
        toast?.success('Saved')
    } catch (e) {
        toast?.error(errorMessage(e, 'Failed to save'))
    } finally {
        saving.value = false
    }
}

// --- workflow forms ---
// No supplier is null, so the Select shows "Select supplier" (#595: 0 left
// it blank).
const orderForm = ref<MarkAsOrderedInput>({ supplier_id: null, order_reference: '', order_cost: undefined, notes: '' })
const shipForm = ref<MarkAsShippedInput>({ tracking_number: '', expected_delivery: '', notes: '' })
const receiveForm = ref<ReceiveOrderInput>(emptyReceiveForm())

// The suppliers the Select can offer: a row with no id has nothing to pick it by.
const supplierOptions = computed(() => withIds(suppliers.value))

watch(item, (val) => {
    if (!val) return
    orderForm.value.supplier_id = val.ordered_from_supplier_id || null
    orderForm.value.order_reference = val.order_reference || ''
    orderForm.value.order_cost = val.order_cost ?? undefined
    shipForm.value.tracking_number = val.tracking_number || ''
    shipForm.value.expected_delivery = val.expected_delivery || ''
}, { immediate: true })

// Receiving a row counted in packs pre-fills packs × pack size in the
// product's unit (#595), so it waits for the product as well as the row.
watch([item, linkedProduct], ([val, product]) => {
    if (val) receiveForm.value = receiveFormFor(val, product)
}, { immediate: true })

const markOrdered = async () => {
    if (!item.value || !orderForm.value.supplier_id) return
    saving.value = true
    try {
        item.value = await inventoryLedger.markAsOrdered(item.value.id, orderForm.value)
        toast?.success('Marked as ordered')
    } catch (e) { toast?.error(errorMessage(e, 'Failed')) } finally { saving.value = false }
}

const markShipped = async () => {
    if (!item.value) return
    saving.value = true
    try {
        item.value = await inventoryLedger.markAsShipped(item.value.id, shipForm.value)
        toast?.success('Marked as shipped')
    } catch (e) { toast?.error(errorMessage(e, 'Failed')) } finally { saving.value = false }
}

const markLineReceived = async () => {
    if (!item.value) return
    saving.value = true
    try {
        item.value = await inventoryLedger.receiveWithoutStock(item.value.id)
        receiveOpen.value = false
        toast?.success('Marked received')
    } catch (e) { toast?.error(errorMessage(e, 'Failed')) } finally { saving.value = false }
}

const receiveOrder = async () => {
    if (!item.value) return
    saving.value = true
    try {
        const answer = await inventoryLedger.receiveOrder(item.value.id, receiveForm.value)
        item.value = answer.item
        receiveOpen.value = false
        toast?.success('Received and added to inventory')
    } catch (e) { toast?.error(errorMessage(e, 'Failed')) } finally { saving.value = false }
}

const deleteItem = async () => {
    if (!item.value || !confirm('Remove this item from the shopping list?')) return
    try {
        await inventoryLedger.deleteWantedItem(item.value.id)
        router.push('/inventory/shopping-list')
    } catch (e) { toast?.error(errorMessage(e, 'Failed to delete')) }
}

// --- status config ---
// Which steps the item went through (#624): a step it skipped -- received
// straight from the list, say -- is not shown as done.
const timeline = computed(() => (item.value ? wantedStatusTimeline(item.value) : []))
const stepReached = (state: WantedTimelineState) => state === 'done' || state === 'current'

const priorityConfig: Record<string, { label: string; badge: string }> = {
    low:    { label: 'Low',    badge: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300' },
    normal: { label: 'Normal', badge: 'bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300' },
    high:   { label: 'High',   badge: 'bg-orange-100 text-orange-700 dark:bg-orange-900 dark:text-orange-300' },
    urgent: { label: 'Urgent', badge: 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300' },
}

// The app's one date format, in the browser's locale (lib/dates).
const formatDate = (d?: string) => formatAppDate(d)
const formatCurrency = (v?: number | null) => (v == null || isNaN(v) || v === 0) ? '–' : new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(v)
</script>

<template>
    <div class="w-full py-6 max-w-3xl space-y-6">
        <!-- Back -->
        <NuxtLink to="/inventory/shopping-list" class="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground w-fit pointer-coarse:min-h-10">
            <Icon name="lucide:arrow-left" class="h-4 w-4" /> Back to Shopping List
        </NuxtLink>

        <!-- Loading -->
        <div v-if="loading" class="flex items-center justify-center py-20">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
        </div>

        <!-- Error -->
        <Alert v-else-if="error" variant="destructive">
            <Icon name="lucide:triangle-alert" class="h-4 w-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <template v-else-if="item">
            <!-- Header -->
            <div class="flex items-start justify-between gap-4">
                <div>
                    <h1 class="text-2xl font-bold tracking-tight">
                        {{ item.custom_name || item.product_name || 'Shopping List Item' }}
                    </h1>
                    <div class="flex items-center gap-2 mt-1">
                        <Badge :class="priorityConfig[item.priority]?.badge">{{ priorityConfig[item.priority]?.label }}</Badge>
                        <Badge variant="outline">{{ item.category || 'Other' }}</Badge>
                        <Badge v-if="item.status === 'cancelled'" variant="secondary">Cancelled</Badge>
                        <span class="text-sm text-muted-foreground">{{ item.quantity }} {{ item.unit }}</span>
                    </div>
                </div>
                <Button
                    v-if="canDelete" variant="ghost" size="icon" title="Remove from shopping list"
                    class="text-destructive hover:text-destructive hover:bg-destructive/10" @click="deleteItem">
                    <Icon name="lucide:trash" class="h-4 w-4" />
                </Button>
            </div>

            <Alert v-if="readOnly" data-testid="shopping-list-item-read-only">
                <Icon name="lucide:triangle-alert" class="h-4 w-4" />
                <AlertTitle>Read-only account</AlertTitle>
                <AlertDescription>
                    You can look at this item, but a viewer cannot order, receive, change or remove it.
                </AlertDescription>
            </Alert>

            <!-- A received or cancelled item: nothing left to do on it (#607). -->
            <Alert v-else-if="closed" data-testid="shopping-list-item-closed">
                <Icon name="lucide:info" class="h-4 w-4" />
                <AlertTitle>{{ item.status === 'received' ? 'Received' : 'Cancelled' }}</AlertTitle>
                <AlertDescription>
                    <template v-if="item.status === 'received' && onStockLedger">
                        This item was received{{ item.received_at ? ` on ${formatDate(item.received_at)}` : '' }}
                        and its purchase is on the stock ledger, so it is shown as it was received
                        and kept as the record of that order: it cannot be deleted.
                    </template>
                    <template v-else-if="item.status === 'received'">
                        This item was received{{ item.received_at ? ` on ${formatDate(item.received_at)}` : '' }}
                        with nothing on the stock ledger, so it is shown as it was received.
                    </template>
                    <template v-else>
                        This item was cancelled, so it is shown as it was.
                    </template>
                </AlertDescription>
            </Alert>

            <!-- Product Card (if linked) -->
            <Card
v-if="linkedProduct" class="cursor-pointer hover:border-primary/50 transition-colors"
                @click="router.push(`/products/${linkedProduct.id}`)">
                <CardContent class="pt-4 flex items-center gap-4">
                    <div v-if="linkedProductImage" class="w-20 h-20 rounded-lg overflow-hidden border bg-white flex-shrink-0">
                        <img
:src="linkedProductImage" :alt="linkedProduct.name ?? ''"
                            class="w-full h-full object-contain" loading="lazy" />
                    </div>
                    <div v-else class="w-20 h-20 rounded-lg border bg-muted flex items-center justify-center flex-shrink-0">
                        <Icon name="lucide:package" class="h-8 w-8 text-muted-foreground" />
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="font-semibold flex items-center gap-2">
                            {{ linkedProduct.name }}
                            <Icon name="lucide:external-link" class="h-3 w-3 text-muted-foreground" />
                        </div>
                        <div class="text-sm text-muted-foreground">{{ item.supplier_name }}</div>
                        <div v-if="linkedProduct.price" class="text-sm font-medium mt-1" data-testid="shopping-list-item-product-price">
                            {{ linkedProductPrice }}
                            <span v-if="linkedProduct.package_size" class="text-muted-foreground font-normal">
                                / {{ productPackLabel(linkedProduct) }}
                            </span>
                        </div>
                    </div>
                </CardContent>
            </Card>

            <!-- Status Timeline -->
            <Card>
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Status</CardTitle>
                </CardHeader>
                <CardContent>
                    <div class="flex items-start gap-0">
                        <template v-for="(step, idx) in timeline" :key="step.key">
                            <div class="flex flex-col items-center gap-1" :data-testid="`status-step-${step.key}`" :data-state="step.state">
                                <div
class="w-9 h-9 rounded-full flex items-center justify-center border-2 transition-colors"
                                    :class="stepReached(step.state)
                                        ? 'border-primary bg-primary text-primary-foreground'
                                        : step.state === 'skipped'
                                            ? 'border-dashed border-muted-foreground/40 bg-background text-muted-foreground/60'
                                            : 'border-muted bg-background text-muted-foreground'">
                                    <Icon :name="step.icon" class="h-4 w-4" />
                                </div>
                                <span class="text-xs text-center" :class="stepReached(step.state) ? 'font-medium' : 'text-muted-foreground'">
                                    {{ step.label }}
                                </span>
                                <span v-if="step.state === 'skipped'" class="text-[10px] leading-none text-muted-foreground">skipped</span>
                            </div>
                            <div
v-if="idx < timeline.length - 1" class="flex-1 h-0.5 mt-[17px] mx-1 transition-colors"
                                :class="stepReached(timeline[idx + 1].state) ? 'bg-primary' : 'bg-muted'" />
                        </template>
                    </div>
                </CardContent>
            </Card>

            <!-- Workflow: Mark as Ordered -->
            <Card v-if="!readOnly && item.status === 'wanted'">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:clock" class="h-4 w-4 text-yellow-500" />
                        Mark as Ordered
                    </CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Supplier *</Label>
                            <Select v-model="orderForm.supplier_id">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select supplier" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="s in supplierOptions" :key="s.id" :value="s.id">{{ s.name }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-1.5">
                            <Label>Order Reference</Label>
                            <Input v-model="orderForm.order_reference" placeholder="e.g. ORD-12345" />
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Order Cost (€)</Label>
                            <Input v-model.number="orderForm.order_cost" type="number" min="0" step="0.01" placeholder="0.00" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Notes</Label>
                            <Input v-model="orderForm.notes" placeholder="Optional" />
                        </div>
                    </div>
                    <Button :disabled="saving || !orderForm.supplier_id" class="w-full" @click="markOrdered">
                        <Icon name="lucide:clock" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark as Ordered' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Workflow: Mark as Shipped -->
            <Card v-if="!readOnly && item.status === 'ordered'">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:truck" class="h-4 w-4 text-purple-500" />
                        Mark as Shipped
                    </CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Tracking Number</Label>
                            <Input v-model="shipForm.tracking_number" placeholder="e.g. 1Z999AA…" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Expected Delivery</Label>
                            <Input v-model="shipForm.expected_delivery" type="date" />
                        </div>
                    </div>
                    <div class="space-y-1.5">
                        <Label>Notes</Label>
                        <Input v-model="shipForm.notes" placeholder="Optional" />
                    </div>
                    <Button :disabled="saving" class="w-full" @click="markShipped">
                        <Icon name="lucide:truck" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark as Shipped' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Workflow: Receive (from wanted and ordered too, #613) -->
            <Card v-if="canReceive">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:circle-check" class="h-4 w-4 text-green-500" />
                        Receive Order
                    </CardTitle>
                </CardHeader>
                <!-- Not goods (#701.2, #715.3): marked received, no stock item -->
                <CardContent v-if="nonStockLine" class="space-y-3" data-testid="shopping-list-item-mark-received">
                    <p class="text-sm text-muted-foreground">
                        A {{ item.category }} line is not goods: it is marked received with no inventory item.
                    </p>
                    <Button variant="outline" class="w-full" :disabled="saving" @click="markLineReceived">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark received' }}
                    </Button>
                </CardContent>
                <CardContent v-else-if="!showReceiveForm" class="space-y-3">
                    <p class="text-sm text-muted-foreground">
                        Already arrived? It can be received without marking it
                        {{ item.status === 'wanted' ? 'ordered or shipped' : 'shipped' }} first.
                    </p>
                    <Button variant="outline" class="w-full" @click="receiveOpen = true">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        Receive now
                    </Button>
                </CardContent>
                <CardContent v-else class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Received Quantity *</Label>
                            <Input v-model.number="receiveForm.received_quantity" type="number" min="0" step="any" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Unit</Label>
                            <Select v-model="receiveForm.unit">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="u in shoppingListUnitChoices(receiveForm.unit)" :key="u" :value="u">{{ u }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Unit Cost (€) *</Label>
                            <Input v-model.number="receiveForm.unit_cost" type="number" min="0" step="0.01" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Lot Number</Label>
                            <Input v-model="receiveForm.lot_number" placeholder="Optional" />
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Expiry Date</Label>
                            <Input v-model="receiveForm.expiry_date" type="date" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Storage Location</Label>
                            <Input v-model="receiveForm.storage_location" placeholder="e.g. Freezer" />
                        </div>
                    </div>
                    <div v-if="!item.stock_item_id" class="flex items-center gap-2">
                        <Checkbox id="create-stock" v-model:checked="receiveForm.create_stock_item" />
                        <Label for="create-stock" class="font-normal cursor-pointer">Create inventory item</Label>
                    </div>
                    <div v-if="receiveForm.create_stock_item && !item.stock_item_id" class="space-y-1.5">
                        <Label>Inventory Item Name</Label>
                        <Input v-model="receiveForm.stock_item_name" />
                    </div>
                    <Button :disabled="saving || !receiveForm.received_quantity" class="w-full" @click="receiveOrder">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Receive & Add to Inventory' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Order / Shipping audit info (read-only when past that stage) -->
            <Card v-if="item.ordered_at || item.shipped_at || item.received_at">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Order History</CardTitle>
                </CardHeader>
                <CardContent>
                    <dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
                        <template v-if="item.ordered_at">
                            <dt class="text-muted-foreground">Ordered</dt>
                            <dd>{{ formatDate(item.ordered_at) }}</dd>
                            <dt class="text-muted-foreground">Supplier</dt>
                            <dd>{{ item.supplier_name || '–' }}</dd>
                            <dt class="text-muted-foreground">Order Ref.</dt>
                            <dd>{{ item.order_reference || '–' }}</dd>
                            <dt class="text-muted-foreground">Order Cost</dt>
                            <dd>{{ formatCurrency(item.order_cost) }}</dd>
                        </template>
                        <template v-if="item.shipped_at">
                            <dt class="text-muted-foreground">Shipped</dt>
                            <dd>{{ formatDate(item.shipped_at) }}</dd>
                            <dt class="text-muted-foreground">Tracking No.</dt>
                            <dd>{{ item.tracking_number || '–' }}</dd>
                            <dt class="text-muted-foreground">Expected Delivery</dt>
                            <dd>{{ item.expected_delivery ? formatDate(item.expected_delivery) : '–' }}</dd>
                        </template>
                        <template v-if="item.received_at">
                            <dt class="text-muted-foreground">Received</dt>
                            <dd>{{ formatDate(item.received_at) }}</dd>
                            <dt class="text-muted-foreground">Qty Received</dt>
                            <dd>{{ item.received_quantity }} {{ item.received_unit || item.unit }}</dd>
                            <!-- The stock item the purchase went to (#613); rows
                                 received before then do not know it. -->
                            <template v-if="item.stock_item_id">
                                <dt class="text-muted-foreground">Inventory Item</dt>
                                <dd>
                                    <NuxtLink
                                        :to="`/inventory/items/${item.stock_item_id}`"
                                        data-testid="shopping-list-item-stock-item"
                                        class="relative inline-block text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-3 pointer-coarse:after:inset-x-0">{{ item.stock_item_name || 'Open in inventory' }}</NuxtLink>
                                </dd>
                            </template>
                        </template>
                    </dl>
                </CardContent>
            </Card>

            <!-- Edit Details -->
            <Card>
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Item Details</CardTitle>
                </CardHeader>
                <!-- A viewer reads the details; the form is a writer's (#589),
                     and only while the item is still open (#607). -->
                <CardContent v-if="detailsAsText">
                    <dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm" data-testid="shopping-list-item-details">
                        <dt class="text-muted-foreground">Quantity</dt>
                        <dd>{{ item.quantity }} {{ item.unit }}</dd>
                        <dt class="text-muted-foreground">Priority</dt>
                        <dd>{{ priorityConfig[item.priority]?.label ?? item.priority }}</dd>
                        <dt class="text-muted-foreground">Est. Cost</dt>
                        <dd>{{ formatCurrency(item.estimated_cost) }}</dd>
                        <dt class="text-muted-foreground">Reason</dt>
                        <dd>{{ item.reason || '–' }}</dd>
                        <dt class="text-muted-foreground">Notes</dt>
                        <dd class="whitespace-pre-line">{{ item.notes || '–' }}</dd>
                    </dl>
                </CardContent>
                <CardContent v-else class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Quantity</Label>
                            <Input v-model.number="editForm.quantity" type="number" min="0" step="0.001" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Unit</Label>
                            <Select v-model="editForm.unit">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="u in shoppingListUnitChoices(editForm.unit)" :key="u" :value="u">{{ u }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Priority</Label>
                            <Select v-model="editForm.priority">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="p in ['low','normal','high','urgent']" :key="p" :value="p">
                                        {{ p.charAt(0).toUpperCase() + p.slice(1) }}
                                    </SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-1.5">
                            <Label>Est. Cost (€)</Label>
                            <Input v-model.number="editForm.estimated_cost" type="number" min="0" step="0.01" placeholder="0.00" />
                        </div>
                    </div>
                    <div class="space-y-1.5">
                        <Label>Reason</Label>
                        <Input v-model="editForm.reason" placeholder="Why is this needed?" />
                    </div>
                    <div class="space-y-1.5">
                        <Label>Notes</Label>
                        <Textarea v-model="editForm.notes" rows="3" placeholder="Any additional notes…" />
                    </div>
                    <Button :disabled="saving" class="w-full" @click="saveDetails">
                        <Icon name="lucide:save" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Save Changes' }}
                    </Button>
                </CardContent>
            </Card>
        </template>
    </div>
</template>
