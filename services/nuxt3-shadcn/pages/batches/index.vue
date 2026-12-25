<script setup lang="ts">
/**
 * Batches Index Page
 * 
 * Overview of all brewing batches with stats and filtering:
 * - Status-based stats (planning, brewing, fermenting, etc.)
 * - Search, filter, and sort functionality
 * - Table and card view modes
 */
import type { Batch, BatchStatus } from '@/composables/useBatches'
import { daysInCurrentPhase, phaseOfStatus } from '@/composables/useBatchPhase'
import { plural } from '~/lib/plural'
import { formatDate as formatAppDate } from '@/lib/dates'
import ListPage from '@/components/list/ListPage.vue'
import ListStatCard from '@/components/list/ListStatCard.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import { useBeverageTypeFilter } from '@/composables/useBeverageTypeFilter'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { tx } from '@/lib/translate'
import { batchStatusWord } from '@/composables/useStatusColors'

definePageMeta({
    layout: 'default',
})

const router = useRouter()
const { batches, loading, error, fetchAll, remove } = useBatches()
const { getBatchStatusColor } = useStatusColors()

const searchQuery = ref('')
const filterStatus = ref<BatchStatus | 'all'>('all')
const viewMode = useViewMode<'table' | 'cards'>('batches', 'cards', ['table', 'cards'])
const sortBy = ref<'name' | 'date' | 'status'>('date')
const sortOrder = ref<'asc' | 'desc'>('desc')
// Beer / Cider / ...: the filter and the badges only show while the list holds
// more than one beverage, so a beer-only brewery sees the page it always did.
const beverageFilter = useBeverageTypeFilter<Batch>('batches', () => batches.value)
const selectedBeverage = beverageFilter.selected
const showBeverage = beverageFilter.visible
const beverageOptions = beverageFilter.options

function clearFilters() {
    filterStatus.value = 'all'
    searchQuery.value = ''
    beverageFilter.clear()
}

// Status order for sorting
const statusOrder: Record<string, number> = {
    planning: 1,
    brewing: 2,
    fermenting: 3,
    conditioning: 4,
    packaging: 4, // legacy: shown as conditioning (2.3.0)
    complete: 6,
    archived: 7,
}

// Stats by status, of the chosen beverage: a tile filters the list below it, so
// its number is what that list will hold.
const stats = computed(() => {
    const counted = beverageFilter.apply(batches.value)
    const statusCounts = {
        planning: 0,
        brewing: 0,
        fermenting: 0,
        conditioning: 0,
        packaging: 0,
        complete: 0,
        archived: 0,
    }
    
    counted.forEach(batch => {
        // A legacy `packaging` batch counts as conditioning (2.3.0).
        const status = phaseOfStatus(batch.status) as keyof typeof statusCounts
        if (status in statusCounts) {
            statusCounts[status]++
        }
    })
    
    return {
        ...statusCounts,
        total: counted.length,
        active: statusCounts.brewing + statusCounts.fermenting + statusCounts.conditioning,
    }
})

// The status tiles of the stats row, in workflow order. Each one filters the
// list to its status; the Total tile after them clears the filter.
const statusTiles: { status: Exclude<BatchStatus, 'archived'>; label: string; icon: string; tone: string }[] = [
    { status: 'planning', label: tx('Planning'), icon: 'lucide:clipboard-list', tone: 'bg-stage-planning/15 text-stage-planning' },
    { status: 'brewing', label: tx('Brewing'), icon: 'lucide:flame', tone: 'bg-stage-brewing/15 text-stage-brewing' },
    { status: 'fermenting', label: tx('Fermenting'), icon: 'lucide:test-tubes', tone: 'bg-stage-fermenting/15 text-stage-fermenting' },
    { status: 'conditioning', label: tx('Conditioning'), icon: 'lucide:snowflake', tone: 'bg-stage-conditioning/15 text-stage-conditioning' },
    { status: 'complete', label: tx('Complete'), icon: 'lucide:check-circle', tone: 'bg-stage-complete/15 text-stage-complete' },
]

// Filtered and sorted batches
const filteredBatches = computed(() => {
    let result = beverageFilter.apply(batches.value)

    if (filterStatus.value !== 'all') {
        result = result.filter(batch => phaseOfStatus(batch.status) === filterStatus.value)
    }

    if (searchQuery.value) {
        const query = searchQuery.value.toLowerCase()
        result = result.filter(batch =>
            batch.batch_name.toLowerCase().includes(query)
        )
    }

    result = [...result].sort((a, b) => {
        let comparison = 0

        if (sortBy.value === 'name') {
            comparison = a.batch_name.localeCompare(b.batch_name)
        } else if (sortBy.value === 'date') {
            const dateA = new Date(a.brew_date || a.created_at).getTime()
            const dateB = new Date(b.brew_date || b.created_at).getTime()
            comparison = dateA - dateB
        } else if (sortBy.value === 'status') {
            const statusA = statusOrder[a.status] || 999
            const statusB = statusOrder[b.status] || 999
            comparison = statusA - statusB
        }

        return sortOrder.value === 'asc' ? comparison : -comparison
    })

    return result
})

function handleEditBatch(batch: Batch) {
    router.push('/batches/' + batch.id)
}

async function handleDeleteBatch(batch: Batch) {
    if (!confirm(tx('Are you sure you want to delete "{0}"?', [batch.batch_name]))) {
        return
    }
    const result = await remove(batch.id)
    if (result.error) {
        alert(tx('Failed to delete batch: {0}', [result.error.value]))
    }
}

async function deleteBatch(id: string) {
    if (!confirm(tx('Are you sure you want to delete this batch?'))) {
        return
    }
    const result = await remove(id)
    if (result.error) {
        alert(tx('Failed to delete batch: {0}', [result.error.value]))
    }
}

// The app's one date format, in the browser's locale (lib/dates).
function formatDate(dateString: string | undefined) {
    return formatAppDate(dateString, { empty: 'N/A' })
}

/**
 * Days in the current stage, on the one definition the app now has
 * (`composables/useBatchPhase.ts`), or null when there is no record of it.
 *
 * This was a copy of `BatchCard`'s version, down to the
 * `fermentation_start_date` column that has never existed and the
 * `brew_date || created_at` fallback that turned the badge into the age of the
 * beer. The table cell now shows a dash rather than a fabricated number.
 * Found in the conditioning review.
 */
function calculateDaysInStage(batch: Batch) {
    return daysInCurrentPhase(batch)
}

const navigateTo = (path: string) => router.push(path)

onMounted(async () => {
    await fetchAll()
})
</script>

<template>
    <ListPage
        title="Batches"
        icon="lucide:flask-conical"
        description="Track your brewing batches from planning to completion"
        :count="`${filteredBatches.length} of ${plural(batches.length, 'batch', 'batches')}`"
        :loading="loading"
        loading-label="Loading batches…"
        :error="error"
        :empty="batches.length === 0"
        :no-matches="filteredBatches.length === 0"
        empty-icon="lucide:beer"
        empty-title="No batches yet"
        empty-description="Start your first brew by creating a batch from a recipe"
        no-matches-title="No batches found"
        no-matches-description="Try adjusting your search or filter criteria"
        @clear-filters="clearFilters"
    >
        <template #actions>
            <Button variant="outline" @click="navigateTo('/batches/timeline')">
                <Icon name="lucide:gantt-chart" class="w-4 h-4 mr-2" />
                Timeline
            </Button>
            <Button variant="outline" @click="navigateTo('/batches/record')">
                <Icon name="lucide:printer" class="w-4 h-4 mr-2" />
                Yearly record
            </Button>
            <Button @click="navigateTo('/batches/newBatch')">
                <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                New Batch
            </Button>
        </template>

        <!-- Stats overview: each status tile filters the list (click again to clear) -->
        <template #stats>
            <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <ListStatCard v-for="tile in statusTiles" :key="tile.status" :label="tile.label"
                    :value="stats[tile.status]" :icon="tile.icon" :tone="tile.tone" interactive
                    :active="filterStatus === tile.status"
                    @select="filterStatus = filterStatus === tile.status ? 'all' : tile.status" />
                <ListStatCard label="Total" :value="stats.total" icon="lucide:beer" interactive
                    :active="filterStatus === 'all'" @select="filterStatus = 'all'" />
            </div>
        </template>

        <template #toolbar>
            <ListToolbar v-model:search="searchQuery" placeholder="Search batches...">
                <!-- Beverage filter: only while more than one beverage is in the list -->
                <Select v-if="showBeverage" v-model="selectedBeverage">
                    <SelectTrigger class="w-full sm:w-[150px]" aria-label="Beverage" data-testid="beverage-type-filter">
                        <SelectValue placeholder="Beverage" />
                    </SelectTrigger>
                    <SelectContent>
                        <SelectItem value="all">All beverages</SelectItem>
                        <SelectItem v-for="option in beverageOptions" :key="option.value" :value="option.value">
                            {{ option.label }}
                        </SelectItem>
                    </SelectContent>
                </Select>
                <Select v-model="filterStatus">
                    <SelectTrigger class="w-full sm:w-[150px]" aria-label="Status">
                        <SelectValue placeholder="Status" />
                    </SelectTrigger>
                    <SelectContent>
                        <SelectItem value="all">All statuses</SelectItem>
                        <SelectItem value="planning">Planning</SelectItem>
                        <SelectItem value="brewing">Brewing</SelectItem>
                        <SelectItem value="fermenting">Fermenting</SelectItem>
                        <SelectItem value="conditioning">Conditioning</SelectItem>
                        <SelectItem value="complete">Complete</SelectItem>
                        <SelectItem value="archived">Archived</SelectItem>
                    </SelectContent>
                </Select>
                <Select v-model="sortBy">
                    <SelectTrigger class="w-full sm:w-[130px]" aria-label="Sort by">
                        <SelectValue placeholder="Sort by" />
                    </SelectTrigger>
                    <SelectContent>
                        <SelectItem value="date">Date</SelectItem>
                        <SelectItem value="name">Name</SelectItem>
                        <SelectItem value="status">Status</SelectItem>
                    </SelectContent>
                </Select>
                <template #end>
                    <Button variant="outline" size="icon"
                        :aria-label="sortOrder === 'asc' ? 'Sort ascending' : 'Sort descending'"
                        :title="sortOrder === 'asc' ? 'Sort ascending' : 'Sort descending'"
                        @click="sortOrder = sortOrder === 'asc' ? 'desc' : 'asc'">
                        <Icon :name="sortOrder === 'asc' ? 'lucide:sort-asc' : 'lucide:sort-desc'" class="h-4 w-4" />
                    </Button>
                    <ListViewToggle v-model="viewMode" />
                </template>
            </ListToolbar>
        </template>

        <template #empty-action>
            <Button @click="navigateTo('/batches/newBatch')">
                <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
                Create First Batch
            </Button>
        </template>

            <!-- Table View -->
            <!-- The count is in the page header now (#122). -->
            <Card v-if="viewMode === 'table'">
                <CardContent class="p-0">
                    <Table>
                        <TableHeader>
                            <TableRow>
                                <TableHead>Batch</TableHead>
                                <TableHead>Status</TableHead>
                                <TableHead>Size</TableHead>
                                <TableHead>Brew Date</TableHead>
                                <TableHead>Days</TableHead>
                                <TableHead>OG</TableHead>
                                <TableHead>FG</TableHead>
                                <TableHead>ABV</TableHead>
                                <TableHead class="text-right">Actions</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            <TableRow v-for="batch in filteredBatches" :key="batch.id"
                                class="cursor-pointer hover:bg-muted/50"
                                @click="navigateTo('/batches/' + batch.id)">
                                <TableCell class="font-medium">
                                    {{ batch.batch_name }}
                                    <BeverageTypeBadge v-if="showBeverage" :type="batch.beverage_type" class="ml-1 font-normal" />
                                    <!-- Who brewed it on this install (#444). -->
                                    <OwnerBadge :owner="batch.owner" class="text-xs block font-normal" />
                                </TableCell>
                                <TableCell @click.stop>
                                    <Badge :class="getBatchStatusColor(batch.status)"
                                        class="text-xs cursor-pointer hover:opacity-80 transition-opacity"
                                        :title="batch.status ? `Filter by ${batchStatusWord(batch.status)}` : undefined"
                                        @click.stop="batch.status && (filterStatus = batch.status)">
                                        {{ batch.status ? batchStatusWord(batch.status) : 'N/A' }}
                                    </Badge>
                                </TableCell>
                                <TableCell>{{ batch.batch_size }}L</TableCell>
                                <TableCell>{{ formatDate(batch.brew_date || batch.created_at) }}</TableCell>
                                <TableCell>
                                    <span v-if="calculateDaysInStage(batch) !== null">
                                        {{ calculateDaysInStage(batch) }}d
                                    </span>
                                    <span v-else class="text-muted-foreground">not recorded</span>
                                </TableCell>
                                <TableCell>{{ batch.og?.toFixed(3) || '-' }}</TableCell>
                                <TableCell>{{ batch.fg?.toFixed(3) || '-' }}</TableCell>
                                <TableCell>{{ batch.abv?.toFixed(1) || '-' }}%</TableCell>
                                <TableCell class="text-right" @click.stop>
                                    <Button variant="ghost" size="sm" @click="navigateTo('/batches/' + batch.id)">
                                        <Icon name="lucide:pencil" class="h-4 w-4" />
                                    </Button>
                                    <Button variant="ghost" size="sm" class="text-destructive"
                                        @click="deleteBatch(batch.id)">
                                        <Icon name="lucide:trash-2" class="h-4 w-4" />
                                    </Button>
                                </TableCell>
                            </TableRow>
                        </TableBody>
                    </Table>
                </CardContent>
            </Card>

            <!-- Cards View -->
            <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                <BatchCard v-for="batch in filteredBatches" :key="batch.id" :batch="batch"
                    :show-beverage-type="showBeverage"
                    @edit="handleEditBatch" @delete="handleDeleteBatch"
                    @filter-status="filterStatus = $event" />
            </div>
    </ListPage>
</template>
