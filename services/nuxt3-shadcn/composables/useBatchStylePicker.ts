/**
 * The beer style a batch is compared against (#20), and the shared state of
 * the style picker.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * What lives here is what more than one piece reads: the scored style list,
 * the guideline sources and which of them are switched on, the selected style
 * (the comparison card shows it; the picker highlights it) and the style guide
 * ranges derived from it. The picker's own state -- search box, hover preview,
 * keyboard highlight -- lives in `StylePickerDialog.vue`.
 *
 * The parent still calls `fetchStyles` from its `onMounted`, as before.
 */
import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { BeerStyle } from '~/types/beer-style'
import { DEFAULT_BEVERAGE_TYPE, beverageTypeOf } from '~/lib/beverageTypes'

export interface GuidelineSource {
  id: number
  name: string
  abbreviation: string
  year: number
  is_active: boolean
}

// BeerStyle is imported from ~/types/beer-style (single source of truth).
// `matchScore` is computed client-side for style suggestions and is not part of
// the backend BeerStyle contract (drift, not a feature) — kept as a local
// augmentation rather than polluting the canonical domain type.
export type ScoredBeerStyle = BeerStyle & { matchScore?: number }

// Subcategories that are fundamentally not beer — cider, mead, wine, sake, etc.
const NON_BEER_SUBCATEGORIES = [
  'Cider Styles', 'Mead Styles', 'Fruit Wine Styles', 'Perry Styles',
  'Sake Styles', 'Kombucha', 'Specialty Cider',
]

/**
 * The fields of the batch the picker reads (#239). `recipe.style_id` is what
 * the server sends (`BatchRecipeRef`). `recipe.style` is a legacy shape, a
 * name or a `{ id }` object, that the server no longer sends; it is still
 * read as a fallback, exactly as before.
 */
export interface StylePickerBatch {
  recipe?: {
    style_id?: number | string | null
    style?: unknown
  } | null
}

/** `recipe.style`'s id when it is the legacy `{ id }` object. */
const legacyStyleId = (style: unknown): unknown =>
  typeof style === 'object' && style !== null && 'id' in style ? style.id : undefined

/** The recipe figures a style is scored against. */
export interface RecipeStats {
  abv: number
  ibu: number
  og: number
  fg: number
  color: number
}

export function useBatchStylePicker(
  batch: Ref<StylePickerBatch>,
  recipeStats: ComputedRef<RecipeStats>,
  onConfirm: (payload: { style_id: number }) => void,
  buildUrl: (path: string) => string,
  /** The batch's `beverage_type`; none is a beer. */
  beverageType: () => string | null | undefined = () => undefined
) {
  // A beer is offered every style and scored as it always was. Another drink
  // is offered its own styles only (`GET /beer-styles?beverage_type=`), and
  // the "this is a beer, not a cider style" gate below does not apply to it.
  const otherDrink = () => {
    const type = beverageTypeOf(beverageType())
    return type === DEFAULT_BEVERAGE_TYPE ? null : type
  }

  // Style selection state
  const styleDialogOpen = ref(false)

  const allStyles         = ref<ScoredBeerStyle[]>([])
  const guidelineSources  = ref<GuidelineSource[]>([])
  const activeSourceIds   = ref<Set<number>>(new Set())
  const loadingStyles = ref(false)
  const selectedStyle = ref<ScoredBeerStyle | null>(null)

  // Style guidelines - dynamically computed from selected style
  const styleGuide = computed(() => {
    if (selectedStyle.value) {
      return {
        abv: {
          min: selectedStyle.value.abv_min || 4.0,
          max: selectedStyle.value.abv_max || 8.0
        },
        ibu: {
          min: selectedStyle.value.ibu_min || 20,
          max: selectedStyle.value.ibu_max || 60
        },
        og: {
          min: selectedStyle.value.og_min || 1.040,
          max: selectedStyle.value.og_max || 1.070
        },
        fg: {
          min: selectedStyle.value.fg_min || 1.008,
          max: selectedStyle.value.fg_max || 1.016
        },
        color: {
          min: selectedStyle.value.color_min_ebc || 6,
          max: selectedStyle.value.color_max_ebc || 20
        },
      }
    }
    // Default fallback (American IPA)
    return {
      abv: { min: 5.5, max: 7.5 },
      ibu: { min: 40, max: 70 },
      og: { min: 1.056, max: 1.070 },
      fg: { min: 1.008, max: 1.014 },
      color: { min: 6, max: 14 },
    }
  })

  // Style selection functions
  async function fetchStyles() {
    loadingStyles.value = true
    try {
      // Load guideline sources first so we can initialise active set
      const srcResp = await fetch(buildUrl('/style-guideline-sources'))
      if (srcResp.ok) {
        guidelineSources.value = await srcResp.json()
        // Restore saved selection from localStorage, default = all active sources
        const savedKey = 'styleSourceFilter'
        const saved = localStorage.getItem(savedKey)
        if (saved) {
          try { activeSourceIds.value = new Set(JSON.parse(saved)) } catch {}
        }
        if (activeSourceIds.value.size === 0) {
          activeSourceIds.value = new Set(
            guidelineSources.value.filter(s => s.is_active).map(s => s.id)
          )
        }
      }

      const drink = otherDrink()
      const response = await fetch(
        buildUrl(`/beer-styles?limit=1000${drink ? `&beverage_type=${drink}` : ''}`)
      )
      if (response.ok) {
        const styles = await response.json()
        allStyles.value = styles.map((s: BeerStyle) => ({
          ...s,
          matchScore: calculateMatchScore(s)
        }))
        // Sort by match score
        allStyles.value.sort((a, b) => (b.matchScore || 0) - (a.matchScore || 0))

        // Prefer an explicitly chosen/stored style_id (persists across refresh).
        const storedStyleIdRaw =
          batch.value.recipe?.style_id ?? legacyStyleId(batch.value.recipe?.style) ?? null
        const storedStyleId =
          storedStyleIdRaw == null ? null : Number(storedStyleIdRaw)
        if (storedStyleId != null && Number.isFinite(storedStyleId)) {
          selectedStyle.value =
            allStyles.value.find((s) => s.id === storedStyleId) || null
        }

        // Fallback: try to match by style name if present (legacy).
        if (!selectedStyle.value && batch.value.recipe?.style) {
          const recipeStyle = String(batch.value.recipe.style).toLowerCase()
          const matchingStyle = allStyles.value.find(
            (s) =>
              s.name.toLowerCase().includes(recipeStyle) ||
              recipeStyle.includes(s.name.toLowerCase())
          )
          if (matchingStyle) {
            selectedStyle.value = matchingStyle
          }
        }

        // Final fallback: select top match by score.
        if (!selectedStyle.value && allStyles.value.length > 0) {
          selectedStyle.value = allStyles.value[0]
        }
      }
    } catch (error) {
      console.error('Failed to fetch styles:', error)
    } finally {
      loadingStyles.value = false
    }
  }

  function calculateMatchScore(style: BeerStyle): number {
    const legacyStyle = batch.value.recipe?.style
    // A legacy style name. Anything else used to throw here (no `toLowerCase`),
    // which the caller's catch swallowed; the server sends neither (#239).
    const recipeStyleName = typeof legacyStyle === 'string' ? legacyStyle.toLowerCase() : ''
    const styleNameLower  = style.name?.toLowerCase() || ''
    const { abv, ibu, og } = recipeStats.value

    // ── Category gate: non-beer styles can never match a beer recipe ──────────
    // A recipe is "beer" when it has meaningful bitterness (hops) or grain gravity.
    const recipeLooksLikeBeer = ibu > 5 || og > 1.010
    const styleIsNonBeer = NON_BEER_SUBCATEGORIES.some(
      nb => (style.subcategory ?? '').toLowerCase().includes(nb.toLowerCase())
    )
    if (!otherDrink() && recipeLooksLikeBeer && styleIsNonBeer) return 2

    // ── Name bonus (max +15, applied after base score) ────────────────────────
    let nameBonus = 0
    if (recipeStyleName && styleNameLower) {
      if (styleNameLower.includes(recipeStyleName) || recipeStyleName.includes(styleNameLower)) {
        nameBonus = 15
      } else {
        const rWords = recipeStyleName.split(/[\s-]+/).filter(w => w.length > 3)
        const sWords = styleNameLower.split(/[\s-]+/).filter(w => w.length > 3)
        const hits   = rWords.filter(w => sWords.some(sw => sw.includes(w) || w.includes(sw)))
        nameBonus = Math.min(10, hits.length * 5)
      }
    }

    // ── Helper: score a single numeric parameter ──────────────────────────────
    // Returns 80-100 when in range, 0-60 when outside, 0 when style data missing
    function scoreParam(
      value: number,
      min: number | null | undefined,
      max: number | null | undefined,
      outPenalty: number,   // multiplier for out-of-range deviation
      rangeFloor = 0,       // minimum half-range to avoid division by zero
    ): number {
      if (min == null || max == null) return 0  // missing style data → no match
      if (value >= min && value <= max) {
        const mid  = (min + max) / 2
        const half = Math.max((max - min) / 2, rangeFloor)
        return 100 - (Math.abs(value - mid) / half) * 20   // 80 – 100
      }
      const edge = value < min ? min : max
      return Math.max(0, 60 - Math.abs(value - edge) * outPenalty)
    }

    let score   = 0
    let factors = 0

    // ABV — always present in any recipe
    factors++
    score += scoreParam(abv, style.abv_min, style.abv_max, 15)

    // IBU — only count when recipe actually has bitterness (>5 IBU)
    if (ibu > 5) {
      factors++
      score += scoreParam(ibu, style.ibu_min, style.ibu_max, 2, 5)
    }

    // OG — only count when recipe has real fermentables (OG > 1.001)
    if (og > 1.001) {
      factors++
      score += scoreParam(og, style.og_min, style.og_max, 500, 0.005)
    }

    if (factors === 0) return 5

    const baseScore = score / factors
    return Math.min(100, baseScore + nameBonus)
  }

  // Recalculate scores when recipe stats change
  watch(recipeStats, () => {
    allStyles.value = allStyles.value.map(s => ({
      ...s,
      matchScore: calculateMatchScore(s)
    }))
    allStyles.value.sort((a, b) => (b.matchScore || 0) - (a.matchScore || 0))
  }, { deep: true })

  function openStyleSelector() {
    styleDialogOpen.value = true
  }

  function selectStyle(style: BeerStyle) {
    selectedStyle.value = style
  }

  function confirmStyleSelection() {
    styleDialogOpen.value = false
    // Emit event to update batch with selected style
    if (selectedStyle.value) {
      onConfirm({ style_id: selectedStyle.value.id })
    }
  }

  function toggleSource(id: number) {
    const next = new Set(activeSourceIds.value)
    if (next.has(id)) {
      next.delete(id)
    } else {
      next.add(id)
    }
    activeSourceIds.value = next
    try { localStorage.setItem('styleSourceFilter', JSON.stringify([...next])) } catch {}
  }

  return {
    styleDialogOpen,
    allStyles,
    guidelineSources,
    activeSourceIds,
    loadingStyles,
    selectedStyle,
    styleGuide,
    fetchStyles,
    openStyleSelector,
    selectStyle,
    confirmStyleSelection,
    toggleSource,
  }
}
