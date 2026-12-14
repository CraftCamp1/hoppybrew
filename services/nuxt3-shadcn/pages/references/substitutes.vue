<script setup lang="ts">
/**
 * Ingredient Substitution Table Page
 * 
 * Manage equivalence tables for ingredients across different manufacturers.
 * Similar to the Slovak "SUBSTITUČNÁ TABUĽKA SLADOV" concept.
 */
import { Button } from '@/components/ui/button'
import { useSubstitutes } from '@/composables/useSubstitutes'
import type { SubstituteEntry, SubstituteGroupFilter, SubstituteGroupSummary } from '@/composables/useSubstitutes'
import { errorMessageFrom } from '@/composables/useApi'
import { errorMessage } from '@/lib/errors'
import { Input } from '@/components/ui/input'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Alert, AlertTitle, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from '@/components/ui/select'
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from '@/components/ui/table'
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

definePageMeta({
    layout: 'default',
})

const {
    listGroups,
    listManufacturers,
    listEntries,
    createGroup: requestCreateGroup,
    addEntry: requestAddEntry,
    deleteGroup: requestDeleteGroup,
    deleteEntry: requestDeleteEntry,
} = useSubstitutes()

// A viewer reads the table; the API refuses them every change, so they are
// offered none (#673).
const { readOnly, load: loadUser } = useCurrentUser()

// State
const loading = ref(true)
const error = ref<string | null>(null)
const groups = ref<SubstituteGroupSummary[]>([])
/**
 * Each group's entries, for the Detailed View and its Remove buttons (#673).
 * A group whose entries could not be read has none here, and its card falls
 * back to the manufacturer names the summary carries.
 */
const entriesByGroup = ref<Record<number, SubstituteEntry[]>>({})
const manufacturers = ref<string[]>([])
const searchQuery = ref('')
const selectedType = ref<string>('fermentable')
const showAddDialog = ref(false)
/** Why the last create was refused, shown in the Add Group dialog. */
const createGroupError = ref<string | null>(null)
const showAddEntryDialog = ref(false)
const selectedGroupId = ref<number | null>(null)

// New group form
const newGroup = ref({
    name: '',
    ingredient_type: 'fermentable',
    ebc_min: null as number | null,
    ebc_max: null as number | null,
    description: '',
})

// New entry form
const newEntry = ref({
    name: '',
    manufacturer: '',
    ebc_value: '',
    notes: '',
})

// Ingredient types
const ingredientTypes = [
    { value: 'fermentable', label: 'Fermentables (Malt)', icon: 'lucide:wheat' },
    { value: 'hop', label: 'Hops', icon: 'lucide:hop' },
    { value: 'yeast', label: 'Yeast', icon: 'lucide:circle-dot' },
    { value: 'misc', label: 'Miscellaneous', icon: 'lucide:flask-conical' },
]

// Fetch data
onMounted(async () => {
    loadUser()
    await fetchGroups()
    await fetchManufacturers()
})

async function fetchGroups() {
    loading.value = true
    error.value = null
    try {
        const params: SubstituteGroupFilter = {}
        if (selectedType.value) params.ingredient_type = selectedType.value
        if (searchQuery.value) params.search = searchQuery.value

        const response = await listGroups(params)
        groups.value = response || []
        fetchEntries(groups.value)
    } catch (err) {
        error.value = errorMessage(err, 'Failed to load substitution groups')
    } finally {
        loading.value = false
    }
}

// Bumped on every load, so the entries of a list the filters have since
// replaced do not land on the new one.
let entriesRequest = 0

async function fetchEntries(list: SubstituteGroupSummary[]) {
    const request = ++entriesRequest
    const answers = await Promise.allSettled(list.map((g) => listEntries(g.id)))
    if (request !== entriesRequest) return
    const byGroup: Record<number, SubstituteEntry[]> = {}
    answers.forEach((answer, i) => {
        if (answer.status === 'fulfilled') byGroup[list[i].id] = answer.value || []
    })
    entriesByGroup.value = byGroup
}

async function fetchManufacturers() {
    try {
        const response = await listManufacturers()
        manufacturers.value = response || []
    } catch (err) {
        console.error('Failed to fetch manufacturers:', err)
    }
}

// Watch for filter changes
let filterDebounceTimer: ReturnType<typeof setTimeout> | null = null
watch([selectedType, searchQuery], () => {
    if (filterDebounceTimer) clearTimeout(filterDebounceTimer)
    filterDebounceTimer = setTimeout(() => {
        void fetchGroups()
    }, 300)
})

// A refusal belongs to the attempt it answered: opening the dialog again
// starts without one.
watch(showAddDialog, (open) => {
    if (open) createGroupError.value = null
})

// Create new group
async function createGroup() {
    createGroupError.value = null
    try {
        await requestCreateGroup(newGroup.value)
        showAddDialog.value = false
        newGroup.value = {
            name: '',
            ingredient_type: 'fermentable',
            ebc_min: null,
            ebc_max: null,
            description: '',
        }
        await fetchGroups()
    } catch (err: unknown) {
        // A refusal's sentence (a twin group's 409, #630) is in ofetch's
        // `data`; it is shown in the dialog, which stays open with what was
        // typed, rather than in the page alert behind it.
        createGroupError.value = errorMessageFrom(
            (err as { data?: unknown } | null)?.data,
            errorMessage(err, 'Failed to create group'),
        )
    }
}

// Add entry to group
async function addEntry() {
    if (!selectedGroupId.value) return

    try {
        await requestAddEntry(selectedGroupId.value, newEntry.value)
        showAddEntryDialog.value = false
        newEntry.value = { name: '', manufacturer: '', ebc_value: '', notes: '' }
        await fetchGroups()
    } catch (err) {
        error.value = errorMessage(err, 'Failed to add entry')
    }
}

// Delete group
async function deleteGroup(groupId: number) {
    if (!confirm('Are you sure you want to delete this substitution group?')) return

    try {
        await requestDeleteGroup(groupId)
        await fetchGroups()
    } catch (err) {
        error.value = errorMessage(err, 'Failed to delete group')
    }
}

/** What an entry is called in its Remove button and the question before it. */
function entryLabel(entry: SubstituteEntry): string {
    return [entry.manufacturer, entry.name].filter(Boolean).join(' ') || 'this entry'
}

// Remove one entry from its group (#673)
async function removeEntry(group: SubstituteGroupSummary, entry: SubstituteEntry) {
    if (!confirm(`Remove ${entryLabel(entry)} from ${group.name}?`)) return

    error.value = null
    try {
        await requestDeleteEntry(entry.id)
        await fetchGroups()
    } catch (err: unknown) {
        error.value = errorMessageFrom(
            (err as { data?: unknown } | null)?.data,
            errorMessage(err, 'Failed to remove entry'),
        )
    }
}

// Open add entry dialog
function openAddEntryDialog(groupId: number) {
    selectedGroupId.value = groupId
    showAddEntryDialog.value = true
}

// Get unique manufacturers from all groups for the substitution matrix
const allManufacturers = computed(() => {
    const mfrs = new Set<string>()
    groups.value.forEach(g => {
        g.manufacturer_list?.forEach((m: string) => mfrs.add(m))
    })
    return Array.from(mfrs).sort()
})
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <!-- Header -->
        <header class="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div>
                <h1 class="text-3xl font-bold tracking-tight">Ingredient Substitution Table</h1>
                <p class="text-muted-foreground">
                    Manage equivalence tables for ingredients across different manufacturers
                </p>
            </div>
            <Button v-if="!readOnly" @click="showAddDialog = true">
                <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                Add Group
            </Button>
        </header>

        <!-- Error Alert -->
        <Alert v-if="error" variant="destructive">
            <Icon name="lucide:alert-circle" class="w-4 h-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- Filters -->
        <Card>
            <CardContent class="pt-6">
                <div class="flex flex-col md:flex-row gap-4">
                    <div class="flex-1">
                        <Input v-model="searchQuery" placeholder="Search by name or manufacturer..." class="w-full">
                            <template #prefix>
                                <Icon name="lucide:search" class="w-4 h-4 text-muted-foreground" />
                            </template>
                        </Input>
                    </div>
                    <Select v-model="selectedType">
                        <SelectTrigger class="w-full sm:w-[200px]">
                            <SelectValue placeholder="Ingredient Type" />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem v-for="type in ingredientTypes" :key="type.value" :value="type.value">
                                <div class="flex items-center gap-2">
                                    <Icon :name="type.icon" class="w-4 h-4" />
                                    {{ type.label }}
                                </div>
                            </SelectItem>
                        </SelectContent>
                    </Select>
                </div>
            </CardContent>
        </Card>

        <!-- Stats -->
        <!-- Four across only from lg: at tablet width a quarter of the row
             is too narrow for "Fermentable" next to its icon (#180). -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
                <CardContent class="pt-6">
                    <div class="flex items-center gap-3">
                        <div
                            class="w-10 h-10 rounded-full bg-amber-100 dark:bg-amber-900 flex items-center justify-center">
                            <Icon name="lucide:layers" class="w-5 h-5 text-amber-600" />
                        </div>
                        <div>
                            <p class="text-2xl font-bold">{{ groups.length }}</p>
                            <p class="text-sm text-muted-foreground">Groups</p>
                        </div>
                    </div>
                </CardContent>
            </Card>
            <Card>
                <CardContent class="pt-6">
                    <div class="flex items-center gap-3">
                        <div
                            class="w-10 h-10 rounded-full bg-green-100 dark:bg-green-900 flex items-center justify-center">
                            <Icon name="lucide:building-2" class="w-5 h-5 text-green-600" />
                        </div>
                        <div>
                            <p class="text-2xl font-bold">{{ allManufacturers.length }}</p>
                            <p class="text-sm text-muted-foreground">Manufacturers</p>
                        </div>
                    </div>
                </CardContent>
            </Card>
            <Card>
                <CardContent class="pt-6">
                    <div class="flex items-center gap-3">
                        <div
                            class="w-10 h-10 rounded-full bg-blue-100 dark:bg-blue-900 flex items-center justify-center">
                            <Icon name="lucide:git-compare" class="w-5 h-5 text-blue-600" />
                        </div>
                        <div>
                            <p class="text-2xl font-bold">{{groups.reduce((sum, g) => sum + (g.entry_count || 0), 0)}}
                            </p>
                            <p class="text-sm text-muted-foreground">Entries</p>
                        </div>
                    </div>
                </CardContent>
            </Card>
            <!-- The type name is a word, not a count: on a phone it gets the
                 whole row, and it is cut with an ellipsis rather than spilling
                 over the card edge if it is still too long. -->
            <Card class="col-span-2 lg:col-span-1">
                <CardContent class="pt-6">
                    <div class="flex items-center gap-3">
                        <div
                            class="w-10 h-10 shrink-0 rounded-full bg-purple-100 dark:bg-purple-900 flex items-center justify-center">
                            <Icon name="lucide:wheat" class="w-5 h-5 text-purple-600" />
                        </div>
                        <div class="min-w-0">
                            <p class="text-2xl font-bold capitalize truncate" :title="selectedType">{{ selectedType }}</p>
                            <p class="text-sm text-muted-foreground">Type</p>
                        </div>
                    </div>
                </CardContent>
            </Card>
        </div>

        <!-- Loading -->
        <div v-if="loading" class="flex items-center justify-center py-12">
            <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
        </div>

        <!-- Substitution Table -->
        <Card v-else-if="groups.length > 0">
            <CardHeader>
                <CardTitle>Substitution Matrix</CardTitle>
                <CardDescription>
                    Click a row to view details or add equivalent products from other manufacturers
                </CardDescription>
            </CardHeader>
            <CardContent>
                <div class="overflow-x-auto">
                    <Table>
                        <TableHeader>
                            <TableRow>
                                <TableHead class="min-w-[200px] sticky left-0 bg-background">
                                    Ingredient
                                </TableHead>
                                <TableHead class="text-center">EBC Range</TableHead>
                                <TableHead v-for="mfr in allManufacturers" :key="mfr" class="min-w-[150px] text-center">
                                    {{ mfr }}
                                </TableHead>
                                <TableHead v-if="!readOnly" class="text-right">Actions</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            <TableRow v-for="group in groups" :key="group.id" class="hover:bg-muted/50">
                                <TableCell class="font-medium sticky left-0 bg-background">
                                    <div class="flex items-center gap-2">
                                        <Icon name="lucide:wheat" class="w-4 h-4 text-amber-600" />
                                        {{ group.name }}
                                    </div>
                                </TableCell>
                                <TableCell class="text-center">
                                    <Badge variant="outline">
                                        {{ group.ebc_min || '?' }} - {{ group.ebc_max || '?' }}
                                    </Badge>
                                </TableCell>
                                <TableCell v-for="mfr in allManufacturers" :key="mfr" class="text-center">
                                    <span v-if="group.manufacturer_list?.includes(mfr)" class="text-green-600">
                                        ✓
                                    </span>
                                    <span v-else class="text-muted-foreground">
                                        -
                                    </span>
                                </TableCell>
                                <TableCell v-if="!readOnly" class="text-right">
                                    <div class="flex items-center justify-end gap-1">
                                        <Button
                                            variant="ghost"
                                            size="sm"
                                            :aria-label="`Add an entry to ${group.name}`"
                                            :data-testid="`substitute-group-add-entry-${group.id}`"
                                            @click="openAddEntryDialog(group.id)">
                                            <Icon name="lucide:plus" class="w-4 h-4" />
                                        </Button>
                                        <Button variant="ghost" size="sm"
                                            class="text-destructive hover:text-destructive"
                                            :aria-label="`Delete ${group.name}`"
                                            :data-testid="`substitute-group-delete-${group.id}`"
                                            @click="deleteGroup(group.id)">
                                            <Icon name="lucide:trash-2" class="w-4 h-4" />
                                        </Button>
                                    </div>
                                </TableCell>
                            </TableRow>
                        </TableBody>
                    </Table>
                </div>
            </CardContent>
        </Card>

        <!-- Empty State -->
        <Card v-else>
            <CardContent class="py-12 text-center">
                <Icon name="lucide:database" class="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                <h3 class="text-lg font-semibold mb-2">No substitution groups yet</h3>
                <p class="text-muted-foreground mb-4">
                    Create your first substitution group to start tracking equivalent ingredients
                </p>
                <Button v-if="!readOnly" @click="showAddDialog = true">
                    <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                    Create First Group
                </Button>
            </CardContent>
        </Card>

        <!-- Detailed Groups List -->
        <div v-if="groups.length > 0" class="space-y-4">
            <h2 class="text-xl font-semibold">Detailed View</h2>
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <Card v-for="group in groups" :key="group.id">
                    <CardHeader class="pb-3">
                        <div class="flex items-start justify-between">
                            <div>
                                <CardTitle class="flex items-center gap-2">
                                    <Icon name="lucide:wheat" class="w-5 h-5 text-amber-600" />
                                    {{ group.name }}
                                </CardTitle>
                                <CardDescription v-if="group.description">
                                    {{ group.description }}
                                </CardDescription>
                            </div>
                            <Badge v-if="group.ebc_min || group.ebc_max" variant="secondary">
                                {{ group.ebc_min || '?' }} - {{ group.ebc_max || '?' }} EBC
                            </Badge>
                        </div>
                    </CardHeader>
                    <CardContent>
                        <!-- Each entry, with its Remove button (#673). -->
                        <ul v-if="entriesByGroup[group.id]" class="space-y-1">
                            <li
                                v-for="entry in entriesByGroup[group.id]"
                                :key="entry.id"
                                class="flex items-center gap-2 text-sm"
                            >
                                <Icon name="lucide:check-circle" class="w-4 h-4 shrink-0 text-green-600" />
                                <span class="min-w-0 flex-1 break-words">
                                    <span v-if="entry.manufacturer" class="font-medium">{{ entry.manufacturer }}</span>
                                    <span v-if="entry.manufacturer && entry.name"> &middot; </span>
                                    <span v-if="entry.name">{{ entry.name }}</span>
                                    <span v-if="!entry.manufacturer && !entry.name" class="text-muted-foreground">Unnamed entry</span>
                                    <span v-if="entry.ebc_value" class="text-muted-foreground"> ({{ entry.ebc_value }} EBC)</span>
                                </span>
                                <Button
                                    v-if="!readOnly"
                                    variant="ghost"
                                    size="icon"
                                    class="shrink-0 text-destructive hover:text-destructive"
                                    :aria-label="`Remove ${entryLabel(entry)} from ${group.name}`"
                                    :title="`Remove ${entryLabel(entry)}`"
                                    :data-testid="`substitute-entry-remove-${entry.id}`"
                                    @click="removeEntry(group, entry)">
                                    <Icon name="lucide:x" class="w-4 h-4" />
                                </Button>
                            </li>
                            <li v-if="entriesByGroup[group.id].length === 0" class="text-sm text-muted-foreground">
                                No entries yet
                            </li>
                        </ul>
                        <div v-else class="space-y-2">
                            <div v-for="mfr in group.manufacturer_list" :key="mfr"
                                class="flex items-center gap-2 text-sm">
                                <Icon name="lucide:check-circle" class="w-4 h-4 text-green-600" />
                                <span>{{ mfr }}</span>
                            </div>
                            <div v-if="group.manufacturer_list?.length === 0" class="text-sm text-muted-foreground">
                                No entries yet
                            </div>
                        </div>
                        <div v-if="!readOnly" class="flex gap-2 mt-4 pt-4 border-t">
                            <Button variant="outline" size="sm" class="flex-1" @click="openAddEntryDialog(group.id)">
                                <Icon name="lucide:plus" class="w-4 h-4 mr-1" />
                                Add Entry
                            </Button>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </div>

        <!-- Add Group Dialog -->
        <Dialog v-model:open="showAddDialog">
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Create Substitution Group</DialogTitle>
                    <DialogDescription>
                        Create a new group for equivalent ingredients (e.g., "Pilsner Malt")
                    </DialogDescription>
                </DialogHeader>
                <form @submit.prevent="createGroup" class="space-y-4">
                    <div class="space-y-2">
                        <Label for="group-name">Group Name *</Label>
                        <Input id="group-name" v-model="newGroup.name" placeholder="e.g., Pilsner Malt" required />
                    </div>
                    <div class="space-y-2">
                        <Label for="group-type">Ingredient Type</Label>
                        <Select v-model="newGroup.ingredient_type">
                            <SelectTrigger>
                                <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem v-for="type in ingredientTypes" :key="type.value" :value="type.value">
                                    {{ type.label }}
                                </SelectItem>
                            </SelectContent>
                        </Select>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-2">
                            <Label for="ebc-min">EBC Min</Label>
                            <Input id="ebc-min" v-model.number="newGroup.ebc_min" type="number" step="0.1"
                                placeholder="3" />
                        </div>
                        <div class="space-y-2">
                            <Label for="ebc-max">EBC Max</Label>
                            <Input id="ebc-max" v-model.number="newGroup.ebc_max" type="number" step="0.1"
                                placeholder="4.5" />
                        </div>
                    </div>
                    <div class="space-y-2">
                        <Label for="group-description">Description</Label>
                        <Textarea id="group-description" v-model="newGroup.description"
                            placeholder="Light base malt for Pilsner-style beers..." rows="2" />
                    </div>
                    <p v-if="createGroupError" role="alert" class="text-sm text-destructive">
                        {{ createGroupError }}
                    </p>
                    <DialogFooter>
                        <Button type="button" variant="outline" @click="showAddDialog = false">
                            Cancel
                        </Button>
                        <Button type="submit">Create Group</Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>

        <!-- Add Entry Dialog -->
        <Dialog v-model:open="showAddEntryDialog">
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Add Manufacturer Entry</DialogTitle>
                    <DialogDescription>
                        Add an equivalent product from a specific manufacturer
                    </DialogDescription>
                </DialogHeader>
                <form @submit.prevent="addEntry" class="space-y-4">
                    <div class="space-y-2">
                        <Label for="entry-manufacturer">Manufacturer *</Label>
                        <Input id="entry-manufacturer" v-model="newEntry.manufacturer"
                            placeholder="e.g., Viking Malt, Weyermann" required list="manufacturers-list" />
                        <datalist id="manufacturers-list">
                            <option v-for="mfr in manufacturers" :key="mfr" :value="mfr" />
                        </datalist>
                    </div>
                    <div class="space-y-2">
                        <Label for="entry-name">Product Name</Label>
                        <Input id="entry-name" v-model="newEntry.name" placeholder="e.g., Viking Pilsner Malt" />
                    </div>
                    <div class="space-y-2">
                        <Label for="entry-ebc">EBC Value</Label>
                        <Input id="entry-ebc" v-model="newEntry.ebc_value" placeholder="e.g., 3-4.5" />
                    </div>
                    <div class="space-y-2">
                        <Label for="entry-notes">Notes</Label>
                        <Textarea id="entry-notes" v-model="newEntry.notes" placeholder="Any additional notes..."
                            rows="2" />
                    </div>
                    <DialogFooter>
                        <Button type="button" variant="outline" @click="showAddEntryDialog = false">
                            Cancel
                        </Button>
                        <Button type="submit">Add Entry</Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    </div>
</template>
