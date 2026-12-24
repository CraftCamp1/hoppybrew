/**
 * The shared recipes (docs/shared-recipes.md) as the API answers them:
 * `services/backend/api/endpoints/shared_recipes.py`.
 */
import type { Recipe } from '@/types/recipe'

export interface SharedStyle {
  name: string
  code?: string | null
  guide?: string | null
}

/** What the brewers of a recipe gave it, 1 to 5. */
export interface SharedRating {
  average: number
  count: number
}

/** One brewer's note, published after somebody read it. */
export interface SharedRatingNote {
  /** Their GitHub name. */
  by: string
  score: number
  date: string
  note: string
}

export interface SharedRatingDetail extends SharedRating {
  /** How many gave 1, 2, 3, 4 and 5; null when only the average is known. */
  scores?: number[] | null
  notes: SharedRatingNote[]
}

/** One line of the list. */
export interface SharedRecipeSummary {
  slug: string
  name: string
  beverage_type: string
  style?: SharedStyle | null
  author: string
  licence: string
  summary: string
  /** `yes` or `not yet`: whether its author has brewed it. */
  brewed: string
  date_added: string
  tags: string[]
  batch_size_l: number
  og: number
  fg: number
  abv_percent: number
  ibu?: number | null
  colour_ebc?: number | null
  /** Null until somebody has rated it. */
  rating?: SharedRating | null
}

/**
 * `cached`: the collection did not answer, this is the last copy.
 * `unavailable`: nor is there a copy. `off`: switched off on this server.
 */
export type SharedRecipesStatus = 'fresh' | 'cached' | 'unavailable' | 'off'

export interface SharedRecipeList {
  status: SharedRecipesStatus
  message?: string | null
  fetched_at?: string | null
  /** The whole collection, whatever the filters leave of it. */
  total: number
  beverage_types: string[]
  styles: string[]
  /** Enough recipes were rated lately to sort by "Trending". */
  trending?: boolean
  items: SharedRecipeSummary[]
}

/** The recipe a shared one was adapted from. */
export interface SharedRecipeOrigin {
  name: string
  author: string
  licence: string
  url?: string | null
}

export interface SharedMash {
  name?: string | null
  steps?: Array<{ name?: string; type?: string | null; temperature_c?: number; time_min?: number }>
}

export type SharedWater = Partial<
  Record<
    'calcium_ppm' | 'magnesium_ppm' | 'sodium_ppm' | 'chloride_ppm' | 'sulfate_ppm' | 'bicarbonate_ppm',
    number | null
  >
>

/**
 * Where a recipe comes from and what the app's own recipe has no field for.
 * A copied recipe carries it as `shared_source`; of a recipe still in the
 * collection it is the file itself.
 */
export interface SharedRecipeSource {
  slug?: string | null
  name?: string | null
  author?: string | null
  licence?: string | null
  url?: string | null
  copied_on?: string | null
  description?: string | null
  brewed?: string | null
  tags?: string[]
  style?: SharedStyle | null
  based_on?: SharedRecipeOrigin | null
  mash?: SharedMash | null
  water?: SharedWater | null
}

export interface SharedRecipeDetail {
  status: SharedRecipesStatus
  fetched_at: string
  /** The recipe on the collection's own public page. */
  url: string
  og: number
  fg: number
  /** The file, in the shared format. */
  recipe: SharedRecipeSource & { name: string; slug: string; date_added?: string }
  /** The same recipe in the app's own fields, as a copy of it will be. */
  preview: Recipe
  rating?: SharedRatingDetail | null
}

/** The choices of the Share dialog; a key left out gets its starting value. */
export interface ShareChoices {
  author?: string
  description?: string
  include_notes?: boolean
  brewed?: boolean
  confirmed?: boolean
}

/** What sharing would make public. Nothing has been sent when this arrives. */
export interface SharePreview {
  author: string
  description: string
  brewed: boolean
  include_notes: boolean
  has_notes: boolean
  /** Somebody else's name on the recipe: asks "did you write it?" first. */
  written_by?: string | null
  based_on?: SharedRecipeOrigin | null
  problems: string[]
  ready: boolean
  /** The file, word for word. */
  text?: string | null
  file_name?: string | null
  /** The collection's empty form, and the form with the recipe filled in. */
  form_url?: string | null
  submit_url?: string | null
  too_long: boolean
}
