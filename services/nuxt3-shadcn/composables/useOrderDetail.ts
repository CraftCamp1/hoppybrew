/**
 * State and actions of the order page (pages/inventory/orders/[ref].vue): the
 * order's rows and attachments, Mark All as Shipped, Receive, the per-row
 * ship, revert, mark received and delete, Edit Order, and the attachment
 * upload and remove.
 *
 * The order is its reference and its supplier (#701): the address is
 * `/inventory/orders/{ref}?supplier={id|none}` (`orderPath`). An address with
 * no supplier, from before, opens the one order with that reference, or lists
 * the suppliers when more than one has it. Cancelled rows are shown and left
 * out of the totals; a cancelled order totals its own rows.
 *
 * Back and Forward between two addresses of the same reference -- two
 * suppliers' orders -- load the other order (#715.5): Nuxt keeps the page
 * when only the query changes, so the address is watched.
 *
 * Each row brings its linked product (#722.1) for the picture and Receive's
 * pack size; the page no longer loads the first 1000 products of the
 * catalogue for them.
 *
 * Everything lives on the page, so nothing is lost when a card or a dialog
 * unmounts. Extracted from the page (#66); the pure parts are in
 * orderDetail.ts. The ledger, the supplier lists and the upload limits are
 * reached through Nuxt's auto-imports, as the page did.
 */
import { computed, onMounted, ref, watch } from 'vue'
import type { WantedItem, WantedItemUpdateInput, MarkAsShippedInput, ReceiveOrderInput } from '~/composables/useInventoryLedger'
import {
    ORDER_PREV_STATUS,
    orderItemName,
    orderShipDialogText,
    orderStatusOf,
    type OrderAttachment,
} from '~/composables/orderDetail'
import {
    inOrder,
    orderPath,
    orderSupplierKey,
    parseOrderSupplierQuery,
    type OrderSupplierKey,
} from '~/composables/orderList'
import { emptyReceiveForm, linkedProductImageMap, receiveFormFor } from '~/composables/shoppingList'
import { errorMessage } from '~/lib/errors'
import { plural } from '~/lib/plural'
import { orderCostTotals, type OrderCostRow } from '~/composables/orderTotals'
import { tx } from '@/lib/translate'

/** The reference in the address: the router decodes it; one more decode for an old double-encoded link. */
function orderRefFromParam(param: unknown): string {
    const raw = String(Array.isArray(param) ? param[0] : param ?? '')
    try {
        return decodeURIComponent(raw)
    } catch {
        return raw
    }
}

export function useOrderDetail() {
    const route = useRoute()
    const router = useRouter()
    // Refs, as Edit Order moves the page to another reference or supplier.
    const orderRef = ref(orderRefFromParam(route.params.ref))
    /** `undefined` until known: an address from before #701 has no supplier. */
    const supplierKey = ref<OrderSupplierKey | undefined>(parseOrderSupplierQuery(route.query?.supplier))

    type ToastApi = { success: (m: string) => void; error: (m: string) => void }
    const toast = useNuxtApp().$toast as ToastApi | undefined

    const inventoryLedger = useInventoryLedger()
    const { suppliers, fetchSuppliers } = useSupplierScraper()
    const { checkUploadSize } = useUploadLimits()
    const { buildUrl } = useApiConfig()

    const loading = ref(true)
    const error = ref<string | null>(null)
    const items = ref<WantedItem[]>([])
    const attachments = ref<OrderAttachment[]>([])

    onMounted(async () => {
        try {
            await Promise.all([fetchSuppliers(), loadData()])
        } catch (e) {
            error.value = errorMessage(e, tx('Failed to load order'))
        } finally {
            loading.value = false
        }
    })

    // Back or Forward to another order of the same page (#715.5): the
    // reference or the supplier in the address changed, and Nuxt kept the
    // page. Edit Order sets both before it replaces the address, so its own
    // move does not load twice.
    watch(
        () => [route.params?.ref, route.query?.supplier] as const,
        async ([refParam, supplierQuery]) => {
            // Leaving for another page: nothing to load here.
            if (refParam === undefined || refParam === '') return
            const nextRef = orderRefFromParam(refParam)
            const nextKey = parseOrderSupplierQuery(supplierQuery)
            if (nextRef === orderRef.value && nextKey === supplierKey.value) return
            orderRef.value = nextRef
            supplierKey.value = nextKey
            loading.value = true
            error.value = null
            try {
                await loadData()
            } catch (e) {
                error.value = errorMessage(e, tx('Failed to load order'))
            } finally {
                loading.value = false
            }
        },
    )

    /** The orders with this reference, when the address named no supplier and several have it. */
    const supplierChoices = ref<{ key: OrderSupplierKey; name: string; path: string }[]>([])

    const loadData = async () => {
        // Received rows too (#613), so the order shows everything it held,
        // and the cancelled ones (#701).
        const all = await inventoryLedger.fetchOrderItems({ cancelled: true })
        const sameRef = all.filter(i => i.order_reference === orderRef.value)
        supplierChoices.value = []
        if (supplierKey.value === undefined) {
            const keys = [...new Set(sameRef.map(i => orderSupplierKey(i.ordered_from_supplier_id)))]
            if (keys.length === 1) supplierKey.value = keys[0]
            else {
                supplierChoices.value = keys.map((key) => {
                    const first = sameRef.find(i => orderSupplierKey(i.ordered_from_supplier_id) === key)
                    return {
                        key,
                        name: first?.supplier_name ?? tx('No supplier'),
                        path: orderPath(orderRef.value, key === 'none' ? null : key),
                    }
                })
            }
        }
        const key = supplierKey.value
        items.value = key === undefined ? [] : sameRef.filter(i => inOrder(i, orderRef.value, key))
        attachments.value = await inventoryLedger.fetchOrderAttachments(orderRef.value)
    }

    /** The rows that count: all but the cancelled ones, or a cancelled order's own. */
    const countedItems = computed(() => {
        const live = items.value.filter(i => i.status !== 'cancelled')
        return live.length ? live : items.value
    })

    // Derived order info
    const supplierName = computed(() => items.value[0]?.supplier_name ?? '–')
    const supplierId = computed(() => items.value[0]?.ordered_from_supplier_id)
    const orderedAt = computed(() => countedItems.value.map(i => i.ordered_at).filter(Boolean).sort()[0])
    const tracking = computed(() => countedItems.value.find(i => i.tracking_number)?.tracking_number)
    const expectedDelivery = computed(() => countedItems.value.find(i => i.expected_delivery)?.expected_delivery)
    // Each row at its own VAT rate and currency (#688); a row from before
    // is EUR at 20 %. Not the cancelled rows (#701).
    const costTotals = computed(() => orderCostTotals(countedItems.value as OrderCostRow[]))

    const orderStatus = computed(() => orderStatusOf(items.value))

    // From the rows' own linked products (#722.1), stored pictures first.
    const productImageById = computed(() => linkedProductImageMap(items.value, buildUrl))

    // ── Bulk Ship ────────────────────────────────────────────────────────────────
    const showShipDialog = ref(false)
    const shipForm = ref<MarkAsShippedInput>({ tracking_number: '', expected_delivery: '', notes: '' })
    const shippableItems = computed(() => items.value.filter(i => i.status === 'ordered'))

    const openShipDialog = () => {
        shipForm.value = {
            tracking_number: tracking.value ?? '',
            expected_delivery: expectedDelivery.value ?? '',
            notes: '',
        }
        showShipDialog.value = true
    }

    const handleBulkShip = async () => {
        // Counted before the reload, after which none of them is "ordered" (#600:
        // the toast said "0 items").
        const shipping = shippableItems.value
        try {
            await Promise.all(shipping.map(i => inventoryLedger.markAsShipped(i.id, shipForm.value)))
            showShipDialog.value = false
            await loadData()
            toast?.success(tx('{0} marked as shipped', [plural(shipping.length, 'item')]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    }

    const shipDialogText = computed(() => orderShipDialogText(shippableItems.value.length))

    /** One row's truck button: shipped with no details, then the reload. */
    const shipOne = (item: WantedItem) => inventoryLedger.markAsShipped(item.id, {}).then(loadData)

    // ── Per-item Receive ─────────────────────────────────────────────────────────
    const showReceiveDialog = ref(false)
    const selectedItem = ref<WantedItem | null>(null)
    const receiveForm = ref<ReceiveOrderInput>(emptyReceiveForm())

    // A row counted in packs is pre-filled as packs × pack size in its
    // product's unit (#595).
    const openReceiveDialog = (item: WantedItem) => {
        selectedItem.value = item
        receiveForm.value = receiveFormFor(item, item.linked_product ?? undefined)
        showReceiveDialog.value = true
    }

    const handleReceive = async () => {
        if (!selectedItem.value) return
        try {
            await inventoryLedger.receiveOrder(selectedItem.value.id, receiveForm.value)
            showReceiveDialog.value = false
            await loadData()
            toast?.success(tx('Item received and inventory updated'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    }

    // ── A line that is not goods, and Delete (#701) ───────────────────────────────
    const markLineReceived = async (item: WantedItem) => {
        try {
            await inventoryLedger.receiveWithoutStock(item.id)
            await loadData()
            toast?.success(tx('{0} marked received', [orderItemName(item)]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    }

    const deleteRow = async (item: WantedItem) => {
        if (!confirm(tx('Delete "{0}" from this order? It no longer counts in the totals.', [orderItemName(item)]))) return
        try {
            await inventoryLedger.deleteWantedItem(item.id)
            await loadData()
            toast?.success(tx('Row deleted'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed to delete'))) }
    }

    // ── Revert status ─────────────────────────────────────────────────────────────
    const revertItem = async (item: WantedItem) => {
        const prev = ORDER_PREV_STATUS[item.status]
        if (!prev) return
        try {
            await inventoryLedger.updateWantedItem(item.id, { status: prev })
            await loadData()
            toast?.success(tx('Reverted to {0}', [prev]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed to revert'))) }
    }

    // ── Edit Order ────────────────────────────────────────────────────────────────
    const showEditDialog = ref(false)
    // No supplier is null, so the Select shows "Select supplier" (#595: 0 left
    // it blank).
    const editForm = ref({
        order_reference: '',
        supplier_id: null as number | null,
        tracking_number: '',
        expected_delivery: '',
        notes: '',
    })

    const openEditDialog = () => {
        editForm.value = {
            order_reference: orderRef.value,
            supplier_id: supplierId.value ?? null,
            tracking_number: tracking.value ?? '',
            expected_delivery: expectedDelivery.value ?? '',
            notes: '',
        }
        showEditDialog.value = true
    }

    /** Point the page at another order, and the address with it. */
    const moveTo = (nextRef: string, nextSupplier: OrderSupplierKey | undefined) => {
        if (nextRef === orderRef.value && nextSupplier === supplierKey.value) return
        orderRef.value = nextRef
        supplierKey.value = nextSupplier
        router.replace(orderPath(nextRef, nextSupplier === 'none' ? null : nextSupplier))
    }

    const handleEditOrder = async () => {
        const updates: WantedItemUpdateInput = {
            ordered_from_supplier_id: editForm.value.supplier_id || undefined,
            tracking_number: editForm.value.tracking_number || undefined,
            expected_delivery: editForm.value.expected_delivery || undefined,
        }
        if (editForm.value.notes) {
            updates.notes = editForm.value.notes
        }
        // A new reference first, as one request that takes the order's rows
        // and its attachments along (#715.2): saving it row by row left the
        // files under the old reference. '/', '\\', '?', '#' and '%' become
        // '-', as the API stores them (#699).
        const typed = editForm.value.order_reference
        let keptFiles = ''
        if (typed && typed !== orderRef.value && supplierKey.value !== undefined) {
            try {
                const renamed = await inventoryLedger.renameOrder(
                    orderRef.value,
                    supplierKey.value === 'none' ? null : supplierKey.value,
                    typed,
                )
                if (renamed.attachments_kept) {
                    keptFiles = orderRef.value
                }
                moveTo(renamed.order_reference, supplierKey.value)
            } catch (e) {
                toast?.error(errorMessage(e, tx('Failed to update order')))
                return
            }
        }
        try {
            await Promise.all(items.value.map(item => inventoryLedger.updateWantedItem(item.id, updates)))
            showEditDialog.value = false
            // A new supplier is another order (#701): its address. The
            // supplier sent above: the form's, or none (no change).
            const sentSupplier = editForm.value.supplier_id || undefined
            moveTo(orderRef.value, sentSupplier !== undefined ? orderSupplierKey(sentSupplier) : supplierKey.value)
            await loadData()
            toast?.success(keptFiles
                ? tx("Order updated. Its files stay under {0}: another supplier's order has that reference too.", [keptFiles])
                : tx('Order updated'))
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to update order')))
            // The rename went through: show the order as it now is.
            await loadData().catch(() => {})
        }
    }

    // ── Attachments ───────────────────────────────────────────────────────────────
    const uploading = ref(false)

    // The files picked in the card's file box or dropped on it (#719.2), one
    // after the other. The card empties its file box after every pick, so
    // the same file can be picked again.
    const handleFileUpload = async (files: File[]) => {
        if (!files.length || uploading.value) return
        uploading.value = true
        let attached = 0
        try {
            for (const file of files) {
                try {
                    // Past the server's cap the upload would only come back as a 413 (#554).
                    const refusal = await checkUploadSize(file, 'attachment')
                    if (refusal) {
                        toast?.error(refusal)
                        continue
                    }
                    await inventoryLedger.uploadOrderAttachment(orderRef.value, file)
                    attached += 1
                    toast?.success(tx('{0} attached', [file.name]))
                } catch (e) {
                    toast?.error(errorMessage(e, tx('Upload failed')))
                }
            }
            if (attached) await loadData()
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to load order')))
        } finally {
            uploading.value = false
        }
    }

    const handleDeleteAttachment = async (attachment: OrderAttachment) => {
        if (!confirm(tx('Remove "{0}"?', [attachment.filename]))) return
        try {
            await inventoryLedger.deleteOrderAttachment(orderRef.value, attachment.id)
            await loadData()
            toast?.success(tx('Attachment removed'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    }

    return {
        router,
        orderRef,
        supplierKey,
        supplierChoices,
        suppliers,
        loading,
        error,
        items,
        countedItems,
        attachments,
        loadData,
        supplierName,
        supplierId,
        orderedAt,
        tracking,
        expectedDelivery,
        costTotals,
        orderStatus,
        productImageById,
        showShipDialog,
        shipForm,
        shippableItems,
        openShipDialog,
        handleBulkShip,
        shipDialogText,
        shipOne,
        showReceiveDialog,
        selectedItem,
        receiveForm,
        openReceiveDialog,
        handleReceive,
        revertItem,
        markLineReceived,
        deleteRow,
        showEditDialog,
        editForm,
        openEditDialog,
        handleEditOrder,
        uploading,
        handleFileUpload,
        handleDeleteAttachment,
    }
}
