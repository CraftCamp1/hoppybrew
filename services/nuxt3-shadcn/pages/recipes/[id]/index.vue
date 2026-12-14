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
import { recipeDetailStyleId, recipeDetailStyleName } from '@/composables/recipeDetail'
import { useRecipeDetail } from '@/composables/useRecipeDetail'
import { storedColourToEbc } from '@/lib/colour'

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

// Set page title
useHead({
  title: computed(() =>
    recipe.value ? `${recipe.value.name} - Recipe` : 'Recipe Details'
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
        @toggle-mode="toggleMode"
        @save="saveRecipeChanges"
        @start-batch="startBatchFromRecipe"
        @clone="cloneRecipe"
        @scale="scaleSheetOpen = true"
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

      <!-- Recipe Parameters Card -->
      <RecipeDetailParametersCard :recipe="recipe" :is-edit-mode="isEditMode" :form="form" />

      <!-- Vital Statistics -->
      <RecipeDetailVitalsCard :recipe="recipe" />

      <!-- Style Matching Card -->
      <StyleMatchCard
        :recipe-og="recipe.og || recipe.est_og" :recipe-fg="recipe.fg || recipe.est_fg"
        :recipe-abv="recipe.abv || recipe.est_abv" :recipe-ibu="recipe.ibu"
        :recipe-ebc="storedColourToEbc(recipe.est_color || recipe.color)" :current-style-name="recipeDetailStyleName(recipe.style)"
        :current-style-id="recipeDetailStyleId(recipe)"
        :character-signals="recipeCharacter" />

      <!-- Recipe Overview Block -->
      <RecipeBlock v-if="recipe" :recipe="recipe" />

      <!-- Ingredients Sections -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <!-- Fermentables -->
        <FermentablesBlock
          v-if="recipe.fermentables && recipe.fermentables.length > 0"
          :fermentables="recipe.fermentables" :show-linking-controls="isEditMode" :linked-items="linkedFermentables"
          @link="handleFermentableLink" @unlink="handleFermentableUnlink" @create-new="handleCreateNewFermentable" />

        <!-- Hops -->
        <HopsBlock
          v-if="recipe.hops && recipe.hops.length > 0" :hops="recipe.hops" :show-linking-controls="isEditMode"
          :linked-items="linkedHops" @link="handleHopLink" @unlink="handleHopUnlink" @create-new="handleCreateNewHop" />

        <!-- Yeasts -->
        <YeastBlock
          v-if="recipe.yeasts && recipe.yeasts.length > 0" :yeasts="recipe.yeasts"
          :batch-size="recipe.batch_size || 20" :og="recipe.og || recipe.est_og || 1.050"
          :show-linking-controls="isEditMode" :linked-items="linkedYeasts" @link="handleYeastLink"
          @unlink="handleYeastUnlink" @create-new="handleCreateNewYeast" />

        <!-- Miscs -->
        <MiscsBlock
          v-if="recipe.miscs && recipe.miscs.length > 0" :miscs="recipe.miscs"
          :show-linking-controls="isEditMode" :linked-items="linkedMiscs" @link="handleMiscLink"
          @unlink="handleMiscUnlink" @create-new="handleCreateNewMisc" />
      </div>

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
        <WaterBlock v-if="recipe.water_profiles" :water="recipe.water_profiles" />
        <MashBlock v-if="recipe.mash_profile" :mash="recipe.mash_profile" />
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
