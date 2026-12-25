/** Which shops deliver to the brewer, and the public list of shops to add. */
import type { Delivery } from '@/lib/makeItMine/types'

export interface DeliveringShop {
  country_code: string
  /** Country codes; null when nobody has said. */
  delivers_to?: string[] | null
  /** What a parcel to the brewer costs; null when nobody entered it. */
  delivery?: Delivery | null
}

/**
 * The countries a shop delivers to. Until somebody says, that is its own, and
 * the brewer's when they entered what a parcel to them costs.
 */
export function deliveryCountries(shop: DeliveringShop, home: string | null): string[] {
  if (shop.delivers_to) return shop.delivers_to
  const own = shop.country_code.trim().toUpperCase()
  return home && shop.delivery && home !== own ? [own, home] : [own]
}

/** Whether it delivers to the brewer. Without a country every shop counts. */
export const deliversTo = (shop: DeliveringShop, home: string | null): boolean =>
  !home || deliveryCountries(shop, home).includes(home)

/** One entry of the public list (`GET /shop-directory`). */
export interface ListedShop {
  name: string
  website_url: string
  country_code: string
  currency: string
  delivers_to: string[]
  /** What a parcel costs, by country, in the shop's currency. */
  delivery: Record<string, Delivery>
  checked: string | null
}

export interface ShopDirectory {
  status: 'fresh' | 'cached' | 'unavailable' | 'off'
  fetched_at: string | null
  shops: ListedShop[]
}

/** "shop.example" of any address of that shop; '' for something that is no address. */
export function shopHost(address: string): string {
  try {
    return new URL(address).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}

/** What to save for a shop taken from the list, for a brewer in `home`. */
export const supplierFrom = (shop: ListedShop, home: string) => ({
  name: shop.name,
  website_url: shop.website_url,
  country_code: shop.country_code,
  currency: shop.currency,
  delivers_to: shop.delivers_to,
  delivery: shop.delivery[home] ?? null,
  is_active: true,
})
