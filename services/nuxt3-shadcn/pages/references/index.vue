<script setup lang="ts">
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import XMLImportReferenceDialog from '@/components/XML/ImportReferenceDialog.vue'
import XMLExportReferenceDialog from '@/components/XML/ExportReferenceDialog.vue'
import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import { plural } from '~/lib/plural'
import { safeExternalUrl } from '~/lib/safeUrl'

interface Reference {
  id: number
  name: string
  url: string
  description: string
  category: string
  favicon_url: string
}

// No remote favicon is rendered here (#372).
//
// Each row used to load `favicon_url` in an <img>. For most references that
// address is Google's favicon service with the reference's own URL in the
// query string, so opening this page told Google, from the brewer's browser,
// every link in a self-hosted reference list -- and logged a 404 for each
// site Google had no icon for. The rest pointed at the saved sites
// themselves, which is still a request to somebody else's server for every
// row. The list shows the bundled globe glyph instead and asks nobody
// anything. `favicon_url` stays in the data untouched.

const api = useApi()
const router = useRouter()

const references = ref<Reference[]>([])
const searchQuery = ref('')
const filterCategory = ref<string>('all')
const viewMode = useViewMode<'table' | 'cards'>('references', 'table', ['table', 'cards'])
const loading = ref(false)
const error = ref<string | null>(null)

// Get unique categories
const categories = computed(() => {
  const cats = new Set(
    references.value.map((ref) => ref.category).filter(Boolean)
  )
  return Array.from(cats).sort()
})

// Filtered references
const filteredReferences = computed(() => {
  let result = references.value

  // Filter by category
  if (filterCategory.value !== 'all') {
    result = result.filter((ref) => ref.category === filterCategory.value)
  }

  // Filter by search query
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(
      (ref) =>
        ref.name.toLowerCase().includes(query) ||
        ref.description?.toLowerCase().includes(query) ||
        ref.url.toLowerCase().includes(query)
    )
  }

  return result
})

async function fetchReferences() {
  loading.value = true
  error.value = null

  try {
    const response = await api.get<Reference[]>('/references')
    if (response.error.value) {
      error.value = response.error.value
    } else {
      references.value = response.data.value || []
    }
  } catch (err) {
    error.value = 'Failed to fetch references'
    console.error(err)
  } finally {
    loading.value = false
  }
}

async function deleteReference(id: number) {
  if (!confirm('Are you sure you want to delete this reference?')) {
    return
  }

  try {
    const response = await api.delete(`/references/${id}`)
    if (!response.error.value) {
      references.value = references.value.filter((ref) => ref.id !== id)
    } else {
      alert(`Failed to delete reference: ${response.error.value}`)
    }
  } catch (err) {
    console.error(err)
    alert('Failed to delete reference')
  }
}

// Only a web address is opened (release phase 4): a reference can come from
// an imported XML file, and window.open('javascript:...') runs it here.
function openUrl(url: string) {
  const href = safeExternalUrl(url)
  if (href) window.open(href, '_blank', 'noopener,noreferrer')
}

onMounted(fetchReferences)
</script>

<template>
  <ListPage
    title="References"
    icon="lucide:bookmark"
    description="Useful brewing resources and links"
    :count="`${filteredReferences.length} of ${plural(references.length, 'reference')}`"
    :loading="loading"
    loading-label="Loading references…"
    :error="error"
    :empty="references.length === 0"
    :no-matches="filteredReferences.length === 0"
    empty-icon="mdi:link-variant"
    empty-title="No references yet"
    empty-description="Start building your reference library"
    no-matches-title="No references match"
    @clear-filters="searchQuery = ''; filterCategory = 'all'"
  >
    <template #actions>
      <!-- Each dialog renders its own trigger Button (#642). -->
      <XMLImportReferenceDialog @imported="fetchReferences" />
      <XMLExportReferenceDialog />
      <Button as-child>
        <NuxtLink href="/references/newReferences">
          <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
          New Reference
        </NuxtLink>
      </Button>
    </template>

    <!-- Quick Navigation -->
    <template #notices>
      <Card
        class="bg-gradient-to-r from-amber-50 to-orange-50 dark:from-amber-950/30 dark:to-orange-950/30 border-amber-200 dark:border-amber-800">
        <CardContent class="py-4">
          <div class="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div class="flex items-center gap-3">
              <div class="w-10 h-10 shrink-0 rounded-lg bg-amber-100 dark:bg-amber-900 flex items-center justify-center">
                <Icon name="lucide:git-compare" class="w-5 h-5 text-amber-600" />
              </div>
              <div>
                <h2 class="font-semibold">Ingredient Substitution Table</h2>
                <p class="text-sm text-muted-foreground">Find equivalent malts, hops, and ingredients across manufacturers
                </p>
              </div>
            </div>
            <Button as-child variant="outline">
              <NuxtLink to="/references/substitutes">
                <Icon name="lucide:arrow-right" class="w-4 h-4 mr-2" />
                Open Substitutes
              </NuxtLink>
            </Button>
          </div>
        </CardContent>
      </Card>
    </template>

    <!-- Search & Filters -->
    <template #toolbar>
      <ListToolbar v-model:search="searchQuery" placeholder="Search references by name, description, or URL...">
        <div v-if="categories.length > 0" class="col-span-2 flex flex-wrap gap-2" role="group" aria-label="Category">
          <Button variant="outline" size="sm" :class="{
            'bg-primary text-primary-foreground': filterCategory === 'all',
          }" :aria-pressed="filterCategory === 'all'" @click="filterCategory = 'all'">
            All
          </Button>
          <Button v-for="category in categories" :key="category" variant="outline" size="sm" :class="{
            'bg-primary text-primary-foreground': filterCategory === category,
          }" :aria-pressed="filterCategory === category" @click="filterCategory = category">
            {{ category }}
          </Button>
        </div>
        <template #end>
          <ListViewToggle v-model="viewMode" />
        </template>
      </ListToolbar>
    </template>

    <template #empty-action>
      <Button as-child>
        <NuxtLink href="/references/newReferences">
          <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
          Add First Reference
        </NuxtLink>
      </Button>
    </template>

    <!-- Table View -->
    <!-- The count is in the page header now (#122). -->
    <Card v-if="viewMode === 'table'">
      <CardContent class="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead class="w-16">Logo</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>URL</TableHead>
              <TableHead>Description</TableHead>
              <TableHead>Category</TableHead>
              <TableHead class="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="reference in filteredReferences" :key="reference.id">
              <TableCell>
                <Icon
                  name="lucide:globe"
                  class="w-8 h-8 text-muted-foreground"
                  aria-hidden="true"
                  data-testid="reference-icon"
                />
              </TableCell>
              <TableCell class="font-medium">{{ reference.name }}</TableCell>
              <TableCell>
                <a :href="safeExternalUrl(reference.url)" target="_blank" rel="noopener noreferrer"
                  class="text-primary hover:underline inline-flex items-center gap-1">
                  {{ reference.url }}
                  <Icon name="mdi:open-in-new" class="h-3 w-3" />
                </a>
              </TableCell>
              <TableCell>{{ reference.description || 'N/A' }}</TableCell>
              <TableCell>
                <Badge v-if="reference.category" variant="outline">{{
                  reference.category
                  }}</Badge>
              </TableCell>
              <TableCell class="text-right space-x-2">
                <Button as-child variant="ghost" size="sm">
                  <NuxtLink :href="`/references/${reference.id}`">
                    <Icon name="mdi:pencil" class="h-4 w-4" />
                  </NuxtLink>
                </Button>
                <Button variant="ghost" size="sm" class="text-destructive hover:text-destructive"
                  @click="deleteReference(reference.id)">
                  <Icon name="mdi:delete" class="h-4 w-4" />
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </CardContent>
    </Card>

    <!-- Card View -->
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      <Card v-for="reference in filteredReferences" :key="reference.id" class="flex flex-col">
        <CardHeader class="pb-3">
          <div class="flex items-start gap-3">
            <Icon
              name="lucide:globe"
              class="w-12 h-12 shrink-0 text-muted-foreground"
              aria-hidden="true"
              data-testid="reference-icon"
            />
            <div class="flex-1 min-w-0">
              <CardTitle class="text-base line-clamp-2">{{
                reference.name
                }}</CardTitle>
              <Badge v-if="reference.category" variant="outline" class="mt-1 text-xs">
                {{ reference.category }}
              </Badge>
            </div>
          </div>
        </CardHeader>

        <CardContent class="flex-1 pb-3">
          <CardDescription class="line-clamp-3 text-sm">
            {{ reference.description || 'No description available' }}
          </CardDescription>
        </CardContent>

        <CardFooter class="flex gap-2 pt-3 border-t">
          <Button variant="default" size="sm" class="flex-1" @click="openUrl(reference.url)">
            <Icon name="mdi:open-in-new" class="mr-1 h-4 w-4" />
            Visit
          </Button>
          <Button variant="outline" size="sm" @click="router.push(`/references/${reference.id}`)">
            <Icon name="mdi:pencil" class="h-4 w-4" />
          </Button>
          <Button variant="outline" size="sm" class="text-destructive hover:text-destructive"
            @click="deleteReference(reference.id)">
            <Icon name="mdi:delete" class="h-4 w-4" />
          </Button>
        </CardFooter>
      </Card>
    </div>
  </ListPage>
</template>
