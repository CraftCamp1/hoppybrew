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
              <div>
                <label for="type" :class="LABEL_CLASS">Recipe Type</label>
                <input
                  id="type"
                  v-model="recipe.type"
                  type="text"
                  required
                  placeholder="Recipe Type"
                  aria-label="Recipe Type"
                  :class="INPUT_CLASS"
                />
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
                  :select-class="INPUT_CLASS"
                />
              </div>
            </div>

            <div class="border-2 p-4 space-y-3">
              <div>
                <label for="batch_size" :class="LABEL_CLASS">Batch Size</label>
                <input
                  id="batch_size"
                  v-model="recipe.batch_size"
                  type="number"
                  required
                  placeholder="Batch Size"
                  aria-label="Batch Size"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="boil_size" :class="LABEL_CLASS">Boil Size</label>
                <input
                  id="boil_size"
                  v-model="recipe.boil_size"
                  type="number"
                  placeholder="Optional"
                  aria-label="Boil Size"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="boil_time" :class="LABEL_CLASS">Boil Time</label>
                <input
                  id="boil_time"
                  v-model="recipe.boil_time"
                  type="number"
                  required
                  placeholder="Boil Time"
                  aria-label="Boil Time"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="efficiency" :class="LABEL_CLASS">Efficiency</label>
                <input
                  id="efficiency"
                  v-model="recipe.efficiency"
                  type="number"
                  placeholder="Optional"
                  aria-label="Efficiency"
                  :class="INPUT_CLASS"
                />
              </div>
            </div>

            <div class="border-2 p-4 space-y-3">
              <div>
                <label for="abv" :class="LABEL_CLASS">ABV</label>
                <input
                  id="abv"
                  v-model="recipe.abv"
                  type="number"
                  placeholder="Optional"
                  aria-label="ABV"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="og" :class="LABEL_CLASS">OG</label>
                <input
                  id="og"
                  v-model="recipe.og"
                  type="number"
                  placeholder="Optional"
                  aria-label="OG"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="fg" :class="LABEL_CLASS">FG</label>
                <input
                  id="fg"
                  v-model="recipe.fg"
                  type="number"
                  placeholder="Optional"
                  aria-label="FG"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="ibu" :class="LABEL_CLASS">IBU</label>
                <input
                  id="ibu"
                  v-model="recipe.ibu"
                  type="number"
                  placeholder="Optional"
                  aria-label="IBU"
                  :class="INPUT_CLASS"
                />
              </div>
              <div>
                <label for="est_color" :class="LABEL_CLASS">EBC</label>
                <input
                  id="est_color"
                  v-model="recipe.est_color"
                  type="number"
                  placeholder="Optional"
                  aria-label="EBC"
                  :class="INPUT_CLASS"
                />
              </div>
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
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4">
            <div class="border-2 p-4">
              <div>
                <label for="fermentables" :class="LABEL_CLASS">Fermentables</label>
                <div
                  v-for="(fermentable, index) in recipe.fermentables"
                  :key="index"
                >
                  <input
                    v-model="fermentable.name"
                    type="text"
                    placeholder="Optional"
                    :class="INPUT_CLASS"
                  />
                </div>
              </div>
            </div>

            <div class="border-2 p-4">
              <div>
                <label for="hops" :class="LABEL_CLASS">Hops</label>
                <div v-for="(hop, index) in recipe.hops" :key="index">
                  <input
                    v-model="hop.name"
                    type="text"
                    placeholder="Optional"
                    :class="INPUT_CLASS"
                  />
                </div>
              </div>
            </div>

            <div class="border-2 p-4">
              <div>
                <label for="miscs" :class="LABEL_CLASS">Miscs</label>
                <div v-for="(misc, index) in recipe.miscs" :key="index">
                  <input
                    v-model="misc.name"
                    type="text"
                    placeholder="Optional"
                    :class="INPUT_CLASS"
                  />
                </div>
              </div>
            </div>

            <div class="border-2 p-4">
              <div>
                <label for="yeasts" :class="LABEL_CLASS">Yeasts</label>
                <div v-for="(yeast, index) in recipe.yeasts" :key="index">
                  <input
                    v-model="yeast.name"
                    type="text"
                    placeholder="Optional"
                    :class="INPUT_CLASS"
                  />
                </div>
              </div>
            </div>
          </div>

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
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from '@/composables/useApi'
import RecipeStylePicker from '@/components/recipe/StylePicker.vue'
import { ebcToSrm } from '@/lib/colour'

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
const INPUT_CLASS = 'border-2 border-gray-300 rounded-lg p-3 w-full min-h-11 text-base'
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
  abv: NumberBox
  og: NumberBox
  fg: NumberBox
  ibu: NumberBox
  est_color: NumberBox
  notes: string
  hops: { name?: string }[]
  fermentables: { name?: string }[]
  miscs: { name?: string }[]
  yeasts: { name?: string }[]
}

// Only the fields this form really collects, plus the ingredient arrays the
// ingredient boxes below bind into. It used to declare all 40-odd keys of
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
const recipe = ref<NewRecipeForm>({
  name: '',
  type: '',
  batch_size: '',
  boil_size: '',
  boil_time: '',
  efficiency: '',
  abv: '',
  og: '',
  fg: '',
  ibu: '',
  est_color: '',
  notes: '',
  hops: [],
  fermentables: [],
  miscs: [],
  yeasts: [],
})

// Which keys are numbers on `RecipeBase`, so a filled box is sent as one
// rather than as the string an `<input type="number">` binds. `boil_time` is
// the only integer column of the set (`NonNegativeInt`).
const NUMERIC_FIELDS = [
  'batch_size',
  'boil_size',
  'boil_time',
  'efficiency',
  'abv',
  'og',
  'fg',
  'ibu',
  'est_color',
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
    if (Array.isArray(value)) {
      // Omitted when empty: `RecipeBase` defaults these to an empty list, so
      // `[]` and "absent" mean the same thing to the server.
      if (value.length) payload[key] = value
      continue
    }
    if (typeof value === 'string' && value.trim() === '') continue

    if ((NUMERIC_FIELDS as readonly string[]).includes(key)) {
      const parsed = (INTEGER_FIELDS as readonly string[]).includes(key)
        ? Number.parseInt(String(value), 10)
        : Number.parseFloat(String(value))
      payload[key] = Number.isNaN(parsed) ? value : parsed
      // The colour box is labelled EBC; `est_color` is stored in SRM, like
      // every imported recipe's (#427).
      if (key === 'est_color' && !Number.isNaN(parsed)) payload[key] = ebcToSrm(parsed)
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
const isLoadingTitle = ref('Loading...')
const validationError = ref('')

async function saveRecipe() {
  // Basic client-side validation for Playwright expectations
  if (
    !recipe.value.name ||
    !recipe.value.type ||
    !recipe.value.batch_size ||
    !recipe.value.boil_time
  ) {
    validationError.value = 'Required fields are missing or invalid'
    return
  }
  validationError.value = ''
  isLoading.value = true
  isLoadingTitle.value = 'Saving...'

  // `style_id` only when one was picked. Left out rather than sent as null so
  // the key means "chosen" and nothing else.
  const payload = enteredFields()
  if (styleId.value) {
    payload.style_id = Number(styleId.value)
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
  const { error } = await api.post('/recipes', payload)
  isLoading.value = false

  if (error.value) {
    validationError.value = `Could not save this recipe: ${error.value}`
    return
  }
  // Redirect to the previous page or perform any other action after saving
  router.back()
}

function cancel() {
  // Cancel the operation
  router.back()
}
</script>
