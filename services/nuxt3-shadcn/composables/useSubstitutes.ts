/**
 * Ingredient substitution groups: which malts, hops, yeasts and miscs can
 * stand in for each other, and the manufacturers they come from.
 *
 * Moved out of `pages/references/substitutes.vue` (#5) with the requests
 * unchanged. They go through `$fetch` as the page did, so a failure still
 * rejects with ofetch's error and the page's `err.message` reads the same.
 */
/** One row of `GET /substitutes/groups` (`SubstituteGroupSummary`). */
export interface SubstituteGroupSummary {
  id: number
  name: string
  ingredient_type: 'fermentable' | 'hop' | 'yeast' | 'misc'
  ebc_min?: number | null
  ebc_max?: number | null
  description?: string | null
  entry_count: number
  /** The manufacturers named in the group's entries. */
  manufacturer_list: string[]
  is_active: boolean
}

/** One ingredient in a group (`SubstituteEntry`). */
export interface SubstituteEntry {
  id: number
  group_id: number
  name?: string | null
  manufacturer?: string | null
  ebc_value?: string | null
  notes?: string | null
  is_verified: boolean
}

export interface SubstituteGroupFilter {
  ingredient_type?: string
  search?: string
}

export const useSubstitutes = () => {
  const { buildUrl } = useApiConfig()

  /** The groups, filtered by ingredient type and a search. */
  const listGroups = (params: SubstituteGroupFilter) =>
    $fetch<SubstituteGroupSummary[]>(buildUrl('/substitutes/groups'), { params })

  /** Every manufacturer named in any group. */
  const listManufacturers = () =>
    $fetch<string[]>(buildUrl('/substitutes/manufacturers'))

  /** The ingredients in one group. */
  const listEntries = (groupId: number) =>
    $fetch<SubstituteEntry[]>(buildUrl(`/substitutes/groups/${groupId}/entries`))

  /** Create a group. */
  const createGroup = (group: Record<string, unknown>) =>
    $fetch(buildUrl('/substitutes/groups'), {
      method: 'POST',
      body: group,
    })

  /** Add an ingredient to a group. */
  const addEntry = (groupId: number, entry: Record<string, unknown>) =>
    $fetch(buildUrl(`/substitutes/groups/${groupId}/entries`), {
      method: 'POST',
      body: entry,
    })

  /** Delete a group with its entries. Answers 204 with no body (#233). */
  const deleteGroup = (groupId: number) =>
    $fetch(buildUrl(`/substitutes/groups/${groupId}`), { method: 'DELETE' })

  /** Remove one ingredient from its group. Answers 204 with no body (#233). */
  const deleteEntry = (entryId: number) =>
    $fetch(buildUrl(`/substitutes/entries/${entryId}`), { method: 'DELETE' })

  return {
    listGroups,
    listManufacturers,
    listEntries,
    createGroup,
    addEntry,
    deleteGroup,
    deleteEntry,
  }
}
