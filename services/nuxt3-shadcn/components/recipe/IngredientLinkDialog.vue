<script setup lang="ts">
/**
 * IngredientLinkDialog Component
 *
 * Links recipe ingredients to INVENTORY items (stock_items).
 */

type IngredientType = 'fermentable' | 'hop' | 'yeast' | 'misc'

	interface StockItem {
	    id: number
	    name: string
	    category: string
	    subcategory?: string | null
	    storage_location?: string | null
	    supplier_name?: string | null
	    current_stock?: number | null
	    current_stock_unit?: string | null
	    default_unit?: string | null
	}

interface Props {
    open: boolean
    ingredientType: IngredientType
    recipeName: string
    currentLinkId?: number | null
}

const props = defineProps<Props>()

	const emit = defineEmits<{
	    (e: 'update:open', value: boolean): void
	    (e: 'link', libraryItemId: number): void
	    (e: 'unlink'): void
	    (e: 'create-new'): void
	}>()

	const inventoryLedger = useInventoryLedger()

	// State
	const searchQuery = ref('')
	const inventoryItems = ref<StockItem[]>([])
	const loading = ref(false)
	const error = ref<string | null>(null)

	// Fetch inventory items based on type
	const fetchInventoryItems = async () => {
	    loading.value = true
	    error.value = null
	    try {
	        inventoryItems.value = await inventoryLedger.fetchStockItems({
	            category: props.ingredientType,
	            limit: 500,
	        })
	    } catch (err) {
	        console.error('Failed to fetch inventory items:', err)
	        error.value = 'Failed to fetch inventory'
	    } finally {
	        loading.value = false
	    }
	}

	// Filter and sort inventory items
	const filteredItems = computed(() => {
	    const query = searchQuery.value.toLowerCase().trim()
	    let items = inventoryItems.value

	    if (query) {
	        items = items.filter((item) => {
	            const name = (item.name || '').toLowerCase()
	            const subcategory = (item.subcategory || '').toLowerCase()
	            const location = (item.storage_location || '').toLowerCase()
	            const supplier = (item.supplier_name || '').toLowerCase()
	            return name.includes(query) || subcategory.includes(query) || location.includes(query) || supplier.includes(query)
	        })
	    }

    // Sort by name similarity to recipe name
    const recipeName = props.recipeName.toLowerCase()
    return items.sort((a, b) => {
        const aName = (a.name || '').toLowerCase()
        const bName = (b.name || '').toLowerCase()

        // Exact match first
        if (aName === recipeName && bName !== recipeName) return -1
        if (bName === recipeName && aName !== recipeName) return 1

        // Starts with recipe name
        if (aName.startsWith(recipeName) && !bName.startsWith(recipeName)) return -1
        if (bName.startsWith(recipeName) && !aName.startsWith(recipeName)) return 1

        // Contains recipe name
        if (aName.includes(recipeName) && !bName.includes(recipeName)) return -1
        if (bName.includes(recipeName) && !aName.includes(recipeName)) return 1

        // Alphabetical
        return aName.localeCompare(bName)
    })
})

	// Currently linked item
	const linkedItem = computed(() => {
	    if (!props.currentLinkId) return null
	    return inventoryItems.value.find((item) => item.id === props.currentLinkId)
	})

// Load data when dialog opens
watch(
    () => props.open,
	    async (isOpen) => {
	        if (isOpen) {
	            searchQuery.value = ''
	            await fetchInventoryItems()
	        }
	    },
	    { immediate: true }
	)

	// Get item display info based on type
	const getItemSubtitle = (item: StockItem): string => {
	    const parts: string[] = []

	    if (item.subcategory) parts.push(item.subcategory)
	    if (item.storage_location) parts.push(item.storage_location)
	    if (item.supplier_name) parts.push(item.supplier_name)

	    return parts.join(' • ')
	}

// Get icon for ingredient type
const getTypeIcon = computed(() => {
    switch (props.ingredientType) {
        case 'fermentable':
            return 'lucide:wheat'
        case 'hop':
            return 'lucide:hop'
        case 'yeast':
            return 'lucide:circle-dot'
        case 'misc':
            return 'lucide:flask-conical'
        default:
            return 'lucide:package'
    }
})

// Get type label
const getTypeLabel = computed(() => {
    switch (props.ingredientType) {
        case 'fermentable':
            return 'Fermentable'
        case 'hop':
            return 'Hop'
        case 'yeast':
            return 'Yeast'
        case 'misc':
            return 'Miscellaneous'
        default:
            return 'Ingredient'
    }
})

// Handle link selection
const handleLink = (itemId: number) => {
    emit('link', itemId)
    emit('update:open', false)
}

// Handle unlink
const handleUnlink = () => {
    emit('unlink')
    emit('update:open', false)
}

	// Handle create new (navigate to inventory management)
	const handleCreateNew = () => {
	    emit('update:open', false)

	    const query: Record<string, string> = {}
	    query.category = props.ingredientType

	    // Pre-fill the name from the recipe ingredient
	    if (props.recipeName) {
	        query.search = props.recipeName
	    }

	    navigateTo({ path: '/inventory/manage', query })
	}
</script>

<template>
    <Dialog :open="open" @update:open="$emit('update:open', $event)">
        <DialogContent class="max-w-lg max-h-[80vh] flex flex-col overflow-hidden">
            <DialogHeader class="flex-shrink-0">
                <DialogTitle class="flex items-center gap-2">
                    <Icon :name="getTypeIcon" class="w-5 h-5" />
                    Link {{ getTypeLabel }}
                </DialogTitle>
	                <DialogDescription>
	                    Link "<strong>{{ recipeName }}</strong>" to a {{ getTypeLabel.toLowerCase() }} from your inventory
	                </DialogDescription>
            </DialogHeader>

            <!-- Current link status -->
            <div
                v-if="linkedItem"
                class="flex-shrink-0 p-3 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg">
                <div class="flex items-center justify-between">
                    <div class="flex items-center gap-2">
                        <Icon name="lucide:link" class="w-4 h-4 text-green-600 dark:text-green-400" />
                        <span class="text-sm font-medium text-green-700 dark:text-green-300">Currently linked to:</span>
                    </div>
                    <Button
                        variant="ghost" size="sm" class="text-red-600 hover:text-red-700 hover:bg-red-50 dark:hover:bg-red-900/20"
                        @click="handleUnlink">
                        <Icon name="lucide:unlink" class="w-4 h-4 mr-1" />
                        Unlink
                    </Button>
                </div>
                <p class="mt-1 text-sm font-medium">{{ linkedItem.name }}</p>
                <p class="text-xs text-muted-foreground">{{ getItemSubtitle(linkedItem) }}</p>
            </div>

	            <!-- Search field -->
	            <div class="flex-shrink-0 relative">
	                <Icon
	                    name="lucide:search"
	                    class="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
	                <Input v-model="searchQuery" placeholder="Search inventory..." class="pl-9" autofocus />
	            </div>

	            <!-- Inventory count -->
	            <div class="flex-shrink-0 text-xs text-muted-foreground px-1">
	                {{ filteredItems.length }} item{{ filteredItems.length !== 1 ? 's' : '' }} in inventory
	                <span v-if="searchQuery"> (filtered)</span>
	            </div>

            <!-- Loading state -->
            <div v-if="loading" class="flex-1 flex items-center justify-center py-8">
                <Icon name="lucide:loader-2" class="w-6 h-6 animate-spin text-muted-foreground" />
            </div>

            <!-- Error state -->
	            <div v-else-if="error" class="flex-1 flex items-center justify-center py-8">
	                <div class="text-center">
	                    <Icon name="lucide:alert-circle" class="w-10 h-10 mx-auto text-red-500 mb-2" />
	                    <p class="text-sm text-muted-foreground">{{ error }}</p>
	                    <Button variant="outline" size="sm" class="mt-2" @click="fetchInventoryItems">Retry</Button>
	                </div>
	            </div>

            <!-- Inventory items list -->
            <div v-else class="flex-1 min-h-0 overflow-y-auto -mx-6 px-6">
                <div class="space-y-2 py-2">
	                    <template v-if="filteredItems.length > 0">
	                        <div
	                          v-for="item in filteredItems" :key="item.id"
                            class="flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors"
                            :class="[item.id === currentLinkId ? 'bg-primary/10 border-primary' : 'hover:bg-muted/50 border-border']"
                            @click="handleLink(item.id)">
	                            <div class="w-10 h-10 rounded bg-muted flex items-center justify-center flex-shrink-0">
	                                <Icon :name="getTypeIcon" class="w-5 h-5 text-muted-foreground" />
	                            </div>

                            <div class="flex-1 min-w-0">
                                <p class="font-medium truncate">{{ item.name }}</p>
                                <p class="text-xs text-muted-foreground truncate">
                                    {{ getItemSubtitle(item) }}
                                </p>
                            </div>

	                            <div class="flex items-center gap-2 flex-shrink-0">
	                                <Badge v-if="item.current_stock !== undefined && item.current_stock !== null" variant="secondary" class="text-xs">
	                                    {{ item.current_stock }} {{ item.current_stock_unit || item.default_unit || '' }}
	                                </Badge>
	                                <Icon
	                                    v-if="item.id === currentLinkId" name="lucide:check-circle"
	                                    class="w-5 h-5 text-primary" />
	                            </div>
	                        </div>
	                    </template>

                    <!-- Empty state -->
	                    <div v-else class="text-center py-8">
	                        <Icon name="lucide:package-x" class="w-12 h-12 mx-auto text-muted-foreground mb-3" />
	                        <p class="text-sm font-medium">No {{ getTypeLabel.toLowerCase() }}s in inventory</p>
	                        <p class="text-xs text-muted-foreground mt-1 max-w-[280px] mx-auto">
	                            <template v-if="searchQuery">
	                                No items match "{{ searchQuery }}". Try a different search or add new stock.
	                            </template>
	                            <template v-else>
	                                Your {{ getTypeLabel.toLowerCase() }} inventory is empty. Add items to link them to recipes.
	                            </template>
	                        </p>
	                    </div>
	                </div>
	            </div>

	            <DialogFooter class="flex-shrink-0 flex-col sm:flex-row gap-2 pt-4 border-t">
	                <Button variant="outline" class="w-full sm:w-auto" @click="handleCreateNew">
	                    <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
	                    Add to Inventory
	                </Button>
	                <Button variant="ghost" class="w-full sm:w-auto" @click="$emit('update:open', false)">
	                    Cancel
	                </Button>
	            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
