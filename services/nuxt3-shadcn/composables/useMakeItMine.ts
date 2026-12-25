/**
 * "Make it mine" (docs/make-it-mine.md): the plan of one recipe, what the
 * brewer chose, and what follows from it. The page
 * (`pages/recipes/[id]/make-it-mine.vue`) only draws this.
 *
 * Amounts, shops and the list of things to buy are worked out here in the
 * browser (`lib/makeItMine/`), so every change shows at once. The gravity, the
 * bitterness and the colour come from the server, which uses the code that
 * will store them.
 */
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { requestApiJson } from '@/composables/useApi'
import { useHomeCountry } from '@/composables/useHomeCountry'
import { fromShelf, onShelf, optionOf } from '@/lib/makeItMine/amounts'
import { leftOut, waysToBuy, type BuyingKey } from '@/lib/makeItMine/shops'
import { draftOf, resolve, saveBody, shoppingOf } from '@/lib/makeItMine/version'
import type { Choices, Figures, MakeItMinePlan, NeedChoice, PlanNeed } from '@/lib/makeItMine/types'
import { errorMessage } from '@/lib/errors'
import type { Recipe } from '@/types/recipe'
import { tx } from '@/lib/translate'

const JSON_HEADERS = { Accept: 'application/json', 'Content-Type': 'application/json' }
/** Long enough to type "25", short enough to feel immediate. */
const FIGURES_WAIT_MS = 300
export const MOST_LITRES = 10000

export function useMakeItMine(recipeId: string) {
  const { buildUrl } = useApiConfig()
  const { home, loadHome } = useHomeCountry()

  const plan = shallowRef<MakeItMinePlan | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const choices = reactive<Choices>({ litres: 0, needs: {}, shops: [], packs: {} })
  const wayKey = ref<BuyingKey>('like')

  async function load() {
    loading.value = true
    error.value = null
    try {
      const [found] = await Promise.all([requestApiJson<MakeItMinePlan>(buildUrl(`/recipes/${recipeId}/make-it-mine`)), loadHome()])
      Object.assign(choices, {
        litres: Number(found.recipe.batch_size),
        needs: {},
        packs: {},
        shops: found.shops.filter((shop) => !leftOut(found, shop, home.value)).map((shop) => shop.id),
      })
      plan.value = found
    } catch (e) {
      error.value = errorMessage(e, tx('The recipe could not be read.'))
    }
    loading.value = false
  }

  const ways = computed(() => (plan.value ? waysToBuy(plan.value, choices) : []))
  const way = computed(() => ways.value.find(({ key }) => key === wayKey.value) ?? ways.value[0] ?? null)
  const resolved = computed(() => (plan.value ? resolve(plan.value, choices, way.value?.buying ?? null) : []))
  const draft = computed(() => (plan.value ? draftOf(plan.value, choices, resolved.value) : null))
  const shopping = computed(() => shoppingOf(resolved.value, way.value?.buying ?? null))

  // --- What the brewer changes ---------------------------------------------------

  function setLitres(value: number) {
    if (!Number.isFinite(value) || value <= 0) return
    choices.litres = Math.min(MOST_LITRES, Math.round(value * 10) / 10)
    // Packs were typed for another size.
    choices.packs = {}
    // What comes from the shelf follows the size too.
    for (const need of plan.value?.needs ?? []) if (choices.needs[need.id]?.shelf) takeFromShelf(need)
  }

  function change(need: PlanNeed, to: NeedChoice) {
    choices.packs = {}
    choices.needs = { ...choices.needs, [need.id]: to }
  }

  /** Another ingredient, or `null` to let the app choose. The amount starts again. */
  const useOption = (need: PlanNeed, option: string | null) => change(need, option ? { option } : {})

  /** Take it from the shelf, as far as it goes. */
  function takeFromShelf(need: PlanNeed, optionId?: string) {
    if (!plan.value) return
    const picked = optionId ?? choices.needs[need.id]?.option ?? way.value?.buying.picked[need.id]
    const taken = fromShelf(plan.value, choices, need, optionOf(need, picked))
    if (taken) change(need, taken)
    else buyAll(need)
  }

  function buyAll(need: PlanNeed) {
    const { shelf: _shelf, ...rest } = choices.needs[need.id] ?? {}
    change(need, rest)
  }

  /** Everything the shelf has of the recipe's own ingredients. */
  function useShelf() {
    for (const need of plan.value?.needs ?? []) {
      const option = need.options.find((one) => one.fit === 'same' && one.parts.every(({ group }) => onShelf(plan.value!, choices, group, need.id) > 0))
      if (option) takeFromShelf(need, option.id)
    }
  }
  const buyEverything = () => {
    for (const need of plan.value?.needs ?? []) if (choices.needs[need.id]?.shelf) buyAll(need)
  }

  function toggleShop(id: number) {
    choices.shops = choices.shops.includes(id) ? choices.shops.filter((other) => other !== id) : [...choices.shops, id]
  }

  // --- The figures ------------------------------------------------------------------

  const figures = shallowRef<{ original: Figures; yours: Figures } | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  let asked = 0
  async function readFigures() {
    if (!draft.value) return
    const mine = ++asked
    try {
      const answer = await requestApiJson<{ original: Figures; yours: Figures }>(buildUrl(`/recipes/${recipeId}/make-it-mine/figures`), {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ batch_size: choices.litres, ...draft.value }),
      })
      if (mine === asked) figures.value = answer
    } catch {
      // Without them the page still works; an old figure would be a wrong one.
      if (mine === asked) figures.value = null
    }
  }
  watch(
    () => (draft.value ? JSON.stringify([choices.litres, draft.value]) : ''),
    (now, before) => {
      clearTimeout(timer)
      if (now) timer = setTimeout(readFigures, before ? FIGURES_WAIT_MS : 0)
    }
  )
  onBeforeUnmount(() => clearTimeout(timer))

  /** Both beers as the flavour rules read them, each with its own figures. */
  const beers = computed(() => {
    if (!plan.value || !draft.value) return null
    const recipe = plan.value.recipe
    const own = (from: Figures | undefined) => (from ? { og: from.og, fg: from.fg, abv: from.abv, ibu: from.ibu } : {})
    return {
      original: { ...recipe, ...own(figures.value?.original) },
      yours: { ...recipe, batch_size: choices.litres, ...draft.value, ...own(figures.value?.yours) },
    }
  })

  // --- Saving --------------------------------------------------------------------------

  const saving = ref(false)
  const saved = shallowRef<{ recipe: Recipe; shopping_rows: number } | null>(null)
  const saveError = ref<string | null>(null)
  async function save(name: string, equipmentId: number | null) {
    if (!plan.value || !draft.value || saving.value) return
    saving.value = true
    saveError.value = null
    try {
      saved.value = await requestApiJson(buildUrl(`/recipes/${recipeId}/make-it-mine`), {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify(saveBody(plan.value, choices, draft.value, shopping.value, name, equipmentId)),
      })
    } catch (e) {
      saveError.value = errorMessage(e, tx('Your version could not be saved.'))
    }
    saving.value = false
  }

  return {
    plan, loading, error, load, choices, ways, way, wayKey, resolved, draft, shopping, figures, beers,
    setLitres, change, useOption, takeFromShelf, buyAll, useShelf, buyEverything, toggleShop,
    saving, saved, saveError, save,
  }
}

export type MakeItMine = ReturnType<typeof useMakeItMine>
