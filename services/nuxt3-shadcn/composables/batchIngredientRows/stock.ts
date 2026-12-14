/**
 * What is on hand for a planning row, from the read-only stock snapshot:
 * by the linked supplier product first, then by name. Moved out of
 * `useBatchIngredientRows.ts` (#66); the snapshot is still read at each call.
 */
import type { Ref } from 'vue'
import type { StockItemLite } from './types'

export function stockLookup(stockItemsSnapshot: Ref<StockItemLite[]>) {
  function normalizeKey(value: string): string {
    return value.toLowerCase().replace(/\s+/g, ' ').trim()
  }

  function toGrams(quantity: number, unit: string | undefined): number {
    const u = String(unit || '').toLowerCase()
    if (u === 'kg') return quantity * 1000
    if (u === 'g') return quantity
    return quantity
  }

  function toKilograms(quantity: number, unit: string | undefined): number {
    const u = String(unit || '').toLowerCase()
    if (u === 'g') return quantity / 1000
    if (u === 'kg') return quantity
    return quantity
  }

  function getStockAmountByName(name: string, desiredUnit: 'kg' | 'g'): number {
    const key = normalizeKey(name)
    const match = stockItemsSnapshot.value.find(
      (item) => normalizeKey(item.name) === key
    )
    const current = Number(match?.current_stock || 0)
    const unit = match?.current_stock_unit || match?.category
    if (desiredUnit === 'kg') return toKilograms(current, unit)
    return toGrams(current, unit)
  }

  // On-hand for a stock item linked by supplier product id. Returns null when no
  // stock item is linked to that product (so the caller can fall back to name).
  function getStockAmountByProductId(
    productId: number,
    desiredUnit: 'kg' | 'g'
  ): number | null {
    const match = stockItemsSnapshot.value.find(
      (item) => Number(item.product_id) === Number(productId)
    )
    if (!match) return null
    const current = Number(match.current_stock || 0)
    const unit = match.current_stock_unit || match.category
    return desiredUnit === 'kg' ? toKilograms(current, unit) : toGrams(current, unit)
  }

  // Prefer the explicitly linked product's stock; fall back to a name match.
  // A linked product that exists wins even at 0 on-hand (that's the real answer).
  function resolveStockAmount(
    name: string,
    supplierProductId: number | undefined,
    desiredUnit: 'kg' | 'g'
  ): number {
    if (supplierProductId != null) {
      const byProduct = getStockAmountByProductId(supplierProductId, desiredUnit)
      if (byProduct != null) return byProduct
    }
    return getStockAmountByName(name, desiredUnit)
  }

  function getStockAmountByNameInUnit(name: string, unit: string): number {
    const u = String(unit || '').toLowerCase()
    if (u === 'kg') return getStockAmountByName(name, 'kg')
    if (u === 'g') return getStockAmountByName(name, 'g')
    return 0
  }

  return { getStockAmountByName, resolveStockAmount, getStockAmountByNameInUnit }
}
