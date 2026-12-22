/**
 * The word for what the batch on screen makes, for the sentences of the
 * batch page: "this beer", "the cider" (docs/beverage-types.md).
 *
 * The batch page provides its batch's `beverage_type` once
 * (`provideBeverageType`, called in `pages/batches/[id]/index.vue`), and any component
 * under it reads the noun, so a sheet three components down says "cider"
 * without the type being handed through every component between. A
 * component mounted outside a batch page reads "beer", which is what every
 * one of these sentences said before there was a second drink.
 */
import { computed, inject, provide, type ComputedRef, type InjectionKey } from 'vue'
import { beverageNoun } from '@/lib/beverageTypes'

const BEVERAGE_TYPE: InjectionKey<ComputedRef<string | null | undefined>> = Symbol('beverage-type')

/** Tell the components below which drink the batch on screen is. */
export function provideBeverageType(type: () => string | null | undefined): void {
  provide(BEVERAGE_TYPE, computed(type))
}

export interface BeverageNoun {
  /** "beer", "cider": inside a sentence. */
  noun: ComputedRef<string>
  /** "Beer", "Cider": at the start of a label. */
  Noun: ComputedRef<string>
}

export function useBeverageNoun(): BeverageNoun {
  const type = inject(BEVERAGE_TYPE, null)
  const noun = computed(() => beverageNoun(type?.value))
  const Noun = computed(() => noun.value.charAt(0).toUpperCase() + noun.value.slice(1))
  return { noun, Noun }
}
