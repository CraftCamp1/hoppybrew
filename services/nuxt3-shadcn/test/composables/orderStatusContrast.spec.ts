/**
 * Order and shopping-list status badges are readable (#180).
 *
 * Each badge is white text on its status fill (`[color, 'text-white']`), in
 * light and dark mode alike. On the old fills the label fell below WCAG AA
 * (4.5:1): "Ordered" on yellow-500 was 1.9:1, "Received" on green-500 2.3:1,
 * "Wanted" on blue-500 3.7:1, "Shipped" on purple-500 4.0:1.
 */
import { describe, it, expect } from 'vitest'
import colors from 'tailwindcss/colors'
import { ORDER_ITEM_STATUS_CONFIG, ORDER_STATUS_CONFIG } from '@/composables/orderDetail'
import { SHOPPING_LIST_STATUS } from '@/composables/shoppingList'

/** WCAG contrast of white text on a Tailwind `bg-<hue>-<shade>` class. */
const whiteContrastOn = (bgClass: string): number => {
  const [, hue, shade] = bgClass.match(/^bg-([a-z]+)-(\d+)$/) ?? []
  const hex = (colors as unknown as Record<string, Record<string, string>>)[hue]?.[shade]
  if (!hex) throw new Error(`not a Tailwind colour class: ${bgClass}`)
  const channel = (i: number) => {
    const v = parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }
  const lum = 0.2126 * channel(0) + 0.7152 * channel(1) + 0.0722 * channel(2)
  return 1.05 / (lum + 0.05)
}

const cases = (name: string, config: Record<string, { color: string }>) =>
  Object.entries(config).map(([status, { color }]) => [name, status, color] as const)

describe('status badge fills', () => {
  it.each([
    ...cases('order', ORDER_STATUS_CONFIG),
    ...cases('order item', ORDER_ITEM_STATUS_CONFIG),
    ...cases('shopping list', SHOPPING_LIST_STATUS),
  ])('the white %s "%s" label reads at 4.5:1 on %s', (_name, _status, color) => {
    expect(whiteContrastOn(color)).toBeGreaterThanOrEqual(4.5)
  })
})
