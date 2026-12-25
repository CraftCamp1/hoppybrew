<script setup lang="ts">
/**
 * The Product Catalog's grouped view (#134): one card per product with its
 * sizes, for scrolling through the catalogue to find things.
 *
 * Reworked for #711: the groups come in our category tree's order and are
 * cut into sections ("Kegging › Couplers") whose headings stay at the top
 * while their cards scroll by, each with how many products it has. A card
 * shows the picture the full width of the card, like the grid; its name and
 * picture open the product, each size opens that size, and a price is only
 * a price (it used to be the link). Two columns on a phone, more beside.
 *
 * Presentational: the groups and the tree come from the page. Prices go
 * through the same formatters as the table and grid (#528): in the display
 * currency, with the original under a converted one.
 */
import { computed, ref } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { supplierNameFor, variantSizeLabel } from '@/composables/productCatalog'
import type { ProductCatalogFormatters } from '@/composables/productCatalog'
import { groupImageSource, useProductImage } from '@/composables/productImage'
import type {
  GroupedProduct,
  GroupedProductVariant,
  ProductTaxonomy,
} from '~/composables/useSupplierProducts'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import {
  categoryLabel,
  groupSections,
  indexTaxonomy,
  subcategoryLabel,
  tagLabel,
} from '~/composables/productTaxonomy'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    groupedProducts: GroupedProduct[]
    loading: boolean
    error: string | null
    formatters: ProductCatalogFormatters
    /** Each listed product's own currency, by product id. */
    currencyByProductId?: Record<number, string>
    /** The category tree with counts, for the sections' names and counts (#711). */
    taxonomy?: ProductTaxonomy | null
    /** For the shop's name on each card. */
    suppliers?: ScrapingSupplier[]
    /** Sizes a card lists before "+N more". */
    sizeLimit?: number
  }>(),
  { currencyByProductId: undefined, taxonomy: null, suppliers: () => [], sizeLimit: 4 }
)

const { imageSrc, onImageError } = useProductImage()

const index = computed(() => indexTaxonomy(props.taxonomy))
const sections = computed(() => groupSections(props.groupedProducts))

const variantPrice = (variant: GroupedProductVariant) =>
  props.formatters.formatPriceWithOriginal(
    variant.price,
    variant.currency || props.currencyByProductId?.[variant.product_id] || 'EUR'
  )

/** The product a group's name and picture open: its first size. */
const groupLink = (g: GroupedProduct) => {
  const id = g.variants[0]?.product_id ?? g.image_product_id
  return id != null ? `/products/${id}` : undefined
}

const sectionCount = (subcategory: string) => index.value.subcategory.get(subcategory)?.count

// Cards whose every size is shown ("+N more sizes" pressed), by group key.
const expanded = ref(new Set<string>())
const groupKey = (g: GroupedProduct) => `${g.supplier_id}-${g.base_name}`
const shownVariants = (g: GroupedProduct) =>
  expanded.value.has(groupKey(g)) ? g.variants : g.variants.slice(0, props.sizeLimit)
const showAllSizes = (g: GroupedProduct) => {
  expanded.value = new Set([...expanded.value, groupKey(g)])
}

/** A size without one says whether it is in stock instead of "—". */
const sizeText = (v: GroupedProductVariant) => {
  const label = variantSizeLabel(v)
  return label === '—' ? (v.in_stock ? tx('In stock') : tx('Out of stock')) : label
}

/** Up to three tags, leaving out the one the section heading already says. */
const cardTags = (g: GroupedProduct, subcategory: string) =>
  (g.tags ?? []).filter((t) => t !== subcategory).slice(0, 3)

const supplierName = (g: GroupedProduct) =>
  g.supplier_id != null && props.suppliers.length ? supplierNameFor(props.suppliers, g.supplier_id) : ''
</script>

<template>
  <div>
    <div v-if="loading" class="flex items-center justify-center py-12">
      <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
    </div>
    <Alert v-else-if="error" variant="destructive">
      <Icon name="lucide:alert-circle" class="w-4 h-4" />
      <AlertTitle>Error</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>
    <div v-else-if="groupedProducts.length === 0" class="text-center py-12 text-muted-foreground">
      No grouped products.
    </div>
    <div v-else class="space-y-6">
      <section
        v-for="(section, si) in sections" :key="`${section.key}-${si}`"
        :aria-labelledby="`grouped-section-${si}`" data-testid="grouped-section">
        <!-- Stays under the phone's top bar (48 px) while its cards scroll by -->
        <h2
          :id="`grouped-section-${si}`"
          class="sticky top-12 lg:top-0 z-10 -mx-1 mb-3 flex items-baseline gap-2 border-b bg-background/95 px-1 py-2 backdrop-blur supports-[backdrop-filter]:bg-background/80"
          data-testid="grouped-section-heading">
          <span class="min-w-0 truncate text-base font-semibold">
            <span class="text-muted-foreground font-normal">{{ categoryLabel(index, section.category) }} ›</span>
            {{ subcategoryLabel(index, section.subcategory) }}
          </span>
          <span
            v-if="sectionCount(section.subcategory) != null"
            class="ml-auto shrink-0 text-xs tabular-nums text-muted-foreground">
            {{ sectionCount(section.subcategory) }} product{{ sectionCount(section.subcategory) === 1 ? '' : 's' }}
          </span>
        </h2>

        <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 xl:grid-cols-4 2xl:grid-cols-5">
          <article
            v-for="(g, gi) in section.groups" :key="`${g.supplier_id}-${g.base_name}-${gi}`"
            class="flex min-w-0 flex-col overflow-hidden rounded-lg border bg-card text-card-foreground shadow-sm"
            data-testid="grouped-card">
            <!-- The picture, the card's full width; opens the product -->
            <NuxtLink
              :to="groupLink(g)" class="block bg-white" tabindex="-1" aria-hidden="true"
              data-testid="grouped-card-image">
              <img
                v-if="imageSrc(groupImageSource(g))" :src="imageSrc(groupImageSource(g))!" alt=""
                class="aspect-square w-full object-contain p-2" loading="lazy" decoding="async"
                @error="onImageError($event, groupImageSource(g))" />
              <div v-else class="flex aspect-square w-full items-center justify-center bg-muted">
                <Icon name="lucide:package" class="h-10 w-10 text-muted-foreground" />
              </div>
            </NuxtLink>

            <div class="flex flex-1 flex-col gap-1 p-2.5 sm:p-3">
              <NuxtLink
                :to="groupLink(g)"
                class="line-clamp-2 text-sm font-medium leading-snug hover:text-primary hover:underline"
                data-testid="grouped-card-name">
                {{ g.name }}
              </NuxtLink>
              <p v-if="g.manufacturer || supplierName(g)" class="truncate text-xs text-muted-foreground">
                {{ [g.manufacturer, supplierName(g)].filter(Boolean).join(' · ') }}
              </p>
              <div v-if="cardTags(g, section.subcategory).length" class="flex flex-wrap gap-1">
                <span
                  v-for="t in cardTags(g, section.subcategory)" :key="t"
                  class="rounded bg-muted px-1.5 py-0.5 text-[11px] leading-none text-muted-foreground">
                  {{ tagLabel(index, t) }}
                </span>
              </div>

              <!-- Each size opens its own product; the price is only text -->
              <ul class="mt-auto space-y-0.5 pt-1" :aria-label="`${g.variant_count} size${g.variant_count === 1 ? '' : 's'}`">
                <li
                  v-for="v in shownVariants(g)" :key="v.product_id"
                  class="flex items-baseline justify-between gap-2 text-sm" data-testid="grouped-variant">
                  <NuxtLink
                    :to="`/products/${v.product_id}`"
                    class="flex min-w-0 items-center gap-1.5 text-muted-foreground hover:text-primary hover:underline">
                    <span
                      :class="v.in_stock ? 'bg-good' : 'bg-muted'"
                      class="inline-block h-2 w-2 shrink-0 rounded-full" aria-hidden="true"></span>
                    <span class="truncate">{{ sizeText(v) }}</span>
                    <span v-if="variantSizeLabel(v) !== '—'" class="sr-only">{{ v.in_stock ? ', in stock' : ', out of stock' }}</span>
                  </NuxtLink>
                  <span v-if="v.price != null" class="shrink-0 text-right">
                    <span class="font-medium">{{ variantPrice(v).display }}</span>
                    <span v-if="variantPrice(v).converted" class="block text-[11px] text-muted-foreground">
                      ({{ variantPrice(v).original }})
                    </span>
                  </span>
                  <span v-else class="shrink-0 font-medium">—</span>
                </li>
              </ul>
              <button
                v-if="shownVariants(g).length < g.variants.length" type="button"
                class="self-start text-xs text-primary hover:underline" @click="showAllSizes(g)">
                +{{ g.variants.length - sizeLimit }} more size{{ g.variants.length - sizeLimit === 1 ? '' : 's' }}
              </button>
            </div>
          </article>
        </div>
      </section>
    </div>
  </div>
</template>
