<script setup lang="ts">
/**
 * One order on the Orders list: its reference, status, supplier, date,
 * tracking, total and rows.
 *
 * The reference is a real link to the order's page (#697), stretched over the
 * whole card, so the card opens with a click anywhere, and with the keyboard
 * by tabbing to it and pressing Enter. The supplier link sits above it and
 * opens the supplier.
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import type { VirtualOrder } from '~/composables/orderList'

defineProps<{
    order: VirtualOrder
    statusLabel: string
    statusColor: string
    totalText: string
    exVatText: string
    dateText: string
    itemImage: (item: WantedItem) => string | null
    itemName: (item: WantedItem) => string
}>()
</script>

<template>
    <Card class="relative hover:bg-muted/30 transition-colors" data-testid="order-card">
        <CardContent class="pt-5 pb-4">
            <div class="flex items-start justify-between gap-4">
                <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2 flex-wrap">
                        <Icon name="lucide:hash" class="w-4 h-4 text-muted-foreground flex-shrink-0" />
                        <NuxtLink
                            :to="order.path"
                            data-testid="order-card-link"
                            class="text-lg font-semibold after:absolute after:inset-0 after:rounded-lg after:content-[''] focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-offset-2">
                            {{ order.ref }}
                        </NuxtLink>
                        <Badge :class="[statusColor, 'text-white']">
                            {{ statusLabel }}
                        </Badge>
                    </div>
                    <div class="mt-1 flex items-center gap-4 text-sm text-muted-foreground flex-wrap">
                        <span v-if="order.supplier_name">
                            <NuxtLink
                                v-if="order.supplier_id" :to="`/suppliers/${order.supplier_id}`"
                                class="relative z-10 hover:text-primary hover:underline">
                                {{ order.supplier_name }}
                            </NuxtLink>
                            <span v-else>{{ order.supplier_name }}</span>
                        </span>
                        <span v-if="order.ordered_at" class="flex items-center gap-1">
                            <Icon name="lucide:calendar" class="w-3.5 h-3.5" />{{ dateText }}
                        </span>
                        <span v-if="order.tracking_number" class="flex items-center gap-1">
                            <Icon name="lucide:truck" class="w-3.5 h-3.5" />{{ order.tracking_number }}
                        </span>
                    </div>
                </div>
                <div class="flex items-center gap-2 sm:gap-6 flex-shrink-0">
                    <div class="text-right">
                        <div class="text-base sm:text-lg font-semibold whitespace-nowrap">{{ totalText }}</div>
                        <div v-if="order.original_total" class="text-xs text-muted-foreground whitespace-nowrap">{{ order.original_total }}</div>
                        <div class="text-xs text-muted-foreground max-sm:hidden">
                            excl. {{ exVatText }} · {{ order.items.length }} item{{ order.items.length !== 1 ? 's' : '' }}
                        </div>
                    </div>
                    <Icon name="lucide:chevron-right" class="w-5 h-5 text-muted-foreground" />
                </div>
            </div>
            <div class="mt-3 flex items-center gap-2 flex-wrap">
                <div
                    v-for="item in order.items" :key="item.id"
                    class="flex items-center gap-1.5 bg-muted/60 rounded-md px-2 py-1 text-xs">
                    <img
                        v-if="itemImage(item)" :src="itemImage(item) || ''" :alt="itemName(item)"
                        class="w-5 h-5 object-contain rounded bg-white" />
                    <Icon v-else name="lucide:package" class="w-4 h-4 text-muted-foreground" />
                    <span class="font-medium truncate max-w-[120px]">{{ itemName(item) }}</span>
                    <span class="text-muted-foreground">{{ item.quantity }}{{ item.unit }}</span>
                </div>
            </div>
        </CardContent>
    </Card>
</template>
