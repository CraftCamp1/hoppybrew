<template>
    <!-- In the folded rail the label goes and the icon is centred; the name
         is still there for a mouse (title) and a screen reader (aria-label). -->
    <NuxtLink
        :to="path" class="flex items-center gap-3 text-sm rounded-md transition-colors pointer-coarse:min-h-10" :class="[
        rail ? 'justify-center px-0 py-1.5' : 'px-3 py-2',
        isActive
            ? 'bg-here/20 text-foreground font-medium shadow-[inset_3px_0_0_hsl(var(--here))]'
            : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
    ]" :title="rail ? title : undefined" :aria-label="rail ? title : undefined">
        <Icon :name="icon" class="w-4 h-4 shrink-0" :class="tone" />
        <span v-if="!rail" class="truncate">{{ title }}</span>
    </NuxtLink>
</template>

<script setup lang="ts">
import { computed, inject, onMounted, type Ref } from 'vue'

const props = defineProps<{
    title: string
    path: string
    icon: string
    /** The colour of the icon, e.g. `text-hop` (docs/colours.md). */
    tone?: string
}>()

const route = useRoute()
const railRef = inject<Ref<boolean> | undefined>('sidebarRail', undefined)
const rail = computed(() => railRef?.value ?? false)

// Register with parent NavGroup if exists
const registerNavItem = inject<((path: string) => void) | undefined>('registerNavItem', undefined)

onMounted(() => {
    if (registerNavItem) {
        registerNavItem(props.path)
    }
})

const isActive = computed(() => {
    // Exact match for root paths like /dashboard
    if (props.path === route.path) return true
    // For nested routes, check if current path starts with the nav path
    // but only if the nav path is not just a single segment
    if (props.path !== '/' && route.path.startsWith(props.path + '/')) return true
    return false
})
</script>
