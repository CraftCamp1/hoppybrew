/**
 * Order and shopping-list status badges are readable (#180): each carries the
 * label colour that belongs to its fill, in light and dark.
 */
import { describe, it, expect } from 'vitest'
import { ORDER_ITEM_STATUS_CONFIG, ORDER_STATUS_CONFIG } from '@/composables/orderDetail'
import { SHOPPING_LIST_STATUS } from '@/composables/shoppingList'
import { labelContrast } from '../theme/classColours'

const cases = (name: string, config: Record<string, { color: string }>) =>
  Object.entries(config).map(([status, { color }]) => [name, status, color] as const)

describe('status badge fills', () => {
  it.each([
    ...cases('order', ORDER_STATUS_CONFIG),
    ...cases('order item', ORDER_ITEM_STATUS_CONFIG),
    ...cases('shopping list', SHOPPING_LIST_STATUS),
  ])('the %s "%s" label reads at 4.5:1 on %s', (_name, _status, color) => {
    expect(labelContrast(color, 'light')).toBeGreaterThanOrEqual(4.5)
    expect(labelContrast(color, 'dark')).toBeGreaterThanOrEqual(4.5)
  })
})
