/**
 * The Product Catalog's state composables, moved out of
 * pages/products/index.vue (#66): filters and sort, selection, CSV import and
 * export, the shopping list dialog, the grouped view and the image backfill.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { ApiError } from '@/composables/useApi'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const supplierProducts = {
  getGroupedProducts: vi.fn(),
  refreshMissingImages: vi.fn(),
}
vi.mock('~/composables/useSupplierProducts', () => ({
  useSupplierProducts: () => supplierProducts,
}))

const ledger = { addProductToShoppingList: vi.fn() }
vi.mock('~/composables/useInventoryLedger', () => ({
  useInventoryLedger: () => ledger,
}))

const { useProductFilters, productQueryParams, PRODUCT_PAGE_SIZE } = await import(
  '@/composables/useProductFilters'
)
const { useProductSelection } = await import('@/composables/useProductSelection')
const { useProductCsvExport, useProductCsvImport } = await import(
  '@/composables/useProductCsv'
)
const { useProductShoppingList } = await import('@/composables/useProductShoppingList')
const { useGroupedProducts } = await import('@/composables/useGroupedProducts')
const { useProductImageRefresh } = await import('@/composables/useProductImageRefresh')

const product = (id: number, overrides: Partial<SupplierProduct> = {}): SupplierProduct => ({
  id,
  supplier_id: 1,
  product_url: `https://example.com/${id}`,
  name: `Product ${id}`,
  currency: 'EUR',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  ...overrides,
})

describe('useProductFilters', () => {
  // The server filters, sorts and pages (#705): the composable builds the
  // request rather than filtering a loaded list.
  it('asks for the first page sorted by name to begin with', () => {
    const f = useProductFilters()
    expect(f.productListQuery()).toEqual({
      limit: PRODUCT_PAGE_SIZE,
      skip: 0,
      supplier_id: undefined,
      category: undefined,
      search: undefined,
      match_status: undefined,
      availability: undefined,
      price_min: undefined,
      price_max: undefined,
      sort_by: 'name',
      sort_order: 'asc',
    })
    expect(productQueryParams(f.productListQuery()).toString()).toBe(
      'limit=50&skip=0&sort_by=name&sort_order=asc'
    )
  })

  it('sends every filter, the category as chosen, and the page as an offset', () => {
    const f = useProductFilters()
    f.selectedSupplier.value = '2'
    f.selectedCategory.value = 'fermentable'
    f.searchQuery.value = '  pale malt '
    f.selectedMatchStatus.value = 'matched'
    f.selectedAvailability.value = 'in_stock'
    f.priceMin.value = 6
    f.priceMax.value = 15
    f.page.value = 3
    expect(productQueryParams(f.productListQuery()).toString()).toBe(
      'limit=50&skip=150&supplier_id=2&category=fermentable&search=pale+malt' +
        '&match_status=matched&availability=in_stock&price_min=6&price_max=15' +
        '&sort_by=name&sort_order=asc'
    )
    // The export asks for the same products without the page.
    expect(f.productFilterQuery()).not.toHaveProperty('skip')
  })

  it('toggles the order on the same column and resets it on a new one', () => {
    const f = useProductFilters()
    f.toggleSort('price')
    expect([f.sortBy.value, f.sortOrder.value]).toEqual(['price', 'asc'])
    f.toggleSort('price')
    expect(f.sortOrder.value).toBe('desc')
    f.toggleSort('supplier')
    expect([f.sortBy.value, f.sortOrder.value]).toEqual(['supplier', 'asc'])
  })

  it('clears every filter, the sort and the page', () => {
    const f = useProductFilters()
    f.searchQuery.value = 'x'
    f.selectedSupplier.value = '2'
    f.selectedAvailability.value = 'gone'
    f.priceMin.value = 1
    f.page.value = 4
    f.toggleSort('price')
    f.clearFilters()
    expect(f.searchQuery.value).toBe('')
    expect(f.selectedSupplier.value).toBe('all')
    expect(f.selectedAvailability.value).toBe('all')
    expect(f.priceMin.value).toBeNull()
    expect(f.sortBy.value).toBe('name')
    expect(f.page.value).toBe(0)
  })

  it('reads the links into the page, old and new, and writes the choices back', () => {
    const f = useProductFilters()
    // A batch-planning link, and what the page itself writes.
    f.applyRouteQuery({
      supplier: '7', category: 'hop', search: 'citra', status: 'pending',
      availability: 'out_of_stock', sort: 'price', order: 'desc', page: '3',
    })
    expect(f.selectedSupplier.value).toBe('7')
    expect(f.searchQuery.value).toBe('citra')
    expect(f.page.value).toBe(2)
    expect(f.routeQuery()).toEqual({
      supplier: '7', category: 'hop', q: 'citra', status: 'pending',
      availability: 'out_of_stock', sort: 'price', order: 'desc', page: '3',
    })
  })

  it('ignores what it cannot read in the URL', () => {
    const f = useProductFilters()
    f.applyRouteQuery({ supplier: 'abc', availability: 'maybe', sort: 'id', page: '-2' })
    expect(f.selectedSupplier.value).toBe('all')
    expect(f.selectedAvailability.value).toBe('all')
    expect(f.sortBy.value).toBe('name')
    expect(f.page.value).toBe(0)
    expect(f.routeQuery()).toEqual({})
  })
})

describe('useProductSelection', () => {
  it('selects one by one, and notices when all are selected', () => {
    const list = ref([product(1), product(2)])
    const s = useProductSelection(list)
    s.toggleProductSelection(1)
    expect(s.isProductSelected(1)).toBe(true)
    expect(s.selectAll.value).toBe(false)
    s.toggleProductSelection(2)
    expect(s.selectAll.value).toBe(true)
    s.toggleProductSelection(2)
    expect(s.isProductSelected(2)).toBe(false)
  })

  it('selects and deselects every listed product', () => {
    const s = useProductSelection(ref([product(1), product(2)]))
    s.toggleSelectAll()
    expect([...s.selectedProducts.value]).toEqual([1, 2])
    s.toggleSelectAll()
    expect(s.selectedProducts.value.size).toBe(0)
  })

  it('clears the selection when the list changes', async () => {
    const list = ref([product(1), product(2)])
    const s = useProductSelection(list)
    s.toggleSelectAll()
    list.value = [product(1)]
    await nextTick()
    expect(s.selectedProducts.value.size).toBe(0)
    expect(s.selectAll.value).toBe(false)
  })
})

describe('useProductCsvExport', () => {
  let clicked: { href: string; download: string }[]
  beforeEach(() => {
    clicked = []
    vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:csv' })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement
    ) {
      clicked.push({ href: this.href, download: this.download })
    })
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('downloads the filtered list, dated', async () => {
    const e = useProductCsvExport({
      filteredProducts: ref([product(1)]),
      selectedProducts: ref(new Set<number>()),
      supplierName: () => 'S',
    })
    await e.exportToCsv()
    expect(clicked).toHaveLength(1)
    expect(clicked[0].download).toMatch(/^product_catalog_\d{4}-\d{2}-\d{2}\.csv$/)
    expect(e.exporting.value).toBe(false)
  })

  it('downloads every page under the filters when it can load them (#705)', async () => {
    const loadAll = vi.fn().mockResolvedValue([product(1), product(2), product(3)])
    const e = useProductCsvExport({
      filteredProducts: ref([product(1)]),
      selectedProducts: ref(new Set<number>()),
      supplierName: () => 'S',
      loadAll,
    })
    await e.exportToCsv()
    expect(loadAll).toHaveBeenCalled()
    expect(clicked).toHaveLength(1)
  })

  it('says why when the products cannot be loaded', async () => {
    const onError = vi.fn()
    const e = useProductCsvExport({
      filteredProducts: ref([]),
      selectedProducts: ref(new Set<number>()),
      supplierName: () => 'S',
      loadAll: vi.fn().mockRejectedValue(new Error('Gateway Timeout')),
      onError,
    })
    await e.exportToCsv()
    expect(onError).toHaveBeenCalledWith('Gateway Timeout')
    expect(clicked).toHaveLength(0)
    expect(e.exporting.value).toBe(false)
  })

  it('downloads only the selected products, and nothing with none selected', () => {
    const selected = ref(new Set<number>())
    const e = useProductCsvExport({
      filteredProducts: ref([product(1), product(2)]),
      selectedProducts: selected,
      supplierName: () => 'S',
    })
    e.exportSelectedToCsv()
    expect(clicked).toHaveLength(0)
    selected.value.add(2)
    e.exportSelectedToCsv()
    expect(clicked[0].download).toMatch(/^product_catalog_selected_/)
  })
})

describe('useProductCsvImport', () => {
  const file = new File(['name\n'], 'products.csv', { type: 'text/csv' })

  it('asks for a supplier, then a file, before importing', async () => {
    const importCsv = vi.fn()
    const i = useProductCsvImport({ importCsv, reloadProducts: vi.fn() })
    i.handleImportClick()
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('Please select a supplier')
    i.importSupplierId.value = 3
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('Please select a CSV file')
    expect(importCsv).not.toHaveBeenCalled()
  })

  it('imports, closes and reloads', async () => {
    const importCsv = vi.fn().mockResolvedValue({ imported: 1 })
    const reloadProducts = vi.fn().mockResolvedValue(undefined)
    const i = useProductCsvImport({ importCsv, reloadProducts })
    i.handleImportClick()
    i.importSupplierId.value = 3
    i.handleFileSelect({ target: { files: [file] } } as any)
    await i.handleImportConfirm()
    expect(importCsv).toHaveBeenCalledWith(3, file)
    expect(i.showImportDialog.value).toBe(false)
    expect(reloadProducts).toHaveBeenCalled()
    expect(i.importing.value).toBe(false)
  })

  it('keeps the dialog open with the reason when the import fails', async () => {
    const i = useProductCsvImport({
      importCsv: vi.fn().mockRejectedValue(new Error('Bad CSV')),
      reloadProducts: vi.fn(),
    })
    i.handleImportClick()
    i.importSupplierId.value = 3
    i.importFile.value = file
    await i.handleImportConfirm()
    expect(i.showImportDialog.value).toBe(true)
    expect(i.importError.value).toBe('Bad CSV')
    i.closeImportDialog()
    expect(i.importError.value).toBeNull()
    expect(i.importFile.value).toBeNull()
  })
})

describe('useProductShoppingList', () => {
  beforeEach(() => {
    ledger.addProductToShoppingList.mockReset()
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('adds each selected product, then reports and clears', async () => {
    ledger.addProductToShoppingList
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(new Error('nope'))
    const toast = { success: vi.fn(), error: vi.fn() }
    const clearSelection = vi.fn()
    const s = useProductShoppingList({
      selectedProducts: ref(new Set([4, 5])),
      clearSelection,
      toast,
    })
    s.openShoppingListDialog()
    s.shoppingListQuantity.value = 2
    s.shoppingListPriority.value = 'high'
    await s.handleAddToShoppingList()
    expect(ledger.addProductToShoppingList).toHaveBeenCalledWith(4, 2, 'high', undefined)
    expect(toast.success).toHaveBeenCalledWith('Added 1 product to shopping list')
    expect(toast.error).toHaveBeenCalledWith('Failed to add 1 product')
    expect(s.showShoppingListDialog.value).toBe(false)
    expect(clearSelection).toHaveBeenCalled()
  })

  it('does not open with nothing selected, and resets when closed', () => {
    const s = useProductShoppingList({
      selectedProducts: ref(new Set<number>()),
      clearSelection: vi.fn(),
    })
    s.openShoppingListDialog()
    expect(s.showShoppingListDialog.value).toBe(false)
    s.shoppingListReason.value = 'brew day'
    s.closeShoppingListDialog()
    expect(s.shoppingListReason.value).toBe('')
    expect(s.shoppingListPriority.value).toBe('normal')
  })
})

describe('useGroupedProducts', () => {
  beforeEach(() => {
    supplierProducts.getGroupedProducts.mockReset()
  })

  it('asks for one page of groups under the filters, and keeps the total', async () => {
    supplierProducts.getGroupedProducts.mockResolvedValue({ products: [{ name: 'g' }], total: 5200 })
    const f = useProductFilters()
    f.selectedSupplier.value = '2'
    f.searchQuery.value = 'malt'
    f.priceMin.value = 3
    f.pageSize.value = 48
    f.page.value = 2
    const g = useGroupedProducts()
    await g.fetchGrouped(f.productListQuery())
    const params: URLSearchParams = supplierProducts.getGroupedProducts.mock.calls[0][0]
    // No price range: a group's sizes span prices.
    expect(params.toString()).toBe(
      'limit=48&skip=96&supplier_id=2&search=malt&sort_by=name&sort_order=asc&sections=true'
    )
    expect(g.groupedProducts.value).toHaveLength(1)
    expect(g.groupedTotal.value).toBe(5200)
    expect(g.groupedLoading.value).toBe(false)
  })

  it('shows only the latest answer when two cross', async () => {
    let answerFirst: (v: unknown) => void = () => {}
    supplierProducts.getGroupedProducts
      .mockReturnValueOnce(new Promise((resolve) => (answerFirst = resolve)))
      .mockResolvedValueOnce({ products: [{ name: 'new' }], total: 1 })
    const g = useGroupedProducts()
    const f = useProductFilters()
    const first = g.fetchGrouped(f.productListQuery())
    await g.fetchGrouped(f.productListQuery())
    answerFirst({ products: [{ name: 'old' }], total: 9 })
    await first
    expect(g.groupedProducts.value.map((x) => x.name)).toEqual(['new'])
    expect(g.groupedTotal.value).toBe(1)
  })

  it('names a refused request by its status', async () => {
    supplierProducts.getGroupedProducts.mockRejectedValue(new ApiError(503, 'Unavailable', null))
    const g = useGroupedProducts()
    await g.fetchGrouped(useProductFilters().productListQuery())
    expect(g.groupedError.value).toBe('HTTP 503')
    expect(g.groupedProducts.value).toEqual([])
  })
})

describe('useProductImageRefresh', () => {
  beforeEach(() => {
    supplierProducts.refreshMissingImages.mockReset()
  })

  it('loads a batch for the selected supplier, reloads and says what is left', async () => {
    supplierProducts.refreshMissingImages.mockResolvedValue({ updated: 1, remaining: 4 })
    const refreshProducts = vi.fn().mockResolvedValue(undefined)
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({ selectedSupplier: ref('3'), refreshProducts, toast })
    await r.handleRefreshImages()
    const params: URLSearchParams = supplierProducts.refreshMissingImages.mock.calls[0][0]
    expect(params.toString()).toBe('limit=15&supplier_id=3')
    expect(refreshProducts).toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith(
      'Loaded 1 image — 4 still missing, click again to continue.'
    )
    expect(r.refreshingImages.value).toBe(false)
  })

  it('says how many pictures were stored in HoppyBrew (#706)', async () => {
    supplierProducts.refreshMissingImages.mockResolvedValue({ updated: 2, stored: 2, remaining: 0 })
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({ selectedSupplier: ref('all'), refreshProducts: vi.fn(), toast })
    await r.handleRefreshImages()
    expect(toast.success).toHaveBeenCalledWith('Loaded 2 images (2 stored in HoppyBrew).')
  })

  it('reports a refusal by status', async () => {
    supplierProducts.refreshMissingImages.mockRejectedValue(new ApiError(500, 'Oops', null))
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({
      selectedSupplier: ref('all'),
      refreshProducts: vi.fn(),
      toast,
    })
    await r.handleRefreshImages()
    expect(toast.error).toHaveBeenCalledWith('HTTP 500')
  })
})
