/**
 * Small helpers of the shared recipes pages (docs/shared-recipes.md).
 * Nothing here touches Vue or the network.
 */
import type { WaterProfile } from '@/types/recipe'
import type { SharedMash, SharedWater } from '@/types/sharedRecipe'
import { tx } from '@/lib/translate'

const LICENCES: Record<string, { label: string; url: string }> = {
  'CC-BY-4.0': { label: 'CC BY 4.0', url: 'https://creativecommons.org/licenses/by/4.0/' },
}

/** A licence as it is written, with the page that explains it if known. */
export function sharedLicence(id: string | null | undefined): { label: string; url: string | null } | null {
  if (!id) return null
  return LICENCES[id] ?? { label: id, url: null }
}

/**
 * An address that came with a recipe, or null when it is not a web page. The
 * server checks it as well; a `javascript:` link must never reach an `href`.
 */
export function webAddress(url: string | null | undefined): string | null {
  return url && /^https:\/\//i.test(url) ? url : null
}

/** What `MashBlock` draws. */
export interface MashSteps {
  name?: string
  steps: Array<{ name?: string; type?: string; step_temp?: number; step_time?: number }>
}

/** A shared recipe's mash, as `MashBlock` draws one. */
export function sharedMashProfile(mash: SharedMash | null | undefined): MashSteps | null {
  if (!mash?.steps?.length) return null
  return {
    name: mash.name || undefined,
    steps: mash.steps.map((step) => ({
      name: step.name,
      type: step.type || undefined,
      step_temp: step.temperature_c,
      step_time: step.time_min,
    })),
  }
}

/** A shared recipe's water, as `WaterBlock` draws it: a list of profiles. */
export function sharedWaterProfiles(water: SharedWater | null | undefined): WaterProfile[] {
  if (!water || !Object.values(water).some((value) => typeof value === 'number')) return []
  const ppm = (value: number | null | undefined) => value ?? undefined
  return [
    {
      name: 'Suggested water',
      calcium: ppm(water.calcium_ppm),
      magnesium: ppm(water.magnesium_ppm),
      sodium: ppm(water.sodium_ppm),
      chloride: ppm(water.chloride_ppm),
      sulfate: ppm(water.sulfate_ppm),
      bicarbonate: ppm(water.bicarbonate_ppm),
    },
  ]
}

/** The longest note the collection takes (`NOTE_MAX` in its `ratings.py`). */
export const RATING_NOTE_MAX = 500

/**
 * What the collection refuses in a note, said before the form is opened, or
 * null when the note is fine.
 */
export function ratingNoteProblem(note: string): string | null {
  const text = note.trim()
  if (text.length > RATING_NOTE_MAX) return tx('Make it shorter: at most {0} characters.', [RATING_NOTE_MAX])
  if (/[<>]/.test(text)) return tx('Leave out < and >.')
  if (/:\/\/|www\.|\]\(/i.test(text)) return tx('Leave the links out.')
  if (/^### /m.test(text)) return tx('Do not start a line with ###.')
  return null
}

/**
 * The collection's rating form on GitHub, filled in; null for a collection
 * whose address does not say which repository it comes from. `url` is the
 * recipe's own page, `https://<owner>.github.io/<repository>/#<slug>`, which
 * a copy keeps in `shared_source`.
 */
export function ratingFormUrl(
  url: string | null | undefined,
  answers: { name?: string | null; score: number; note?: string }
): string | null {
  const page = /^https:\/\/([a-z0-9][a-z0-9-]{0,38})\.github\.io\/([A-Za-z0-9._-]{1,100})\/#([a-z0-9]+(?:-[a-z0-9]+)*)$/.exec(
    url ?? ''
  )
  if (!page) return null
  const [, owner, repository, slug] = page
  const fields: Record<string, string> = {
    template: 'rate-recipe.yml',
    title: `Rating: ${answers.name || slug}`,
    recipe: slug!,
    score: String(answers.score),
  }
  const note = answers.note?.trim()
  if (note) fields.note = note
  const query = Object.entries(fields).map(([key, value]) => `${key}=${encodeURIComponent(value)}`)
  return `https://github.com/${owner}/${repository}/issues/new?${query.join('&')}`
}
