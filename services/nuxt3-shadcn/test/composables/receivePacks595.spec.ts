/**
 * Receiving a shopping-list row counted in packs (#595 item 3), and the pack
 * label of the item page's product card (#600 item 1).
 *
 * Since #594 a row added from a product is N packs with unit "pkg". Every
 * receive dialog pre-filled "N pkg", so receiving put the stock in packs
 * unless the brewer changed it. It now pre-fills packs × pack size in the
 * product's unit -- 2 packs of 100 g is 200 g -- with the order cost spread
 * over that amount, when the pack size is known.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import {
  SHOPPING_LIST_UNITS,
  productPackLabel,
  receiveFormFor,
  shoppingListUnitChoices,
} from '@/composables/shoppingList'
import { useShoppingListActions } from '@/composables/useShoppingListActions'

const item = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  product_id: 4,
  quantity: 2,
  unit: 'pkg',
  priority: 'normal',
  status: 'shipped',
  created_at: '',
  updated_at: '',
  ...over,
})

const HOPS = { id: 4, price: 5.9, package_size: '100g', package_unit: 'g', package_size_value: 100 }
const SACK = { id: 5, price: 38.9, package_size: '25 kg', package_unit: 'kg', package_size_value: 25000 }
const SANITISER = { id: 6, price: 12, package_size: '0.5', package_unit: 'L' }

describe('the receive form of a row counted in packs (#595 item 3)', () => {
  it('pre-fills packs × pack size in the product’s unit', () => {
    expect(receiveFormFor(item({}), HOPS)).toMatchObject({ received_quantity: 200, unit: 'g' })
    expect(receiveFormFor(item({ quantity: 3 }), SACK)).toMatchObject({ received_quantity: 75, unit: 'kg' })
    // Litres read as the dialogs spell them.
    expect(receiveFormFor(item({ quantity: 3 }), SANITISER)).toMatchObject({ received_quantity: 1.5, unit: 'L' })
  })

  it('spreads the order cost over that amount', () => {
    expect(receiveFormFor(item({ order_cost: 11.8 }), HOPS).unit_cost).toBe(0.059)
  })

  it('reads "pack" and "packs" as packs too', () => {
    expect(receiveFormFor(item({ unit: 'pack' }), HOPS)).toMatchObject({ received_quantity: 200, unit: 'g' })
  })

  it('keeps the packs when the pack size is not known', () => {
    expect(receiveFormFor(item({}), { price: 5 })).toMatchObject({ received_quantity: 2, unit: 'pkg' })
    expect(receiveFormFor(item({}), undefined)).toMatchObject({ received_quantity: 2, unit: 'pkg' })
    expect(receiveFormFor(item({}), { price: 5, package_size: 'Big bag' })).toMatchObject({ received_quantity: 2, unit: 'pkg' })
  })

  it('leaves a row that already has a weight alone', () => {
    expect(receiveFormFor(item({ quantity: 300, unit: 'g', order_cost: 3 }), HOPS)).toMatchObject({
      received_quantity: 300,
      unit: 'g',
      unit_cost: 0.01,
    })
  })

  it('does not give a long tail of float noise', () => {
    expect(receiveFormFor(item({ quantity: 3 }), { package_size: '0.1', package_unit: 'kg' }).received_quantity).toBe(0.3)
  })
})

describe('the product card’s pack label (#600 item 1)', () => {
  it('shows a size as written once, not with the unit again', () => {
    expect(productPackLabel({ package_size: '100g', package_unit: 'g' })).toBe('100g')
    expect(productPackLabel({ package_size: '25 kg', package_unit: 'kg' })).toBe('25 kg')
  })

  it('adds the unit to a bare number', () => {
    expect(productPackLabel({ package_size: '1', package_unit: 'kg' })).toBe('1 kg')
  })
})

describe('the unit choices', () => {
  it('are the shopping list’s, with a row’s own unit added when it is not one of them', () => {
    expect(shoppingListUnitChoices('pkg')).toEqual(SHOPPING_LIST_UNITS)
    expect(shoppingListUnitChoices('pack')).toEqual([...SHOPPING_LIST_UNITS, 'pack'])
    expect(shoppingListUnitChoices('')).toEqual(SHOPPING_LIST_UNITS)
  })
})

describe('the shopping list’s Receive dialog (#595 item 3)', () => {
  it('opens with the row’s product in mind', () => {
    let actions!: ReturnType<typeof useShoppingListActions>
    mount(defineComponent({
      setup() {
        actions = useShoppingListActions({
          inventoryLedger: {} as never,
          toast: undefined,
          loadItems: vi.fn(async () => {}),
          selectedWantedItems: ref([]),
          clearSelection: vi.fn(),
          deselect: vi.fn(),
          confirm: () => true,
          productFor: (row) => (row.product_id === HOPS.id ? HOPS : undefined),
        })
        return () => h('div')
      },
    }))
    actions.openReceiveDialog(item({}))
    expect(actions.receiveForm.value).toMatchObject({ received_quantity: 200, unit: 'g' })
    actions.openReceiveDialog(item({ product_id: 99 }))
    expect(actions.receiveForm.value).toMatchObject({ received_quantity: 2, unit: 'pkg' })
  })
})
