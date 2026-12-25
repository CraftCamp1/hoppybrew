<template>
  <div>
    <!-- Header -->
    <header>
      <div>
        <h1 class="text-2xl font-semibold">Create a New Recipe</h1>
      </div>
    </header>

    <!-- Main section -->
    <main>
      <div v-if="isLoading">
        <Loading :title="isLoadingTitle" />
      </div>
      <div v-if="!isLoading">
        <form @submit.prevent="saveRecipe">
          <!--
            What is being made comes first: it decides which boxes the form
            has (a cider has no brewing method, no boil and no efficiency) and
            it cannot be changed once the recipe exists. Beer is preselected,
            so a brewer who only makes beer fills the form in as before.
          -->
          <fieldset
            v-if="beverageChoices.length > 1"
            class="mb-4 border-2 p-4"
            data-testid="beverage-type-choice"
          >
            <legend class="px-1 text-sm font-medium">What are you making?</legend>
            <!-- Buttons rather than radio inputs: each is a 44px target. -->
            <div class="flex flex-wrap gap-3" role="radiogroup" aria-label="What are you making?">
              <button
                v-for="choice in beverageChoices"
                :key="choice.key"
                type="button"
                role="radio"
                :aria-checked="beverageType === choice.key"
                class="flex min-h-11 items-center gap-2 rounded-lg border-2 px-4 text-base"
                :class="beverageType === choice.key ? 'border-primary bg-primary/10 font-medium' : 'border-input'"
                :data-testid="`beverage-type-${choice.key}`"
                @click="beverageType = choice.key"
              >
                <Icon :name="choice.icon" class="h-5 w-5" aria-hidden="true" />
                {{ choice.label }}
              </button>
            </div>
            <p class="mt-2 text-sm text-muted-foreground">
              It cannot be changed after the recipe is saved.
            </p>
          </fieldset>

          <!-- One column on a phone, three from md up (#371, epic #180) -->
          <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div class="border-2 p-4 space-y-3">
              <div>
                <label for="name" :class="LABEL_CLASS">Recipe Name</label>
                <input
                  id="name"
                  v-model="recipe.name"
                  type="text"
                  required
                  placeholder="Recipe Name"
                  aria-label="Recipe Name"
                  :class="INPUT_CLASS"
                />
              </div>
              <!--
                Type: the same four values as the edit card and the list
                filter (RECIPE_DETAIL_TYPES). It was a free-text box, so a
                typed "all-grain" never matched the list's filter.
              -->
              <div v-if="beverage.hasMethod">
                <label for="type" :class="LABEL_CLASS">Recipe Type</label>
                <select
                  id="type"
                  v-model="recipe.type"
                  required
                  aria-label="Recipe Type"
                  :class="INPUT_CLASS"
                >
                  <option v-for="t in RECIPE_DETAIL_TYPES" :key="t" :value="t">{{ t }}</option>
                </select>
              </div>
              <!--
                Style: a picker over the real styles, writing `style_id`
                (#371).

                It was a free-text box bound to `recipe.style`, and nothing on
                the backend has ever accepted a key called `style` -- a recipe
                is linked to a style by `style_id`, and `style` is the
                relationship resolved from it. So a typed style name was
                accepted by the form, sent, and dropped without a word.
              -->
              <div>
                <label for="style_id" :class="LABEL_CLASS">Style</label>
                <RecipeStylePicker
                  id="style_id"
                  v-model="styleId"
                  :beverage-type="beverageType"
                  :select-class="INPUT_CLASS"
                />
              </div>
            </div>

            <div class="border-2 p-4 space-y-3">
              <!-- Each number box shows its unit inside it. -->
              <div v-for="box in sizeBoxes" :key="box.id">
                <label :for="box.id" :class="LABEL_CLASS">{{ box.label }}</label>
                <div class="relative">
                  <input
                    :id="box.id"
                    v-model="recipe[box.id]"
                    type="number"
                    :step="box.step"
                    min="0"
                    :required="box.required"
                    :placeholder="box.required ? box.label : 'Optional'"
                    :aria-label="`${box.label} in ${box.unitName}`"
                    :class="[INPUT_CLASS, 'pr-14']"
                  />
                  <span
                    class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground"
                    aria-hidden="true"
                    :data-testid="`unit-${box.id}`"
                  >{{ box.unit }}</span>
                </div>
              </div>
            </div>

            <!--
              OG and FG are estimated from the ingredients (est_og, est_fg,
              est_abv) since 2.1.0, and so are the IBU and the colour, so the
              ABV, IBU and EBC boxes are gone: a figure typed here before
              there was a single malt was stored as the recipe's own and
              outranked every estimate after it. A typed OG or FG still takes
              precedence over the estimate, as on the edit card, so the two
              stay as optional targets; left blank, the estimate is shown.
            -->
            <div class="border-2 p-4 space-y-3">
              <div v-for="box in GRAVITY_BOXES" :key="box.id">
                <label :for="box.id" :class="LABEL_CLASS">{{ box.label }}</label>
                <input
                  :id="box.id"
                  v-model="recipe[box.id]"
                  type="number"
                  step="0.001"
                  inputmode="decimal"
                  placeholder="Optional"
                  :aria-label="box.label"
                  aria-describedby="gravity-hint"
                  :class="INPUT_CLASS"
                />
              </div>
              <p id="gravity-hint" class="text-sm text-muted-foreground">
                Leave blank to estimate from the ingredients.
              </p>
            </div>
          </div>

          <!--
            Mash, Fermentation and Water used to have a free-text box each,
            here and in the block below. All three are gone (#371).

            Nothing links a recipe to a mash or a fermentation profile in this
            schema: `MashProfiles` and `FermentationProfiles` have no recipe
            foreign key, and the only such columns anywhere are
            `batches.mash_profile_id` and `batches.fermentation_profile_id` --
            so these are chosen per batch, on the batch planning card, not per
            recipe. `WaterProfiles` does carry a `recipe_id`, but as the
            reverse side of "a recipe owns water-profile rows" (what the
            BeerXML import populates), not as a field a picker could write;
            `POST /recipes` has no key for one.

            Wiring them would have meant a new column or a new write path,
            which this task rules out. A box that accepts input and throws it
            away is worse than no box, so they are removed until there is
            something real behind them.
          -->
          <!--
            Ingredients are added on the recipe page, which this form opens
            once the recipe is saved. Four boxes used to sit here, one per
            ingredient kind, bound to arrays that started empty: a `v-for` over
            nothing, so they rendered as empty frames that looked like fields
            and took no input (found in a fresh-install test). The recipe page
            has the real editor, with amounts, units and the library.
          -->
          <p class="mt-4 text-sm text-muted-foreground" data-testid="new-recipe-ingredients-note">
            {{ ingredientsNote }}
          </p>

          <div class="grid grid-cols-1 gap-4 mt-4">
            <div class="border-2 p-4">
              <div>
                <label for="notes" :class="LABEL_CLASS">Notes</label>
                <textarea
                  id="notes"
                  v-model="recipe.notes"
                  placeholder="Optional"
                  aria-label="Notes"
                  :class="INPUT_CLASS"
                  rows="4"
                ></textarea>
              </div>
            </div>
          </div>
        </form>
      </div>
    </main>

    <!-- Validation / save-failure message -->
    <div v-if="validationError" class="mt-4 text-destructive" role="alert">
      {{ validationError }}
    </div>

    <!-- Footer. Stacked and full-width on a phone, where two side-by-side
         buttons are the easiest thing in the app to mis-tap (#303). -->
    <footer class="flex flex-col sm:flex-row sm:justify-end gap-3 mt-8">
      <Button :disabled="isLoading" class="min-h-11 w-full sm:w-auto" @click="saveRecipe">
        {{ isLoading ? 'Saving...' : 'Save Recipe' }}
      </Button>
      <Button
        :disabled="isLoading"
        variant="outline"
        class="min-h-11 w-full sm:w-auto"
        @click="cancel"
      >
        Cancel
      </Button>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from '@/composables/useApi'
import RecipeStylePicker from '@/components/recipe/StylePicker.vue'
import { RECIPE_DETAIL_TYPES } from '@/composables/recipeDetail'
import {
  DEFAULT_BEVERAGE_TYPE,
  beverageHasFigure,
  beverageTypeDefinition,
  creatableBeverageTypes,
  type BeverageType,
} from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

// useApi goes through fetch, which plugins/auth.client.ts wraps to attach the
// bearer token. This page used axios (XHR) and so saved nothing while signed
// in -- 401, no message (GitHub #365). It also had to stop being Options API:
// useApi/useApiConfig are composables and must run in setup context, not at
// module scope.
const api = useApi()
const router = useRouter()

// One class for every field on the form. `text-base` is not cosmetic: iOS
// Safari zooms the whole page in when a focused input's font is under 16px,
// and `min-h-11` is the 44px touch target the rest of the app is moving to
// (#303). `p-3` over the old `p-2` for the same reason.
const INPUT_CLASS = 'border-2 border-input rounded-lg p-3 w-full min-h-11 text-base'
const LABEL_CLASS = 'block text-sm font-medium mb-1'

// A number box binds a number once something is typed in it, and '' while it
// is empty.
type NumberBox = number | string

interface NewRecipeForm {
  name: string
  type: string
  batch_size: NumberBox
  boil_size: NumberBox
  boil_time: NumberBox
  efficiency: NumberBox
  og: NumberBox
  fg: NumberBox
  notes: string
}

type NumberBoxKey = 'batch_size' | 'boil_size' | 'boil_time' | 'efficiency' | 'og' | 'fg'

// The size and time boxes, each with the unit it is in (shown in the box).
const SIZE_BOXES: Array<{
  id: NumberBoxKey
  label: string
  unit: string
  unitName: string
  step: string
  required: boolean
}> = [
  { id: 'batch_size', label: tx('Batch Size'), unit: 'L', unitName: 'litres', step: '0.1', required: true },
  { id: 'boil_size', label: tx('Boil Size'), unit: 'L', unitName: 'litres', step: '0.1', required: false },
  { id: 'boil_time', label: tx('Boil Time'), unit: 'min', unitName: 'minutes', step: '1', required: true },
  { id: 'efficiency', label: tx('Efficiency'), unit: '%', unitName: 'percent', step: '1', required: false },
]

// What is being made (lib/beverageTypes.ts). The choices are the types the
// app can create a recipe for; beer, the default, is preselected.
const beverageChoices = creatableBeverageTypes()
const beverageType = ref<BeverageType>(DEFAULT_BEVERAGE_TYPE)
const beverage = computed(() => beverageTypeDefinition(beverageType.value))

// The boxes that only a brewed drink has: a must is not boiled, and no
// efficiency enters its gravity (the juice's own gravity does).
const BREWED_ONLY_BOXES: readonly NumberBoxKey[] = ['boil_size', 'boil_time', 'efficiency']
const isBrewed = computed(() => beverageHasFigure(beverageType.value, 'efficiency'))
const sizeBoxes = computed(() =>
  isBrewed.value ? SIZE_BOXES : SIZE_BOXES.filter((box) => !BREWED_ONLY_BOXES.includes(box.id))
)

const ingredientsNote = computed(() =>
  beverage.value.ingredients.must
    ? tx("You add the juice, sugars, additives and yeast on the recipe's page after saving it.")
    : tx("You add the fermentables, hops, yeast and other ingredients on the recipe's page after saving it.")
)

// The optional target gravities; blank means "estimate it".
const GRAVITY_BOXES: Array<{ id: NumberBoxKey; label: string }> = [
  { id: 'og', label: tx('Target OG') },
  { id: 'fg', label: tx('Target FG') },
]

// Only the fields this form really collects. It used to declare all 40-odd keys of
// `RecipeBase` with 0 or '' in each -- and the template bound four more
// (`style`, `mash`, `fermentation`, `water`) that the backend has never
// accepted, which is GitHub #371.
//
// **Every box starts empty, and an empty box is sent as no key at all**
// (#414). The old version declared the 40-odd keys with `0` in every number
// and `''` in every string, and posted the lot. Fifteen of those numbers had
// no box on this form and existed only to be posted as 0; `carbonation_date`
// was posted to a column that does not exist. Each of those columns is
// nullable, so an untouched field was stored as a measured 0 and the recipe
// page read it back as FG 0.000, 0 EBC, ABV 0.0%.
//
// Since release 13 that was not merely untrue, it was fatal: `og`, `fg`,
// `est_og` and `est_fg` carry the `Gravity` input bound (`ge=0.9`, #317), so a
// 0 in any of them is a 422 -- and `est_og`/`est_fg` have no box here, so no
// way of filling this form in could save. An omitted key is already the right
// thing on the server: `RecipeBase` declares all of these `Optional[...] =
// None`, and `create_recipe` writes NULL for what it was not given.
//
// Empty strings rather than `0`, so the boxes are also blank on screen -- a
// `0` sitting in the Batch Size box made typing one select-and-replace first.
//
// The type is the one exception: it is a select of four values now, and
// starts on the first, as the edit card does.
const recipe = ref<NewRecipeForm>({
  name: '',
  type: 'All Grain',
  batch_size: '',
  boil_size: '',
  boil_time: '',
  efficiency: '',
  og: '',
  fg: '',
  notes: '',
})

// Which keys are numbers on `RecipeBase`, so a filled box is sent as one
// rather than as the string an `<input type="number">` binds. `boil_time` is
// the only integer column of the set (`NonNegativeInt`).
const NUMERIC_FIELDS = [
  'batch_size',
  'boil_size',
  'boil_time',
  'efficiency',
  'og',
  'fg',
] as const
const INTEGER_FIELDS = ['boil_time'] as const

/**
 * The request body: what was entered, and nothing else.
 *
 * A box left empty contributes no key. A box with something in it is sent --
 * including a typed `0`, which is a brewer saying "measured zero" (0 IBU on a
 * no-hop recipe) rather than "not recorded", and must survive. That is the
 * whole distinction #414 is about, so the emptiness test is on the *string* in
 * the box, never on the number's truthiness.
 *
 * A value that will not parse as a number is passed through as typed. The
 * server's refusal names the box, and coercing here would put a second
 * definition of "valid" in the client -- the rule the conditioning card and
 * the recipe editor both settled on.
 */
function enteredFields(): Record<string, unknown> {
  const payload: Record<string, unknown> = {}

  for (const [key, value] of Object.entries(recipe.value)) {
    if (typeof value === 'string' && value.trim() === '') continue
    // A box the chosen drink does not have is not sent, whatever was typed in
    // it before the choice was changed.
    if (key === 'type' && !beverage.value.hasMethod) continue
    if (!isBrewed.value && (BREWED_ONLY_BOXES as readonly string[]).includes(key)) continue

    if ((NUMERIC_FIELDS as readonly string[]).includes(key)) {
      const parsed = (INTEGER_FIELDS as readonly string[]).includes(key)
        ? Number.parseInt(String(value), 10)
        : Number.parseFloat(String(value))
      payload[key] = Number.isNaN(parsed) ? value : parsed
      continue
    }
    payload[key] = value
  }

  return payload
}

// The style picker's value. A string because that is what `<select>` binds,
// converted on the way out -- `style_id` is an integer FK. Fetching, sorting,
// the label and the "Styles unavailable" fallback all live in
// `components/recipe/StylePicker.vue`, shared with the recipe detail page's
// edit card (#413), so the two cannot drift apart.
const styleId = ref<string>('')

const isLoading = ref(false)
const isLoadingTitle = ref(tx('Loading...'))
const validationError = ref('')

async function saveRecipe() {
  // Basic client-side validation for Playwright expectations
  if (
    !recipe.value.name ||
    (beverage.value.hasMethod && !recipe.value.type) ||
    !recipe.value.batch_size ||
    (isBrewed.value && !recipe.value.boil_time)
  ) {
    validationError.value = tx('Required fields are missing or invalid')
    return
  }
  validationError.value = ''
  isLoading.value = true
  isLoadingTitle.value = tx('Saving...')

  // `style_id` only when one was picked. Left out rather than sent as null so
  // the key means "chosen" and nothing else.
  const payload = enteredFields()
  if (styleId.value) {
    payload.style_id = Number(styleId.value)
  }
  // What it makes, when that is not the default: the server stores beer for a
  // recipe that does not say, so a beer recipe is posted exactly as before.
  if (beverageType.value !== DEFAULT_BEVERAGE_TYPE) {
    payload.beverage_type = beverageType.value
  }
  // A recipe being created really is its first version. That is a known fact
  // rather than an unfilled box, so it is stated -- unlike the `version: 0`
  // this form used to post, which claimed a version number nobody has.
  payload.version = 1

  // Awaited, so the loading state ends when the request really ends -- it used
  // to be cleared synchronously right after firing the POST (GitHub #323).
  //
  // The message lands twice on purpose: in this page's own message area, and in
  // useApi's toast. On an expired session the auth wrapper redirects to /login
  // straight away, which unmounts this page -- the toast is the only thing that
  // survives to tell the user why they are suddenly looking at a login form.
  const { data, error } = await api.post<{ id?: number }>('/recipes', payload)
  isLoading.value = false

  if (error.value) {
    validationError.value = tx('Could not save this recipe: {0}', [error.value])
    return
  }
  // On to the new recipe, where its ingredients are added. It used to be
  // `router.back()`, which went wherever the form had been opened from -- the
  // Dashboard, in a fresh-install test -- and left the brewer to find the
  // recipe again before it could have a single ingredient. `replace`, so Back
  // from the recipe goes where the form was opened from, not to an empty
  // form. A 2xx without an id (no such answer today) falls back to the list.
  const id = data.value?.id
  await router.replace(id ? `/recipes/${id}` : '/recipes')
}

function cancel() {
  // Cancel the operation
  router.back()
}
</script>
