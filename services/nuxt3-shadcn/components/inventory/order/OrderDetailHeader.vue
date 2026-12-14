<script setup lang="ts">
/**
 * The order page's heading: back to Orders, the reference and the status
 * badge, the supplier and the order date. Extracted from
 * pages/inventory/orders/[ref].vue (#66).
 */
import { ORDER_STATUS_CONFIG as statusConfig, formatOrderDate as formatDate } from '~/composables/orderDetail'

defineProps<{
    orderRef: string
    orderStatus: keyof typeof statusConfig
    supplierId?: number
    supplierName: string
    orderedAt?: string
}>()

const emit = defineEmits<{ back: [] }>()
</script>

<template>
    <div class="flex items-center gap-3">
        <Button variant="ghost" size="icon" @click="emit('back')">
            <Icon name="lucide:arrow-left" class="w-5 h-5" />
        </Button>
        <div class="flex-1">
            <div class="flex items-center gap-2 flex-wrap">
                <h1 class="text-2xl font-bold tracking-tight">Order #{{ orderRef }}</h1>
                <Badge v-if="orderStatus" :class="[statusConfig[orderStatus]?.color, 'text-white']">
                    {{ statusConfig[orderStatus]?.label }}
                </Badge>
            </div>
            <p class="text-muted-foreground text-sm">
                <NuxtLink
                    v-if="supplierId" :to="`/suppliers/${supplierId}`"
                    class="hover:text-primary hover:underline">{{ supplierName }}</NuxtLink>
                <span v-else>{{ supplierName }}</span>
                <span v-if="orderedAt"> · Ordered {{ formatDate(orderedAt) }}</span>
            </p>
        </div>
    </div>
</template>
