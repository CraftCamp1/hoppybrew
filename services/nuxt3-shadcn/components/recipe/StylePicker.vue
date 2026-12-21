<!--
  The one style picker (#371, #413).

  A recipe is linked to a style by `style_id`; `style` is the relationship the
  backend resolves from it, and no write schema has ever had a key called
  `style`. Two forms had a free-text "Style" box bound to that name, so what
  was typed in them was accepted, sent, and dropped without a word: the
  new-recipe form (#371, fixed in release 12) and the recipe detail page's edit
  card (#413, this one).

  #371 fixed its form with a `<select>` over the real styles. This is that
  select, moved here rather than copied, so the second page cannot drift from
  the first -- the sorting, the "21A - American IPA" label and the behaviour
  when the style list cannot be fetched are defined once.

  The value is a **string**, because that is what `<select>` binds. Callers
  convert on the way out: `style_id` is an integer foreign key, and an empty
  string means "no style chosen", which is left out of the request rather than
  sent as null.

  A failed fetch degrades the picker to a single "Styles unavailable" option
  instead of blocking the form. A recipe without a style is a valid recipe, and
  on the detail page the rest of the card (name, type, notes) still has to save.
-->
<template>
  <select
    :id="id"
    :value="modelValue"
    aria-label="Style"
    :class="selectClass"
    @change="
      $emit('update:modelValue', ($event.target as HTMLSelectElement).value)
    "
  >
    <option value="">
      {{ stylesError ? 'Styles unavailable' : 'No style' }}
    </option>
    <option v-for="style in styles" :key="style.id" :value="String(style.id)">
      {{ styleLabel(style) }}
    </option>
  </select>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
// Imported explicitly rather than relied on as a Nuxt auto-import: the pages
// that mount this in vitest resolve modules through the vitest aliases, where
// `useBeerStyles` is not a global, and a bare call brings the whole page's
// mount down with "useBeerStyles is not defined".
import { useBeerStyles, type BeerStyle } from '@/composables/useBeerStyles'

const props = withDefaults(
  defineProps<{
    /** The selected `style_id` as a string; `''` for no style. */
    modelValue: string
    /** The `id` attribute, so a `<label for="...">` can point at it. */
    id?: string
    /** Classes for the select, so each page keeps its own input styling. */
    selectClass?: string
    /**
     * The recipe's beverage type: only styles of that type are offered (a
     * cider is not an American IPA). Left out, every style is.
     */
    beverageType?: string
  }>(),
  { id: 'style_id', selectClass: '', beverageType: undefined }
)

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const { getStyles } = useBeerStyles()

/** The most `/beer-styles` returns in one answer (its `limit` maximum). */
const STYLE_LIST_LIMIT = 1000

const styles = ref<BeerStyle[]>([])
const stylesError = ref(false)

/** "21A - American IPA" where there is a code, else just the name. */
function styleLabel(style: BeerStyle): string {
  return style.style_code ? `${style.style_code} - ${style.name}` : style.name
}

async function loadStyles() {
  stylesError.value = false
  // The API answers with 100 styles unless asked for more, and a full set of
  // guidelines is several hundred: ask for the most it gives, as the batch
  // planning picker does, or the styles past the first hundred cannot be chosen.
  const { data, error } = await getStyles({
    ...(props.beverageType ? { beverage_type: props.beverageType } : {}),
    limit: STYLE_LIST_LIMIT,
  })
  // `Array.isArray` rather than a truthiness check: a proxy, an error envelope
  // or a paginated object would all be truthy and none of them is a list, and
  // spreading one of those throws inside `onMounted` -- where it takes the
  // whole page down rather than one picker.
  if (error.value || !Array.isArray(data.value)) {
    stylesError.value = true
    return
  }
  styles.value = [...data.value].sort((a, b) =>
    styleLabel(a).localeCompare(styleLabel(b))
  )
}

onMounted(loadStyles)
// The new-recipe form picks the type on the same page as the style: the list
// follows it, and a style of the other type is no longer chosen.
watch(
  () => props.beverageType,
  () => {
    emit('update:modelValue', '')
    loadStyles()
  }
)

// Exposed for the pages' own tests: the label rule is this component's, and a
// page asserting on it should not have to re-implement it.
defineExpose({ styleLabel, styles, stylesError })
</script>
