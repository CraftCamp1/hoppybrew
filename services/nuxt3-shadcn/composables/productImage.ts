/**
 * Which picture a supplier product shows (#690).
 *
 * The scraper stores a copy of each product's picture in HoppyBrew itself
 * (`image_local_path`, served by `GET /supplier-products/{id}/image`), so the
 * catalogue still has pictures when a shop changes or removes its own. The
 * stored copy is preferred; the shop's `image_url` is the fallback, both when
 * nothing is stored yet and when the stored copy fails to load.
 */
import { useApiConfig } from '@/composables/useApiConfig'

/** What the choice needs from a product (or a grouped product). */
export interface ProductImageSource {
  id?: number | null
  image_url?: string | null
  image_local_path?: string | null
}

/**
 * The picture URL for `product`: its stored copy when there is one, else the
 * shop's picture, else null. The stored file's name (its hash) goes in the
 * query, so a new picture is a new URL and the browser cache never shows the
 * old one.
 */
export const productImageSrc = (
  product: ProductImageSource,
  buildUrl: (path: string) => string
): string | null => {
  if (product.id != null && product.image_local_path) {
    const version = (product.image_local_path.split('/').pop() || '').replace(/\.[a-z0-9]+$/i, '')
    return buildUrl(`/supplier-products/${product.id}/image?v=${encodeURIComponent(version)}`)
  }
  return product.image_url || null
}

/**
 * For an `<img @error>`: a stored copy that does not load falls back to the
 * shop's picture, once (a shop picture that fails too is left as it is).
 */
export const fallBackToShopImage = (event: Event, product: ProductImageSource): void => {
  const img = event.target as HTMLImageElement | null
  if (!img || !product.image_url) return
  if (img.dataset.fellBack === '1' || img.src === product.image_url) return
  img.dataset.fellBack = '1'
  img.src = product.image_url
}

/** A group (#134) shows the stored picture of one of its variants. */
export const groupImageSource = (group: {
  image_url?: string | null
  image_product_id?: number | null
  image_local_path?: string | null
}): ProductImageSource => ({
  id: group.image_product_id ?? null,
  image_url: group.image_url ?? null,
  image_local_path: group.image_local_path ?? null,
})

/** `productImageSrc` with the app's API base. */
export const useProductImage = () => {
  const { buildUrl } = useApiConfig()
  return {
    imageSrc: (product: ProductImageSource) => productImageSrc(product, buildUrl),
    onImageError: fallBackToShopImage,
  }
}
