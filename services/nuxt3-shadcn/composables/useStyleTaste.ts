/**
 * "Find by taste" on the Styles page: where the reader is on the way from a
 * main taste to a finer one, and what is there.
 *
 * The way is in the address (`?view=taste&taste=hoppy&kind=dry`), and every
 * step is a link, so Back goes one step back, a step can be shared, and the
 * keyboard works without any code. A word in the address that is no taste
 * counts as not chosen.
 */
import { computed } from 'vue'
import { chartGroups, uniqueStyles, type StyleRecipe } from '@/composables/styleChart'
import { TASTES, styleHasTaste, type Taste, type TasteChoice } from '@/lib/styleFamilies'
import type { BeerStyle } from '@/types/beer-style'

export const TASTE_VIEW = 'taste'

/** The link to a step of the way; without a taste, to its start. */
export const tasteLink = (taste?: string, kind?: string) => ({
  path: '/beer-styles',
  query: { view: TASTE_VIEW, ...(taste ? { taste } : {}), ...(kind ? { kind } : {}) },
})

export function useStyleTaste(styles: () => readonly BeerStyle[], recipes: () => readonly StyleRecipe[]) {
  const route = useRoute()

  /** Each style once: here the question is what to brew, not whose guideline. */
  const known = computed(() => uniqueStyles(styles()))
  const byChoice = computed(
    () => new Map(TASTES.flatMap((taste) => taste.choices).map((choice) => [choice, known.value.filter((style) => styleHasTaste(style, choice))]))
  )
  const having = (choice: TasteChoice) => byChoice.value.get(choice) ?? []

  /** The tastes and finer choices that lead somewhere with the styles this install has. */
  const tastes = computed<Taste[]>(() =>
    TASTES.map((taste) => ({ ...taste, choices: taste.choices.filter((choice) => having(choice).length > 0) })).filter((taste) => taste.choices.length > 0)
  )

  const taste = computed(() => tastes.value.find((each) => each.key === route.query.taste) ?? null)
  const choice = computed(() => taste.value?.choices.find((each) => each.key === route.query.kind) ?? null)
  const count = (of: TasteChoice) => having(of).length

  /** The styles found, by family, with the recipes of each. */
  const groups = computed(() => (choice.value ? chartGroups(having(choice.value), recipes()) : []))

  return { tastes, taste, choice, count, groups }
}
