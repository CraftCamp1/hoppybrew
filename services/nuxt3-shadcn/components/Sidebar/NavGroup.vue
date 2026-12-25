<template>
    <!-- Folded rail: no group headings to open and close, just the group's
         icons under a thin rule, so every page is one click away. -->
    <div v-if="rail" class="pt-1 mt-1 space-y-0.5 border-t border-border" role="group" :aria-label="title">
        <slot />
    </div>
    <Collapsible v-else v-model:open="isOpen" class="space-y-1">
        <CollapsibleTrigger
            class="flex items-center justify-between w-full px-3 py-2 pointer-coarse:min-h-10 text-sm rounded-md transition-colors hover:bg-accent hover:text-accent-foreground group"
            :class="[
                hasActiveChild ? 'text-foreground font-medium' : 'text-muted-foreground'
            ]">
            <div class="flex items-center gap-3">
                <Icon :name="icon" class="w-4 h-4 shrink-0" :class="tone" />
                <span>{{ title }}</span>
            </div>
            <Icon
                name="lucide:chevron-right" class="w-4 h-4 shrink-0 transition-transform duration-200"
                :class="{ 'rotate-90': isOpen }" />
        </CollapsibleTrigger>
        <CollapsibleContent class="pl-4 space-y-1">
            <slot />
        </CollapsibleContent>
    </Collapsible>
</template>

<script setup lang="ts">
import { ref, provide, computed, onMounted, inject, watch, type Ref } from 'vue'
import {
    Collapsible,
    CollapsibleContent,
    CollapsibleTrigger,
} from '@/components/ui/collapsible'

const props = defineProps<{
    title: string
    icon: string
    /** The colour of the icon, e.g. `text-hop` (docs/colours.md). */
    tone?: string
    defaultOpen?: boolean
}>()

const route = useRoute()
const railRef = inject<Ref<boolean> | undefined>('sidebarRail', undefined)
const rail = computed(() => railRef?.value ?? false)
const isOpen = ref(props.defaultOpen ?? false)

// Track if any child is active
const childPaths = ref<string[]>([])

provide('registerNavItem', (path: string) => {
    if (!childPaths.value.includes(path)) {
        childPaths.value.push(path)
    }
})

const hasActiveChild = computed(() => {
    return childPaths.value.some(path => {
        if (path === route.path) return true
        if (route.path.startsWith(path + '/')) return true
        return false
    })
})

// Auto-expand if a child is active
onMounted(() => {
    if (hasActiveChild.value) {
        isOpen.value = true
    }
})

// Watch for route changes to auto-expand
watch(() => route.path, () => {
    if (hasActiveChild.value) {
        isOpen.value = true
    }
})
</script>
