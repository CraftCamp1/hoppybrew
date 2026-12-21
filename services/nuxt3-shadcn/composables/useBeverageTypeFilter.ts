/**
 * The beverage type filter of a list page: All / Beer / Cider / ...
 * (docs/beverage-types.md).
 *
 * Built from the types the list actually holds, in the order
 * `lib/beverageTypes.ts` defines them, so a new type appears here the day a
 * recipe or batch of it exists and nobody edits a page for it.
 *
 * **Hidden while only one type is in use.** An install that brews nothing but
 * beer has nothing to tell apart, so it sees no filter (and the page shows no
 * type badge): `visible` is false and `selected` reads `all`.
 *
 * The choice is remembered per page in this browser, the way the table/cards
 * switch is (`useViewMode`). A remembered choice only applies while it names
 * a type the list still holds: with the last cider deleted, a remembered
 * "Cider" must not leave an empty list and no control on screen to undo it.
 */
import { computed, type ComputedRef, type WritableComputedRef } from 'vue'
import { useViewMode } from '@/composables/useViewMode'
import {
  BEVERAGE_TYPE_DEFINITIONS,
  BEVERAGE_TYPES,
  beverageTypeOf,
  beverageTypesInUse,
  type BeverageType,
} from '@/lib/beverageTypes'

/** A type, or every type. */
export type BeverageTypeChoice = BeverageType | 'all'

export interface BeverageTypeOption {
  value: BeverageType
  label: string
}

export interface BeverageTypeFilter<T> {
  /** The filter's value: for `v-model` on the select. `all` while hidden. */
  selected: WritableComputedRef<BeverageTypeChoice>
  /** Whether the list holds more than one type, so the filter and badges show. */
  visible: ComputedRef<boolean>
  /** The types in use, to offer after "All types". */
  options: ComputedRef<BeverageTypeOption[]>
  /** `items` narrowed to the selected type. */
  apply: (items: readonly T[]) => T[]
  /** Back to every type (the page's "clear filters"). */
  clear: () => void
}

/**
 * @param page  a stable id for the page ("recipes", "batches"): the storage key
 * @param items the page's whole list, before any filter
 */
export function useBeverageTypeFilter<T extends { beverage_type?: unknown }>(
  page: string,
  items: () => readonly T[] | null | undefined
): BeverageTypeFilter<T> {
  const remembered = useViewMode<BeverageTypeChoice>(`${page}-beverage-type`, 'all', [
    'all',
    ...BEVERAGE_TYPES,
  ])

  const inUse = computed(() => beverageTypesInUse(items()))
  const visible = computed(() => inUse.value.length > 1)
  const options = computed<BeverageTypeOption[]>(() =>
    inUse.value.map((value) => ({ value, label: BEVERAGE_TYPE_DEFINITIONS[value].label }))
  )

  const selected = computed<BeverageTypeChoice>({
    get: () => {
      const choice = remembered.value
      if (!visible.value || choice === 'all') return 'all'
      return inUse.value.includes(choice) ? choice : 'all'
    },
    set: (choice) => {
      remembered.value = choice
    },
  })

  const apply = (list: readonly T[]): T[] =>
    selected.value === 'all'
      ? [...list]
      : list.filter((item) => beverageTypeOf(item.beverage_type) === selected.value)

  const clear = (): void => {
    remembered.value = 'all'
  }

  return { selected, visible, options, apply, clear }
}
