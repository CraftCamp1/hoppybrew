<script setup lang="ts">
/**
 * One order: its rows, its attachments, and what can be done to it. The
 * order is its reference and its supplier (#701): `?supplier=` in the
 * address; an address without it opens the one order with that reference, or
 * lists the suppliers that have one.
 *
 * Split into components (components/inventory/order/) and composables (#66):
 * `useOrderDetail` holds the rows, the dialogs' state and the actions; the
 * pure helpers are in `orderDetail.ts`.
 */
import OrderAttachmentsCard from '@/components/inventory/order/OrderAttachmentsCard.vue'
import OrderDetailHeader from '@/components/inventory/order/OrderDetailHeader.vue'
import OrderEditDialog from '@/components/inventory/order/OrderEditDialog.vue'
import OrderItemsCard from '@/components/inventory/order/OrderItemsCard.vue'
import OrderReceiveDialog from '@/components/inventory/order/OrderReceiveDialog.vue'
import OrderShipDialog from '@/components/inventory/order/OrderShipDialog.vue'
import OrderSummaryCards from '@/components/inventory/order/OrderSummaryCards.vue'
import { useOrderDetail } from '@/composables/useOrderDetail'

definePageMeta({ layout: 'default' })

const {
    router,
    orderRef,
    supplierChoices,
    suppliers,
    loading,
    items,
    countedItems,
    attachments,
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
} = useOrderDetail()
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <!-- Header -->
        <OrderDetailHeader
            :order-ref="orderRef"
            :order-status="orderStatus"
            :supplier-id="supplierId"
            :supplier-name="supplierName"
            :ordered-at="orderedAt"
            @back="router.push('/inventory/orders')" />

        <div v-if="loading" class="flex items-center justify-center py-12">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>

        <!-- An address from before #701, and several suppliers have this reference -->
        <Card v-else-if="supplierChoices.length" data-testid="order-supplier-choices">
            <CardHeader>
                <CardTitle class="text-base">Which order?</CardTitle>
                <CardDescription>{{ supplierChoices.length }} suppliers have an order with this reference.</CardDescription>
            </CardHeader>
            <CardContent class="flex flex-col gap-2">
                <NuxtLink
                    v-for="choice in supplierChoices" :key="String(choice.key)" :to="choice.path"
                    class="text-primary hover:underline">
                    {{ choice.name }}
                </NuxtLink>
            </CardContent>
        </Card>

        <template v-else>
            <!-- Order summary cards -->
            <OrderSummaryCards
                :totals="costTotals"
                :item-count="countedItems.length"
                :tracking="tracking"
                :expected-delivery="expectedDelivery" />

            <!-- Action bar -->
            <div class="flex gap-2 flex-wrap">
                <Button variant="outline" @click="openEditDialog">
                    <Icon name="lucide:pencil" class="w-4 h-4 mr-2" />Edit Order
                </Button>
                <Button v-if="shippableItems.length > 0 && orderStatus !== 'received'" @click="openShipDialog">
                    <Icon name="lucide:truck" class="w-4 h-4 mr-2" />
                    Mark All as Shipped
                    <span class="ml-1.5 opacity-70">({{ shippableItems.length }})</span>
                </Button>
            </div>

            <!-- Items table -->
            <OrderItemsCard
                :items="items"
                :product-image-by-id="productImageById"
                @open-product="(id) => router.push(`/products/${id}`)"
                @open-item="(id) => router.push(`/inventory/shopping-list/${id}`)"
                @receive="openReceiveDialog"
                @ship="shipOne"
                @revert="revertItem"
                @receive-line="markLineReceived"
                @delete="deleteRow" />

            <!-- Attachments -->
            <OrderAttachmentsCard
                :order-ref="orderRef"
                :attachments="attachments"
                :uploading="uploading"
                @upload="handleFileUpload"
                @remove="handleDeleteAttachment" />
        </template>

        <!-- Bulk Ship Dialog -->
        <OrderShipDialog
            v-model:open="showShipDialog"
            v-model:form="shipForm"
            :description="shipDialogText"
            @submit="handleBulkShip" />

        <!-- Receive Dialog -->
        <OrderReceiveDialog
            v-model:open="showReceiveDialog"
            v-model:form="receiveForm"
            :selected-item="selectedItem"
            @submit="handleReceive" />
        <!-- Edit Order Dialog -->
        <OrderEditDialog
            v-model:open="showEditDialog"
            v-model:form="editForm"
            :item-count="items.length"
            :suppliers="suppliers"
            :current-ref="orderRef"
            @submit="handleEditOrder" />
    </div>
</template>
