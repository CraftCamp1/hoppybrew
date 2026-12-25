/**
 * A supplier's page (pages/suppliers/[id].vue, #719): who the shop is, how its
 * catalogue scrape is doing, what has been spent there, and the orders.
 *
 * Every part comes from an endpoint that was already there, all read-only:
 *  - `GET /suppliers/{id}`: name, country, currency, website, contact;
 *  - `GET /suppliers/{id}/logs?limit=1`: the latest scrape;
 *  - `GET /supplier-products?supplier_id=&limit=1` (and `&in_stock=true`):
 *    only for their `total`, the size of the catalogue and how much of it is
 *    in stock;
 *  - `GET /inventory/spending` (`useSpending`): this supplier's row of the
 *    Spending page, in EUR with and without VAT;
 *  - the Orders page's rows (`fetchOrderItems`), grouped into orders the
 *    Orders page's way (`groupOrders`) and kept to this supplier.
 *
 * The supplier is the page: without it the page says it is not there. The
 * other parts load side by side, and one that fails says so in its own card
 * instead of taking the page down with it.
 *
 * Nothing here writes, and nothing starts a scrape.
 */
import type { Ref } from 'vue'
import { ApiError, requestApiJson } from '@/composables/useApi'
import type { ScraperLog, ScrapingSupplier } from '@/composables/useSupplierScraper'
import { useSpending, type SpendingSummary, type SupplierSpending } from '@/composables/useSpending'
import type { WantedItem } from '@/composables/useInventoryLedger'
import { groupOrders, type VirtualOrder } from '@/composables/orderList'
import { orderCostTotals, rowCost, vatLabel, type OrderCostRow } from '@/composables/orderTotals'
import { errorMessage } from '~/lib/errors'
import { tx } from '@/lib/translate'

/** The `id` route parameter as a supplier id, or null when it is not one. */
export const parseSupplierId = (param: unknown): number | null => {
  const raw = Array.isArray(param) ? param[0] : param
  if (typeof raw !== 'string' || !/^\d+$/.test(raw)) return null
  const id = Number(raw)
  return id > 0 ? id : null
}

/** The orders placed with this supplier, newest first. */
export const supplierOrders = (rows: readonly WantedItem[], supplierId: number): VirtualOrder[] =>
  groupOrders(rows.filter((row) => row.ordered_from_supplier_id === supplierId))

/** This supplier's row of the Spending summary, or null when nothing was spent there. */
export const supplierSpendingEntry = (
  summary: SpendingSummary | null | undefined,
  supplierId: number
): SupplierSpending | null => summary?.by_supplier.find((entry) => entry.supplier_id === supplierId) ?? null

/** The costed rows of the orders that count: not a cancelled one's. */
const countedRows = (orders: readonly VirtualOrder[]): OrderCostRow[] =>
  (orders.filter((order) => order.status !== 'cancelled').flatMap((order) => order.items) as OrderCostRow[])
    .filter((row) => rowCost(row) !== null)

/** Does the row say its VAT rate? */
const hasVatRate = (row: OrderCostRow): boolean =>
  row.vat_rate !== null && row.vat_rate !== undefined && row.vat_rate !== '' &&
  Number.isFinite(Number(row.vat_rate))

/**
 * The VAT rates this supplier's orders were charged at (fractions, smallest
 * first): a cancelled order is not counted, nor a row with no cost.
 *
 * Only the rates the rows say (#766). `orderCostTotals` counts a row with no
 * rate at the old flat 20 %, which is right for the Orders pages' totals, but
 * here it put a "20%" in the range for a shop that never charged 20 %, from
 * shopping-list rows nobody had given a rate yet. Those rows are counted by
 * `supplierVatUnknownRows` instead.
 */
export const supplierVatRates = (orders: readonly VirtualOrder[]): number[] =>
  orderCostTotals(countedRows(orders).filter(hasVatRate)).rates

/** How many costed rows of the counted orders say no VAT rate (#766). */
export const supplierVatUnknownRows = (orders: readonly VirtualOrder[]): number =>
  countedRows(orders).filter((row) => !hasVatRate(row)).length

/**
 * The rates for the page's VAT line, whose label already says "VAT":
 * "27%", "19%–20%"; null without an order.
 */
export const supplierVatText = (rates: readonly number[]): string | null =>
  rates.length ? vatLabel(rates).replace(/^VAT /, '') : null

/** How big the supplier's scraped catalogue is. */
export interface SupplierCatalogueCounts {
  products: number
  inStock: number
}

export function useSupplierDetail(supplierId: Ref<number | null>) {
  const { buildUrl } = useApiConfig()
  const { fetchSpending } = useSpending()
  const inventoryLedger = useInventoryLedger()

  const loading = ref(true)
  /** Why the supplier could not be loaded, other than its not being there. */
  const error = ref<string | null>(null)
  /** There is no supplier with this id (or the id is not one). */
  const notFound = ref(false)
  const supplier = ref<ScrapingSupplier | null>(null)

  const lastScrape = ref<ScraperLog | null>(null)
  const scrapeError = ref<string | null>(null)
  const catalogue = ref<SupplierCatalogueCounts | null>(null)
  const catalogueError = ref<string | null>(null)
  const spending = ref<SupplierSpending | null>(null)
  const spendingError = ref<string | null>(null)
  const orders = ref<VirtualOrder[]>([])
  const ordersError = ref<string | null>(null)

  const vatRates = computed(() => supplierVatRates(orders.value))
  const vatUnknownRows = computed(() => supplierVatUnknownRows(orders.value))

  // Only the `total` of each answer is read; one row is the least a page can be.
  const productTotal = async (id: number): Promise<number> =>
    (await requestApiJson<{ total: number }>(buildUrl(`/api/supplier-products?supplier_id=${id}&limit=1`))).total
  const inStockTotal = async (id: number): Promise<number> =>
    (await requestApiJson<{ total: number }>(
      buildUrl(`/api/supplier-products?supplier_id=${id}&in_stock=true&limit=1`)
    )).total

  /** Run one part; its failure lands in its own error ref. */
  const part = async (run: () => Promise<void>, failed: Ref<string | null>, fallback: string) => {
    failed.value = null
    try {
      await run()
    } catch (e) {
      failed.value = errorMessage(e, fallback)
    }
  }

  const load = async () => {
    const id = supplierId.value
    loading.value = true
    error.value = null
    notFound.value = false
    supplier.value = null
    if (id === null) {
      notFound.value = true
      loading.value = false
      return
    }
    try {
      supplier.value = await requestApiJson<ScrapingSupplier>(buildUrl(`/api/suppliers/${id}`))
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) notFound.value = true
      else error.value = errorMessage(e, tx('Failed to load the supplier'))
      loading.value = false
      return
    }

    await Promise.all([
      part(async () => {
        const logs = await requestApiJson<ScraperLog[]>(buildUrl(`/api/suppliers/${id}/logs?limit=1`))
        lastScrape.value = logs[0] ?? null
      }, scrapeError, tx('Failed to load the scrape log')),
      part(async () => {
        const [products, inStock] = await Promise.all([productTotal(id), inStockTotal(id)])
        catalogue.value = { products, inStock }
      }, catalogueError, tx('Failed to count the products')),
      part(async () => {
        spending.value = supplierSpendingEntry(await fetchSpending(), id)
      }, spendingError, tx('Failed to load the spending')),
      part(async () => {
        orders.value = supplierOrders(await inventoryLedger.fetchOrderItems(), id)
      }, ordersError, tx('Failed to load the orders')),
    ])
    loading.value = false
  }

  return {
    loading,
    error,
    notFound,
    supplier,
    lastScrape,
    scrapeError,
    catalogue,
    catalogueError,
    spending,
    spendingError,
    orders,
    ordersError,
    vatRates,
    vatUnknownRows,
    load,
  }
}
