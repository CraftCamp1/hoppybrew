<script setup lang="ts">
/**
 * Shared Recipes: the public collection (docs/shared-recipes.md).
 *
 * Not the recipe list ("Recipe Library", your own recipes at /recipes) and
 * not the ingredient library: other brewers' recipes, to look at and copy.
 *
 * The server fetches the list when this page is opened and at no other time.
 * It says which of four states it is in: the list, the last copy (the
 * collection did not answer), nothing to show, or switched off.
 *
 * `?style=` opens it on one style (the links of the Styles page). It leaves
 * the address as soon as the filters say something else, so Back does not
 * bring back a filter that was cleared.
 */
import SharedRecipeCard from '@/components/recipe/shared/SharedRecipeCard.vue'
import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { ALL, useSharedRecipes } from '@/composables/useSharedRecipes'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { formatDateTime } from '@/lib/dates'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const {
  filters,
  items,
  total,
  status,
  message,
  fetchedAt,
  beverageTypes,
  styles,
  sorts,
  filtered,
  loading,
  starting,
  error,
  load,
  clearFilters,
  showStyle,
} = useSharedRecipes()

const off = computed(() => status.value === 'off')
const hasList = computed(() => status.value === 'fresh' || status.value === 'cached')
const showTypes = computed(() => beverageTypes.value.length > 1)
const count = computed(() => {
  if (!hasList.value) return undefined
  return filtered.value
    ? tx('{0} of {1}', [items.value.length, plural(total.value, 'recipe')])
    : plural(total.value, 'recipe')
})
const failure = computed(
  () => error.value ?? (status.value === 'unavailable' ? message.value : null)
)

const route = useRoute()
const router = useRouter()
const linkedStyle = computed(() => (typeof route.query.style === 'string' ? route.query.style : ''))
if (linkedStyle.value) showStyle(linkedStyle.value)
watch(
  () => filters.value.style,
  (style) => {
    if (linkedStyle.value && style !== linkedStyle.value) router.replace({ path: route.path, query: {} })
  }
)

useHead({ title: tx('Shared Recipes') })
onMounted(load)
</script>

<template>
  <ListPage
    title="Shared Recipes"
    icon="lucide:users"
    description="Recipes from other brewers, to brew as they are or to make your own."
    :count="count"
    :loading="starting"
    loading-label="Loading shared recipes…"
    :error="failure"
    :empty="total === 0"
    :no-matches="items.length === 0"
    :empty-icon="off ? 'lucide:cloud-off' : 'lucide:users'"
    :empty-title="off ? 'Shared recipes are switched off' : 'No shared recipes yet'"
    :empty-description="
      off
        ? 'This server does not contact the shared recipes. Whoever runs it can switch them on with HOPPYBREW_SHARED_RECIPES_URL.'
        : 'The collection is empty. Open one of your own recipes and choose Share to add the first one.'
    "
    no-matches-title="No recipes match"
    @clear-filters="clearFilters"
  >
    <template v-if="status === 'cached'" #notices>
      <Alert data-testid="shared-recipes-cached">
        <Icon name="lucide:cloud-off" class="h-4 w-4" aria-hidden="true" />
        <AlertTitle>Last copy, from {{ formatDateTime(fetchedAt) }}</AlertTitle>
        <AlertDescription>{{ message }}</AlertDescription>
      </Alert>
    </template>

    <template v-if="hasList && total > 0" #toolbar>
      <ListToolbar
        v-model:search="filters.search"
        placeholder="Search by name, style, ingredient, author..."
        search-label="Search shared recipes"
      >
        <Select v-if="showTypes" v-model="filters.beverageType">
          <SelectTrigger class="w-full sm:w-[150px]" aria-label="Beverage" data-testid="beverage-type-filter">
            <SelectValue placeholder="Beverage" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem :value="ALL">All beverages</SelectItem>
            <SelectItem v-for="type in beverageTypes" :key="type" :value="type">
              {{ beverageTypeDefinition(type).label }}
            </SelectItem>
          </SelectContent>
        </Select>
        <Select v-model="filters.style">
          <SelectTrigger class="w-full sm:w-[200px]" aria-label="Style" data-testid="style-filter">
            <SelectValue placeholder="Style" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem :value="ALL">All styles</SelectItem>
            <SelectItem v-for="style in styles" :key="style" :value="style">{{ style }}</SelectItem>
          </SelectContent>
        </Select>
        <Select v-model="filters.sort">
          <SelectTrigger class="w-full sm:w-[170px]" aria-label="Sort by" data-testid="sort">
            <SelectValue placeholder="Sort by" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem v-for="sort in sorts" :key="sort.value" :value="sort.value">
              {{ sort.label }}
            </SelectItem>
          </SelectContent>
        </Select>
        <template v-if="filtered" #end>
          <Button variant="ghost" size="icon" aria-label="Clear filters" title="Clear filters" @click="clearFilters">
            <Icon name="lucide:x" class="h-4 w-4" />
          </Button>
        </template>
      </ListToolbar>
    </template>

    <template #error-action>
      <Button variant="outline" size="sm" :disabled="loading" data-testid="shared-recipes-retry" @click="load">
        Try again
      </Button>
    </template>

    <template #empty-action>
      <Button variant="outline" as-child>
        <NuxtLink to="/recipes">Go to my recipes</NuxtLink>
      </Button>
    </template>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" data-testid="shared-recipes">
      <SharedRecipeCard
        v-for="recipe in items" :key="recipe.slug" :recipe="recipe" :show-type="showTypes" />
    </div>
  </ListPage>
</template>
