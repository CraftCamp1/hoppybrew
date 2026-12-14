/**
 * What the hobby has cost: `GET /inventory/spending` (#688).
 *
 * The backend adds up every ordered, shipped or received shopping-list row --
 * imported invoices and orders placed from the shopping list alike -- in EUR,
 * with VAT (`gross`) and without (`ex_vat`). See `modules/spending_service.py`.
 */
import { requestApiJson } from '@/composables/useApi'

export interface SpendingFigures {
  gross: number
  ex_vat: number
  vat: number
  orders: number
  lines: number
}

export interface SpendingEntry extends SpendingFigures {
  key: string
  label: string
}

export interface SupplierSpending extends SpendingEntry {
  supplier_id: number | null
  country: string | null
}

export interface SpendingSummary {
  currency: 'EUR'
  all_time: SpendingFigures
  /** Ordered or shipped, not received yet. */
  pending: SpendingFigures
  /** Ordered rows with no cost at all: the totals miss them. */
  uncosted_lines: number
  first_ordered_at: string | null
  last_ordered_at: string | null
  by_year: SpendingEntry[]
  by_supplier: SupplierSpending[]
  by_country: SpendingEntry[]
  by_group: SpendingEntry[]
  by_category: SpendingEntry[]
}

export type SpendingBasis = 'gross' | 'ex_vat'

export const spendingAmount = (figures: SpendingFigures, basis: SpendingBasis): number =>
  basis === 'gross' ? figures.gross : figures.ex_vat

/**
 * Each entry's share of the largest, 0-100, for a bar. A negative total (a
 * group of discounts and refunds) has no bar.
 */
export const barWidths = (entries: readonly SpendingFigures[], basis: SpendingBasis): number[] => {
  const largest = Math.max(0, ...entries.map((e) => spendingAmount(e, basis)))
  return entries.map((e) => {
    const amount = spendingAmount(e, basis)
    return largest > 0 && amount > 0 ? Math.round((amount / largest) * 1000) / 10 : 0
  })
}

export function useSpending() {
  const { buildUrl } = useApiConfig()

  const fetchSpending = (): Promise<SpendingSummary> =>
    requestApiJson<SpendingSummary>(buildUrl('/api/inventory/spending'))

  return { fetchSpending }
}
