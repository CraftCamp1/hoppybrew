<script setup lang="ts">
/**
 * One shared recipe (docs/shared-recipes.md): what is in it, who wrote it,
 * under which licence, and Copy to my recipes.
 *
 * Drawn with the recipe page's own cards, over `preview`: the recipe in the
 * app's fields as the server would store a copy of it. So a shared recipe
 * looks here as it will among your own, and its figures are the copy's.
 */
import FermentablesBlock from '@/components/recipe/FermentablesBlock.vue'
import FermentationBlock from '@/components/recipe/FermentationBlock.vue'
import HopsBlock from '@/components/recipe/HopsBlock.vue'
import MashBlock from '@/components/recipe/MashBlock.vue'
import MiscsBlock from '@/components/recipe/MiscsBlock.vue'
import NotesBlock from '@/components/recipe/NotesBlock.vue'
import RecipeDetailParametersCard from '@/components/recipe/detail/RecipeDetailParametersCard.vue'
import RecipeDetailVitalsCard from '@/components/recipe/detail/RecipeDetailVitalsCard.vue'
import SharedRecipeCredit from '@/components/recipe/shared/SharedRecipeCredit.vue'
import SharedRecipeRatings from '@/components/recipe/shared/SharedRecipeRatings.vue'
import WaterBlock from '@/components/recipe/WaterBlock.vue'
import YeastBlock from '@/components/recipe/YeastBlock.vue'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/composables/useApi'
import { emptyRecipeEditForm } from '@/composables/recipeDetail'
import { useSharedRecipesApi } from '@/composables/useSharedRecipes'
import { useToast } from '@/composables/useToast'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { formatDateTime } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import { sharedMashProfile, sharedWaterProfiles } from '@/lib/sharedRecipe'
import type { SharedRecipeDetail } from '@/types/sharedRecipe'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { getOne, copy } = useSharedRecipesApi()

const shared = ref<SharedRecipeDetail | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const copying = ref(false)

const recipe = computed(() => shared.value?.preview ?? null)
const file = computed(() => shared.value?.recipe ?? null)
// Whoever rated it has brewed it.
const notBrewed = computed(() => file.value?.brewed !== 'yes' && !shared.value?.rating)
const beverage = computed(() => beverageTypeDefinition(recipe.value?.beverage_type))
const isMust = computed(() => beverage.value.ingredients.must)
const mash = computed(() => sharedMashProfile(file.value?.mash))
const water = computed(() => sharedWaterProfiles(file.value?.water))
const noForm = emptyRecipeEditForm()

// Copying writes, which the API refuses a viewer: they are not offered it.
// `/auth/me` first, so the button does not flash; with auth off nobody is
// read-only.
const { loaded: userLoaded, readOnly, load: loadCurrentUser } = useCurrentUser()
const canCopy = computed(() => userLoaded.value && !readOnly.value)

async function load() {
  loading.value = true
  error.value = null
  try {
    shared.value = await getOne(String(route.params.slug))
  } catch (e) {
    error.value = errorMessage(e, tx('The recipe could not be loaded.'))
  }
  loading.value = false
}

async function copyToMine() {
  if (copying.value || !file.value) return
  copying.value = true
  try {
    const mine = await copy(String(route.params.slug))
    toast.success(tx('"{0}" is now in your recipes', [mine.name]))
    await router.push(`/recipes/${mine.id}`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : tx('The recipe could not be copied. Try again.'))
  }
  copying.value = false
}

useHead({ title: computed(() => (file.value ? tx('{0} - Shared Recipe', [file.value.name]) : tx('Shared Recipe'))) })
onMounted(() => Promise.all([load(), loadCurrentUser()]))
</script>

<template>
  <div class="w-full space-y-6 py-6" data-testid="shared-recipe-page">
    <div class="flex flex-row flex-wrap items-center justify-between gap-4 rounded-lg border border-border bg-card p-4">
      <NuxtLink
        to="/library/recipes"
        class="flex items-center text-muted-foreground transition-colors hover:text-foreground pointer-coarse:min-h-10"
      >
        <Icon name="lucide:chevron-left" class="mr-1 h-4 w-4" />
        Back to Shared Recipes
      </NuxtLink>
      <Button v-if="recipe && canCopy" :disabled="copying" data-testid="copy-shared-recipe" @click="copyToMine">
        <Icon :name="copying ? 'lucide:loader-2' : 'lucide:copy'" class="mr-2 h-4 w-4" :class="{ 'animate-spin': copying }" />
        Copy to my recipes
      </Button>
      <p v-else-if="recipe && userLoaded" class="text-sm text-muted-foreground" data-testid="copy-not-allowed">
        Your account can look but not copy.
      </p>
    </div>

    <div v-if="loading && !shared" role="status" aria-live="polite" class="flex items-center justify-center py-12">
      <Icon name="lucide:loader-2" class="h-8 w-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <span class="sr-only">Loading the recipe…</span>
    </div>

    <Alert v-else-if="error" variant="destructive" data-testid="shared-recipe-error">
      <Icon name="lucide:alert-circle" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>This recipe cannot be shown</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
      <Button variant="outline" size="sm" class="mt-3" @click="load">Try again</Button>
    </Alert>

    <template v-else-if="shared && recipe && file">
      <Alert v-if="shared.status === 'cached'" data-testid="shared-recipes-cached">
        <Icon name="lucide:cloud-off" class="h-4 w-4" aria-hidden="true" />
        <AlertTitle>Last copy, from {{ formatDateTime(shared.fetched_at) }}</AlertTitle>
        <AlertDescription>The shared recipes cannot be reached right now. You can still copy this one.</AlertDescription>
      </Alert>

      <div class="space-y-2">
        <div class="flex flex-wrap items-center gap-2 sm:gap-3">
          <h1 class="break-words text-3xl font-bold tracking-tight text-foreground">{{ file.name }}</h1>
          <BeverageTypeBadge :type="recipe.beverage_type" />
          <Badge v-if="recipe.type && beverage.hasMethod" variant="secondary">{{ recipe.type }}</Badge>
          <Badge v-if="notBrewed" variant="outline" data-testid="not-brewed-yet">Not brewed yet</Badge>
        </div>
        <p v-if="file.style" class="text-lg text-muted-foreground">{{ file.style.name }}</p>
        <p v-if="file.brewed !== 'yes'" class="text-sm text-muted-foreground">
          Its author has not brewed this one yet{{ shared.rating ? ', but others have' : '' }}. The figures are worked
          out, not measured.
        </p>
      </div>

      <SharedRecipeCredit :source="{ ...file, url: shared.url }" />

      <RecipeDetailParametersCard :recipe="recipe" :is-edit-mode="false" :form="noForm" />
      <RecipeDetailVitalsCard :recipe="recipe" />

      <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <FermentablesBlock
          v-if="recipe.fermentables?.length" :fermentables="recipe.fermentables" :must="isMust"
          :title="beverage.ingredients.fermentablesLabel" />
        <HopsBlock v-if="recipe.hops?.length" :hops="recipe.hops" />
        <YeastBlock
          v-if="recipe.yeasts?.length" :yeasts="recipe.yeasts" :batch-size="recipe.batch_size" :og="shared.og" />
        <MiscsBlock v-if="recipe.miscs?.length" :miscs="recipe.miscs" :title="beverage.ingredients.miscsLabel" />
      </div>
      <div class="space-y-6">
        <WaterBlock v-if="water.length" :water="water" />
        <MashBlock v-if="mash" :mash="mash" />
        <FermentationBlock :recipe="recipe" />
        <NotesBlock :recipe="recipe" />
      </div>
      <SharedRecipeRatings :rating="shared.rating" :url="shared.url" :name="file.name" />
    </template>
  </div>
</template>
