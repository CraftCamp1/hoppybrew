<script setup lang="ts">
/**
 * The floating bar shown while shopping-list items are ticked: how many,
 * Create Order (for the wanted ones among them) and Clear. Extracted from
 * pages/inventory/shopping-list/index.vue (#66).
 */
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'

defineProps<{ count: number; wantedCount: number }>()
const emit = defineEmits<{ order: []; clear: [] }>()
</script>

<template>
    <Transition
        enter-active-class="transition-all duration-200"
        enter-from-class="opacity-0 translate-y-4"
        leave-active-class="transition-all duration-200"
        leave-to-class="opacity-0 translate-y-4">
        <div
            v-if="count > 0"
            class="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 flex items-center gap-3 bg-background border rounded-full px-5 py-2.5 shadow-xl">
            <span class="text-sm font-medium whitespace-nowrap">
                {{ count }} item{{ count !== 1 ? 's' : '' }} selected
            </span>
            <Separator orientation="vertical" class="h-4" />
            <Button size="sm" :disabled="wantedCount === 0" @click="emit('order')">
                <Icon name="lucide:list-checks" class="w-4 h-4 mr-1.5" />
                Create Order
                <span v-if="wantedCount > 0" class="ml-1.5 opacity-70">({{ wantedCount }})</span>
            </Button>
            <Button size="sm" variant="ghost" class="rounded-full px-2" title="Clear selection" @click="emit('clear')">
                <Icon name="lucide:x" class="w-4 h-4" />
            </Button>
        </div>
    </Transition>
</template>
