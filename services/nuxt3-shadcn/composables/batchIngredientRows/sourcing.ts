/**
 * The supplier products linked to the planning rows: the batch's saved links,
 * and the pairing dialog linking or unlinking one. On-hand prefers the linked
 * product. Moved out of `useBatchIngredientRows.ts` (#66).
 */
import type { IngredientRowsContext } from './types'
import type { stockLookup } from './stock'

export function supplierLinks(
  { batch, fermentablesData, hopsData, miscsData }: IngredientRowsContext,
  resolveStockAmount: ReturnType<typeof stockLookup>['resolveStockAmount']
) {
  function applySourcingFromBatch() {
    const sourcing = batch.value?.ingredient_sourcing || {}
    const fermBucket: Record<string, number> = sourcing.fermentable || {}
    const hopBucket:  Record<string, number> = sourcing.hop || {}
    const miscBucket: Record<string, number> = sourcing.misc || {}
    // Apply the saved product link, then recompute on-hand preferring that link
    // (a name match alone misses stock when the recipe name != the product name).
    fermentablesData.value.forEach(f => {
      if (fermBucket[f.name]) f.supplierProductId = fermBucket[f.name]
      f.stockAmount = resolveStockAmount(f.name, f.supplierProductId, 'kg')
    })
    hopsData.value.forEach(h => {
      if (hopBucket[h.name]) h.supplierProductId = hopBucket[h.name]
      h.stockAmount = Math.round(resolveStockAmount(h.name, h.supplierProductId, 'g'))
    })
    miscsData.value.forEach(m => {
      if (miscBucket[m.name]) m.supplierProductId = miscBucket[m.name]
      const unit = String(m.stockUnit || 'g').toLowerCase() === 'kg' ? 'kg' : 'g'
      m.stockAmount = resolveStockAmount(m.name, m.supplierProductId, unit)
    })
  }

  // The pairing dialog linked (or re-linked) a supplier product to an ingredient:
  // remember the link and recompute on-hand preferring it.
  function linkSupplierProduct(type: string, name: string, productId: number) {
    if (type === 'fermentable') {
      const row = fermentablesData.value.find(f => f.name === name)
      if (row) {
        row.supplierProductId = productId
        row.stockAmount = resolveStockAmount(row.name, productId, 'kg')
      }
    } else if (type === 'hop') {
      const row = hopsData.value.find(h => h.name === name)
      if (row) {
        row.supplierProductId = productId
        row.stockAmount = Math.round(resolveStockAmount(row.name, productId, 'g'))
      }
    } else if (type === 'misc') {
      const row = miscsData.value.find(m => m.name === name)
      if (row) {
        row.supplierProductId = productId
        const unit = String(row.stockUnit || 'g').toLowerCase() === 'kg' ? 'kg' : 'g'
        row.stockAmount = resolveStockAmount(row.name, productId, unit)
      }
    }
  }

  // The pairing dialog removed the link: fall back to the name match.
  function unlinkSupplierProduct(type: string, name: string) {
    if (type === 'fermentable') {
      const row = fermentablesData.value.find(f => f.name === name)
      if (row) {
        row.supplierProductId = undefined
        row.stockAmount = resolveStockAmount(row.name, undefined, 'kg')
      }
    } else if (type === 'hop') {
      const row = hopsData.value.find(h => h.name === name)
      if (row) {
        row.supplierProductId = undefined
        row.stockAmount = Math.round(resolveStockAmount(row.name, undefined, 'g'))
      }
    } else if (type === 'misc') {
      const row = miscsData.value.find(m => m.name === name)
      if (row) {
        row.supplierProductId = undefined
        const unit = String(row.stockUnit || 'g').toLowerCase() === 'kg' ? 'kg' : 'g'
        row.stockAmount = resolveStockAmount(row.name, undefined, unit)
      }
    }
  }

  return { applySourcingFromBatch, linkSupplierProduct, unlinkSupplierProduct }
}
