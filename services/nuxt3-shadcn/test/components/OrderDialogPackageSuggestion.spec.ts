/**
 * The batch planning order dialogs show the suggested packages, their cost
 * and where the sizes came from, and why the supplier product was
 * pre-selected (#39).
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import FermentableOrderDialog from '@/components/batch/planning/FermentableOrderDialog.vue'
import HopOrderDialog from '@/components/batch/planning/HopOrderDialog.vue'
import MiscOrderDialog from '@/components/batch/planning/MiscOrderDialog.vue'
import SupplierProductPicker from '@/components/batch/planning/SupplierProductPicker.vue'
import {
  FERMENTABLE_FALLBACK,
  HOP_FALLBACK,
  suggestPackages,
  type PackagedProduct,
} from '@/composables/packageSuggestion'
import { rankSupplierMatches, type EstimatedCost, type SupplierProductLite } from '@/composables/useSupplierCatalog'

// The dialogs render in place (no portal), so their content can be read.
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})
vi.mock('@/components/ui/select', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Select: pass,
    SelectContent: pass,
    SelectItem: pass,
    SelectTrigger: pass,
    SelectValue: pass,
  }
})

const hop = (id: number, name: string, price: number): SupplierProductLite => ({
  id,
  supplier_id: 2,
  name,
  category: 'hop',
  price,
  currency: 'EUR',
  in_stock: true,
})
const SIMCOE = [
  hop(124, 'Simcoe pelety 2023 – 50G', 5.4),
  hop(122, 'Simcoe pelety 2023 – 100G', 7.9),
  hop(123, 'Simcoe pelety 2023 – 200G', 11.5),
]
const DEXTRIN: SupplierProductLite[] = [
  {
    id: 155,
    supplier_id: 2,
    name: 'Crisp Dextrin Malt – Dextrínový slad – 1kg',
    category: 'fermentable',
    package_size: '1',
    package_unit: 'kg',
    package_size_value: 1000,
    price: 2.4,
    price_per_unit: 0.0024,
    currency: 'EUR',
    in_stock: true,
  },
  {
    id: 156,
    supplier_id: 2,
    name: 'Crisp Dextrin Malt – Dextrínový slad – 500G',
    category: 'fermentable',
    price: 1.5,
    currency: 'EUR',
    in_stock: true,
  },
]

const common = {
  catalogLoading: false,
  catalogError: null as string | null,
  supplierName: (id: number) => (id === 2 ? 'Example Homebrew Shop' : `Supplier ${id}`),
  estimatedCost: null as EstimatedCost | null,
  selectedProduct: null as SupplierProductLite | null,
  open: true,
}
const stubs = { global: { stubs: { Icon: true } } }

const hopRow = { name: 'Simcoe', amount: 100, stockAmount: -130, use: 'Boil', originalAmount: 100, savedAmount: 100, stockUnit: 'g' as const, onOrder: false, orderAmount: 0 }

describe('the hop order dialog', () => {
  it('shows the supplier sizes and the cheapest packages for the shortfall', () => {
    const suggestion = suggestPackages({
      product: SIMCOE[1] as PackagedProduct,
      catalog: SIMCOE as PackagedProduct[],
      shortfall: 230,
      unit: 'g',
      fallback: HOP_FALLBACK,
    })
    const wrapper = mount(HopOrderDialog, {
      ...stubs,
      props: {
        ...common,
        rows: [hopRow],
        index: 0,
        amount: 250,
        supplierProductId: '122',
        matches: rankSupplierMatches(SIMCOE, 'Simcoe', 'hop'),
        suggestion,
      },
    })
    const box = wrapper.get('[data-testid="package-suggestion"]')
    expect(box.attributes('data-kind')).toBe('supplier')
    expect(wrapper.get('[data-testid="package-suggestion-packages"]').text()).toBe(
      '1 × 200 g + 1 × 50 g = 250 g · €16.90'
    )
    expect(wrapper.get('[data-testid="package-suggestion-source"]').text()).toBe(
      'From package sizes read from the product names: 50 g, 100 g, 200 g'
    )
    expect(wrapper.findAll('[data-testid="hop-size-button"]').map((b) => b.text())).toEqual([
      '50 g',
      '100 g',
      '200 g',
    ])
    expect(wrapper.get('[data-testid="hop-size-source"]').text()).toBe('(sizes the supplier sells)')
    // The amount is already the suggestion's: no "Use" button.
    expect(wrapper.find('[data-testid="package-suggestion-use"]').exists()).toBe(false)
  })

  it('labels the standard sizes as the fallback when there is no size data', () => {
    const suggestion = suggestPackages({
      product: null,
      catalog: [],
      shortfall: 120,
      unit: 'g',
      fallback: HOP_FALLBACK,
    })
    const wrapper = mount(HopOrderDialog, {
      ...stubs,
      props: { ...common, rows: [hopRow], index: 0, amount: 250, supplierProductId: 'none', matches: [], suggestion },
    })
    expect(wrapper.get('[data-testid="package-suggestion"]').attributes('data-kind')).toBe('fallback')
    expect(wrapper.get('[data-testid="package-suggestion-source"]').text()).toBe(
      'Fallback: standard hop sizes (50/100/250/500/1000 g) — no supplier product picked'
    )
    expect(wrapper.get('[data-testid="hop-size-source"]').text()).toBe('(standard sizes, fallback)')
    expect(wrapper.findAll('[data-testid="hop-size-button"]').map((b) => b.text())).toEqual([
      '50 g',
      '100 g',
      '250 g',
      '500 g',
      '1 kg',
    ])
  })
})

describe('the fermentable order dialog', () => {
  const fermRow = { name: 'Dextrin', amount: 1.2, stockAmount: 0, originalAmount: 1.2, savedAmount: 1.2, percentage: 8, stockUnit: 'kg' as const, onOrder: false, orderAmount: 0 }
  const suggestion = suggestPackages({
    product: DEXTRIN[0] as PackagedProduct,
    catalog: DEXTRIN as PackagedProduct[],
    shortfall: 1.2,
    unit: 'kg',
    fallback: FERMENTABLE_FALLBACK,
  })

  it('shows the package combination, its cost and source, and offers it back once typed over', async () => {
    const wrapper = mount(FermentableOrderDialog, {
      ...stubs,
      props: {
        ...common,
        loading: false,
        rows: [fermRow],
        index: 0,
        amount: 2,
        supplierProductId: '155',
        matches: rankSupplierMatches(DEXTRIN, 'Dextrin', 'malt'),
        suggestion,
      },
    })
    expect(wrapper.get('[data-testid="package-suggestion-packages"]').text()).toBe(
      '1 × 1 kg + 1 × 500 g = 1.5 kg · €3.90'
    )
    expect(wrapper.get('[data-testid="package-suggestion-source"]').text()).toBe(
      "From the supplier's package sizes (some read from the product names): 500 g, 1 kg"
    )
    await wrapper.get('[data-testid="package-suggestion-use"]').trigger('click')
    expect(wrapper.emitted('update:amount')!.at(-1)).toEqual([1.5])
  })

  it('offers only what is missing beside the full amount', async () => {
    const short = suggestPackages({
      product: DEXTRIN[0] as PackagedProduct,
      catalog: DEXTRIN as PackagedProduct[],
      shortfall: 0.4,
      unit: 'kg',
      fallback: FERMENTABLE_FALLBACK,
    })
    const wrapper = mount(FermentableOrderDialog, {
      ...stubs,
      props: {
        ...common, loading: false, rows: [{ ...fermRow, stockAmount: 0.8 }], index: 0, amount: 1.5, supplierProductId: '155',
        matches: [], suggestion, shortSuggestion: short,
      },
    })
    expect(wrapper.get('[data-testid="package-suggestion-short"]').text()).toBe('1 × 500 g · €1.50')
    await wrapper.get('[data-testid="package-suggestion-use-short"]').trigger('click')
    expect(wrapper.emitted('update:amount')!.at(-1)).toEqual([0.5])

    await wrapper.setProps({ shortSuggestion: { kind: 'covered', shortfall: 0, unit: 'kg' } })
    expect(wrapper.get('[data-testid="package-suggestion-in-stock"]').text()).toContain('You have enough in stock')
  })
})

describe('the misc order dialog', () => {
  it('says so when stock covers the batch', () => {
    const wrapper = mount(MiscOrderDialog, {
      ...stubs,
      props: {
        ...common,
        rows: [{ name: 'Irish Moss', amount: 5, stockAmount: 10, unit: 'g', originalAmount: 5, stockUnit: 'g', onOrder: false, orderAmount: 0 }],
        index: 0,
        amount: 5,
        supplierProductId: 'none',
        matches: [],
        suggestion: { kind: 'covered', shortfall: 0, unit: 'g' },
      },
    })
    expect(wrapper.get('[data-testid="package-suggestion-covered"]').text()).toBe(
      'Stock covers the batch — nothing is short.'
    )
  })
})

describe('the supplier product picker', () => {
  const matches = rankSupplierMatches(SIMCOE, 'Simcoe', 'hop')
  const mountPicker = (modelValue: string) =>
    mount(SupplierProductPicker, {
      props: {
        modelValue,
        loading: false,
        error: null,
        matches,
        estimatedCost: null,
        selectedProduct: null,
        supplierName: common.supplierName,
      },
    })

  it('says why the pre-selected match came first', () => {
    expect(matches[0].id).toBe(123)
    expect(mountPicker('123').get('[data-testid="supplier-match-reason"]').text()).toBe(
      'Pre-selected: name contains "Simcoe", in stock, €57.50/kg — best of 3 matches'
    )
  })

  it('drops the reason once another product is picked', () => {
    expect(mountPicker('124').find('[data-testid="supplier-match-reason"]').exists()).toBe(false)
  })
})
