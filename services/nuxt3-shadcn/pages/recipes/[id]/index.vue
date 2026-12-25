<script setup lang="ts">
/**
 * Recipe page: one recipe, viewed or edited in place (`?edit=1`), or a brewed
 * snapshot shown read-only.
 *
 * Split into components (components/recipe/detail/) and composables (#66):
 * `useRecipeDetail` holds the recipe, the mode and the edit form, the actions,
 * the image dialog (`useRecipeImageDialog`) and the stock links
 * (`useRecipeStockLinks`); the pure helpers are in `recipeDetail.ts`.
 */
import { Alert, AlertTitle, AlertDescription } from '@/components/ui/alert'
import StyleMatchCard from '@/components/recipe/StyleMatchCard.vue'
import ScaleRecipeSheet from '@/components/recipe/ScaleRecipeSheet.vue'
import RecipeDetailActionBar from '@/components/recipe/detail/RecipeDetailActionBar.vue'
import RecipeDetailDeleteDialog from '@/components/recipe/detail/RecipeDetailDeleteDialog.vue'
import RecipeDetailHeading from '@/components/recipe/detail/RecipeDetailHeading.vue'
import RecipeDetailImage from '@/components/recipe/detail/RecipeDetailImage.vue'
import RecipeDetailParametersCard from '@/components/recipe/detail/RecipeDetailParametersCard.vue'
import RecipeDetailSnapshotBanner from '@/components/recipe/detail/RecipeDetailSnapshotBanner.vue'
import RecipeDetailVitalsCard from '@/components/recipe/detail/RecipeDetailVitalsCard.vue'
import { defineAsyncComponent } from 'vue'
import ShareRecipeDialog from '@/components/recipe/shared/ShareRecipeDialog.vue'
import SharedRecipeCredit from '@/components/recipe/shared/SharedRecipeCredit.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { Button } from '@/components/ui/button'
import ExpectedFlavoursFold from '@/components/flavour/ExpectedFlavoursFold.vue'
import RecipeIngredientDialog from '@/components/recipe/RecipeIngredientDialog.vue'
import { recipeDetailStyleId, recipeDetailStyleName } from '@/composables/recipeDetail'
import { useAiPage } from '@/composables/useAiChat'
import { useRecipeDetail } from '@/composables/useRecipeDetail'
import { useRecipeIngredientEditor } from '@/composables/useRecipeIngredientEditor'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { storedColourToEbc } from '@/lib/colour'
import { sharedMashProfile, sharedWaterProfiles } from '@/lib/sharedRecipe'
import { PRESERVATIVE_WARNING, juicesWithPreservatives } from '@/lib/must'
import { tx } from '@/lib/translate'

// Fetched when the fold is opened.
const RecipeFlavourView = defineAsyncComponent(() => import('@/components/recipe/RecipeFlavourView.vue'))

const {
  recipe,
  recipeError,
  isLoading,
  isSnapshot,
  isEditMode,
  snapshotBatchLabel,
  snapshotIsPlan,
  deleteDialogOpen,
  form,
  styleId,
  recipeCharacter,
  loadRecipe,
  scaleSheetOpen,
  isAdmin,
  canWrite,
  assignOwner,
  toggleMode,
  startBatchFromRecipe,
  saveRecipeChanges,
  deleteRecipe,
  cloneRecipe,
  imageDialogOpen,
  imageUrlInput,
  imageSaving,
  markImageFailed,
  hasCustomImage,
  hasStoredImageUrl,
  onImageUrlSave,
  removeImage,
  onFileSelected,
  hasStock,
  linkedFermentables,
  linkedHops,
  linkedYeasts,
  linkedMiscs,
  handleFermentableLink,
  handleFermentableUnlink,
  handleCreateNewFermentable,
  handleHopLink,
  handleHopUnlink,
  handleCreateNewHop,
  handleYeastLink,
  handleYeastUnlink,
  handleCreateNewYeast,
  handleMiscLink,
  handleMiscUnlink,
  handleCreateNewMisc,
} = useRecipeDetail()

// Adding, editing and removing ingredients (useRecipeIngredientEditor). Offered
// while a writer edits an ordinary recipe -- never to a viewer, never on a
// brewed snapshot (`isEditMode` is false for both). Each change is saved at
// once and the recipe re-read, so the estimated OG, FG and ABV, the IBU and
// the colour the server recomputes show straight away.
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
const ingredientsEditable = computed(() => isEditMode.value && canWrite.value)
const hasIngredients = computed(() => {
  const r = recipe.value
  return !!(r?.fermentables?.length || r?.hops?.length || r?.yeasts?.length || r?.miscs?.length)
})
// What the recipe makes decides which blocks and figures it has
// (lib/beverageTypes.ts): a cider has a must instead of a grain bill, no
// hops, no IBU and no colour, and cannot be brewed from the app yet.
const beverage = computed(() => beverageTypeDefinition(recipe.value?.beverage_type))
const isMust = computed(() => beverage.value.ingredients.must)
const brewBlockedHint = computed(() => (beverage.value.brewable ? '' : beverage.value.brewHint))
const preservativeJuices = computed(() =>
  isMust.value ? juicesWithPreservatives(recipe.value?.fermentables) : []
)
// A copy of a shared recipe (docs/shared-recipes.md) keeps its credit, its
// mash and its water there: a recipe has no fields of its own for them.
const sharedSource = computed(() => recipe.value?.shared_source ?? null)
const waterProfiles = computed(() => {
  const own = recipe.value?.water_profiles
  return own?.length ? own : sharedWaterProfiles(sharedSource.value?.water)
})
const mashProfile = computed(
  () => recipe.value?.mash_profile ?? sharedMashProfile(sharedSource.value?.mash)
)
const shareOpen = ref(false)

const {
  ingredientDialogOpen,
  ingredientKind,
  ingredientEditing,
  ingredientForm,
  ingredientError,
  ingredientSaving,
  ingredientLibrary,
  ingredientOptions,
  colourUnit,
  openAddIngredient,
  openEditIngredient,
  onIngredientNameChange,
  saveIngredient,
  removeIngredient,
} = useRecipeIngredientEditor({
  recipeId: () => recipe.value?.id,
  reload: loadRecipe,
  confirm: async (request) => (await confirmDialog.value?.ask(request)) ?? false,
  beverageType: () => recipe.value?.beverage_type,
})

// What the AI chat, when there is one, sees of this page.
useAiPage(() =>
  recipe.value && !isSnapshot.value
    ? {
        kind: 'recipe',
        id: Number(recipe.value.id),
        name: recipe.value.name,
        beverageType: recipe.value.beverage_type,
        editing: isEditMode.value,
        reload: loadRecipe,
      }
    : null
)

// Set page title
useHead({
  title: computed(() =>
    recipe.value ? tx('{0} - Recipe', [recipe.value.name]) : tx('Recipe Details')
  ),
})
</script>

<template>
  <div class="w-full py-6 space-y-6">
    <!-- Loading State -->
    <div v-if="isLoading && !recipe" class="flex items-center justify-center py-12">
      <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
    </div>

    <!-- Recipe Detail View -->
    <div v-else-if="recipe" class="space-y-6">
      <Alert v-if="recipeError" variant="destructive">
        <Icon name="lucide:alert-circle" class="w-4 h-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>{{ recipeError }}</AlertDescription>
      </Alert>

      <!-- Top Action Bar -->
      <RecipeDetailActionBar
        :is-edit-mode="isEditMode"
        :is-snapshot="isSnapshot"
        :can-write="canWrite"
        :brew-blocked-hint="brewBlockedHint"
        :can-make-mine="beverage.key === 'beer'"
        @toggle-mode="toggleMode"
        @save="saveRecipeChanges"
        @start-batch="startBatchFromRecipe"
        @make-mine="navigateTo(`/recipes/${recipe.id}/make-it-mine`)"
        @clone="cloneRecipe"
        @scale="scaleSheetOpen = true"
        @share="shareOpen = true"
        @delete="deleteDialogOpen = true"
      />

      <!-- A brewed snapshot is shown read-only (#552) -->
      <RecipeDetailSnapshotBanner
        v-if="isSnapshot"
        :recipe="recipe"
        :batch-label="snapshotBatchLabel"
        :is-plan="snapshotIsPlan"
      />

      <!-- Scaling sheet (#452), opened from the actions menu -->
      <ScaleRecipeSheet
        v-model:open="scaleSheetOpen"
        :recipe="recipe"
        @scaled="loadRecipe"
      />

      <!-- Delete confirmation (controlled; opened from the actions menu) -->
      <RecipeDetailDeleteDialog
        v-model:open="deleteDialogOpen"
        :recipe-name="recipe.name"
        @confirm="deleteRecipe"
      />

      <!-- What sharing this recipe would publish; opened from the menu -->
      <ShareRecipeDialog
        v-if="canWrite && !isSnapshot"
        v-model:open="shareOpen"
        :recipe-id="recipe.id"
        :recipe-name="recipe.name"
      />

      <!-- Header with Recipe Info -->
      <div class="flex flex-col md:flex-row gap-6">
        <!-- Left: Image/Glass Preview -->
        <RecipeDetailImage
          v-model:open="imageDialogOpen"
          v-model:image-url="imageUrlInput"
          :recipe="recipe"
          :has-custom-image="hasCustomImage"
          :has-stored-image-url="hasStoredImageUrl"
          :is-snapshot="isSnapshot"
          :can-write="canWrite"
          :image-saving="imageSaving"
          @image-error="markImageFailed"
          @file-selected="onFileSelected"
          @remove="removeImage"
          @save="onImageUrlSave"
        />

        <!-- Right: Recipe Title and Basic Info -->
        <RecipeDetailHeading
          v-model:style-id="styleId"
          :recipe="recipe"
          :is-edit-mode="isEditMode"
          :is-snapshot="isSnapshot"
          :is-admin="isAdmin"
          :form="form"
          :assign-owner="assignOwner"
        />
      </div>

      <!-- Whose recipe a copy of a shared one is; the licence asks for it -->
      <SharedRecipeCredit v-if="sharedSource" :source="sharedSource" copy :show-style="!recipe.style" />

      <!-- Recipe Parameters Card -->
      <RecipeDetailParametersCard :recipe="recipe" :is-edit-mode="isEditMode" :form="form" />

      <!-- Vital Statistics -->
      <RecipeDetailVitalsCard :recipe="recipe" />

      <!-- A juice with a preservative: said at the top, where the figures are -->
      <Alert v-if="preservativeJuices.length" data-testid="recipe-preservative-warning" class="border-warn/40">
        <Icon name="lucide:alert-triangle" class="w-4 h-4" />
        <AlertTitle>{{ preservativeJuices.map((juice) => juice.name || 'A juice').join(', ') }}</AlertTitle>
        <AlertDescription>{{ PRESERVATIVE_WARNING }}</AlertDescription>
      </Alert>

      <!-- Style Matching Card. A cider is matched against cider styles, on
           its gravities and strength: it has no IBU and no colour. -->
      <StyleMatchCard
        :recipe-og="recipe.og || recipe.est_og" :recipe-fg="recipe.fg || recipe.est_fg"
        :recipe-abv="recipe.abv || recipe.est_abv" :recipe-ibu="isMust ? undefined : recipe.ibu"
        :recipe-ebc="isMust ? undefined : storedColourToEbc(recipe.est_color || recipe.color)"
        :current-style-name="recipeDetailStyleName(recipe.style)"
        :current-style-id="recipeDetailStyleId(recipe)"
        :beverage-type="beverage.key"
        :character-signals="isMust ? [] : recipeCharacter" :can-write="canWrite" />

      <!-- Recipe Overview Block -->
      <RecipeBlock v-if="recipe" :recipe="recipe" />

      <!-- Ingredients Sections -->
      <!--
        A recipe with no ingredients says so (a new recipe lands here from the
        create form), and a writer is offered the way in: edit mode, where each
        block has Add and every row Edit and Remove.
      -->
      <div
        v-if="!hasIngredients && !ingredientsEditable"
        class="rounded-lg border border-dashed border-border p-6 text-center space-y-3"
        data-testid="ingredients-empty"
      >
        <p class="text-muted-foreground">This recipe has no ingredients yet.</p>
        <Button
          v-if="canWrite && !isSnapshot" class="min-h-11"
          data-testid="ingredients-start-editing" @click="toggleMode">
          <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
          Add ingredients
        </Button>
      </div>
      <p v-if="ingredientsEditable && isMust" class="text-sm text-muted-foreground" data-testid="ingredients-edit-note">
        Ingredient changes are saved as you make them; the estimated OG, FG and ABV are worked out again from the
        juice and the sugars. The FG assumes they ferment out completely; type an FG above to plan a cider that
        stops sweet.
      </p>
      <p v-else-if="ingredientsEditable" class="text-sm text-muted-foreground" data-testid="ingredients-edit-note">
        Ingredient changes are saved as you make them; the estimated OG, FG and ABV, the IBU and the colour are
        worked out again from them.
        <template v-if="!recipe.efficiency && !recipe.equipment?.brewhouse_efficiency">
          No efficiency is set, so the OG is estimated at 75%.
        </template>
        <template v-if="!recipe.og && !recipe.est_og">
          The OG is estimated once there are malts with a yield or potential; until then the hops have no IBU.
        </template>
      </p>
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <!-- Fermentables -->
        <FermentablesBlock
          v-if="recipe.fermentables?.length || ingredientsEditable"
          :fermentables="recipe.fermentables || []" :show-linking-controls="isEditMode" :linked-items="linkedFermentables" :has-stock="hasStock"
          :editable="ingredientsEditable" :must="isMust" :title="beverage.ingredients.fermentablesLabel"
          @link="handleFermentableLink" @unlink="handleFermentableUnlink" @create-new="handleCreateNewFermentable"
          @add="openAddIngredient('fermentable')" @edit="(row) => openEditIngredient('fermentable', row)"
          @remove="(row) => removeIngredient('fermentable', row)" />

        <!-- Hops -->
        <HopsBlock
          v-if="recipe.hops?.length || (ingredientsEditable && beverage.ingredients.hops)" :hops="recipe.hops || []" :show-linking-controls="isEditMode"
          :linked-items="linkedHops" :has-stock="hasStock" :editable="ingredientsEditable"
          @link="handleHopLink" @unlink="handleHopUnlink" @create-new="handleCreateNewHop"
          @add="openAddIngredient('hop')" @edit="(row) => openEditIngredient('hop', row)"
          @remove="(row) => removeIngredient('hop', row)" />

        <!-- Yeasts -->
        <YeastBlock
          v-if="recipe.yeasts?.length || ingredientsEditable" :yeasts="recipe.yeasts || []"
          :batch-size="recipe.batch_size || 20" :og="recipe.og || recipe.est_og || 1.050"
          :show-linking-controls="isEditMode" :linked-items="linkedYeasts" :has-stock="hasStock" :editable="ingredientsEditable"
          @link="handleYeastLink" @unlink="handleYeastUnlink" @create-new="handleCreateNewYeast"
          @add="openAddIngredient('yeast')" @edit="(row) => openEditIngredient('yeast', row)"
          @remove="(row) => removeIngredient('yeast', row)" />

        <!-- Miscs -->
        <MiscsBlock
          v-if="recipe.miscs?.length || ingredientsEditable" :miscs="recipe.miscs || []"
          :show-linking-controls="isEditMode" :linked-items="linkedMiscs" :has-stock="hasStock" :editable="ingredientsEditable"
          :title="beverage.ingredients.miscsLabel" :add-label="isMust ? 'Add additive' : 'Add misc'"
          @link="handleMiscLink" @unlink="handleMiscUnlink" @create-new="handleCreateNewMisc"
          @add="openAddIngredient('misc')" @edit="(row) => openEditIngredient('misc', row)"
          @remove="(row) => removeIngredient('misc', row)" />
      </div>

      <RecipeIngredientDialog
        v-model:open="ingredientDialogOpen"
        v-model:form="ingredientForm"
        :kind="ingredientKind"
        :editing="!!ingredientEditing"
        :library="ingredientLibrary"
        :options="ingredientOptions"
        :colour-unit="colourUnit"
        :error="ingredientError"
        :saving="ingredientSaving"
        @save="saveIngredient"
        @name-change="onIngredientNameChange"
      />
      <ConfirmDialog ref="confirmDialog" />

      <!-- What the ingredients should taste of, folded -->
      <ExpectedFlavoursFold v-if="hasIngredients" hint="What these ingredients should taste of.">
        <RecipeFlavourView :recipe="recipe" />
      </ExpectedFlavoursFold>

      <!-- Additional Information Blocks -->
      <div class="space-y-6">
        <EquipmentBlock
          v-if="recipe.equipment"
          :equipment="recipe.equipment"
          :batch-size="recipe.batch_size"
        />
        <StyleBlock
          v-if="recipe.style_profile || recipe.style_guideline" :style-profile="recipe.style_profile"
          :style-guideline="recipe.style_guideline" :recipe-o-g="recipe.og || recipe.est_og"
          :recipe-f-g="recipe.fg || recipe.est_fg" :recipe-a-b-v="recipe.abv || recipe.est_abv"
          :recipe-i-b-u="recipe.ibu" :recipe-s-r-m="recipe.est_color" />
        <WaterBlock v-if="waterProfiles.length" :water="waterProfiles" />
        <MashBlock v-if="mashProfile" :mash="mashProfile" />
        <FermentationBlock :recipe="recipe" />
        <NotesBlock :recipe="recipe" />
      </div>
    </div>

    <!-- Error State when no recipe is available -->
    <div v-else class="flex items-center justify-center py-12">
      <div class="text-center space-y-4">
        <Alert variant="destructive" class="max-w-md mx-auto">
          <Icon name="lucide:alert-circle" class="w-4 h-4" />
          <AlertTitle>Recipe Not Found</AlertTitle>
          <AlertDescription>{{ recipeError || 'Recipe not found.' }}</AlertDescription>
        </Alert>
        <nuxt-link to="/recipes" class="inline-flex items-center gap-2 text-primary hover:text-primary/80 pointer-coarse:min-h-10">
          <Icon name="lucide:arrow-left" class="w-4 h-4" />
          Back to Recipes
        </nuxt-link>
      </div>
    </div>
  </div>
</template>
