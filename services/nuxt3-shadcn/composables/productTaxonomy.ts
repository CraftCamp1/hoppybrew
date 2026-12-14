/**
 * Our own product category tree (#711), as the products page shows it.
 *
 * The server classifies every product into a top category ("Kegging"), a
 * subcategory ("Couplers") and tags ("TC 1.5\"", "Ball lock"), and
 * `GET /supplier-products/stats` answers the tree with counts under the
 * filters (`ProductTaxonomy`). These helpers turn keys into the labels the
 * tree gives, and cut a page of the grouped view into its sections.
 */
import type {
  GroupedProduct,
  ProductTaxonomy,
  ProductTaxonomyCategory,
  ProductTaxonomyNode,
} from '~/composables/useSupplierProducts'

/** `wort-chilling` -> `Wort chilling`, for a key the tree did not name. */
export function humanizeTaxonomyKey(key: string): string {
  const words = key.replace(/[-_]+/g, ' ').trim()
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : key
}

/** The labels and counts of the tree's categories, subcategories and tags, by key. */
export interface TaxonomyIndex {
  category: Map<string, ProductTaxonomyCategory>
  subcategory: Map<string, ProductTaxonomyNode & { parent: string }>
  tag: Map<string, ProductTaxonomyNode>
}

export function indexTaxonomy(taxonomy?: ProductTaxonomy | null): TaxonomyIndex {
  const index: TaxonomyIndex = { category: new Map(), subcategory: new Map(), tag: new Map() }
  for (const category of taxonomy?.categories ?? []) {
    index.category.set(category.key, category)
    for (const sub of category.subcategories) {
      index.subcategory.set(sub.key, { ...sub, parent: category.key })
    }
  }
  for (const tag of taxonomy?.tags ?? []) index.tag.set(tag.key, tag)
  return index
}

export const categoryLabel = (index: TaxonomyIndex, key: string) =>
  index.category.get(key)?.label ?? humanizeTaxonomyKey(key)

export const subcategoryLabel = (index: TaxonomyIndex, key: string) =>
  index.subcategory.get(key)?.label ?? humanizeTaxonomyKey(key)

export const tagLabel = (index: TaxonomyIndex, key: string) =>
  index.tag.get(key)?.label ?? humanizeTaxonomyKey(key)

/** One section of the grouped view: the groups of one subcategory, in order. */
export interface GroupedSection {
  /** `kegging/couplers`; `other/other-misc` for a group not classified yet. */
  key: string
  category: string
  subcategory: string
  groups: GroupedProduct[]
}

/**
 * Cut a page of groups into sections, one per run of the same subcategory.
 * The server sends them in the tree's order (`sections=true`), so each
 * subcategory is one run; a page may start or end in the middle of one.
 */
export function groupSections(groups: readonly GroupedProduct[]): GroupedSection[] {
  const sections: GroupedSection[] = []
  for (const group of groups) {
    const category = group.taxonomy_category || 'other'
    const subcategory = group.taxonomy_subcategory || 'other-misc'
    const key = `${category}/${subcategory}`
    const last = sections[sections.length - 1]
    if (last && last.key === key) last.groups.push(group)
    else sections.push({ key, category, subcategory, groups: [group] })
  }
  return sections
}
