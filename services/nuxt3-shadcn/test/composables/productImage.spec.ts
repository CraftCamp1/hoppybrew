import { describe, expect, it } from 'vitest'
import { fallBackToShopImage, groupImageSource, productImageSrc } from '@/composables/productImage'

const buildUrl = (path: string) => `http://api.test${path}`

describe('productImageSrc (#690)', () => {
  it('prefers the stored copy, versioned by its file name', () => {
    expect(productImageSrc({
      id: 12,
      image_url: 'https://shop.example/a.jpg',
      image_local_path: 'products/3/0a1b2c.webp',
    }, buildUrl)).toBe('http://api.test/supplier-products/12/image?v=0a1b2c')
  })

  it("falls back to the shop's picture, then to nothing", () => {
    expect(productImageSrc({ id: 12, image_url: 'https://shop.example/a.jpg', image_local_path: null }, buildUrl))
      .toBe('https://shop.example/a.jpg')
    expect(productImageSrc({ id: 12, image_url: null, image_local_path: null }, buildUrl)).toBeNull()
    expect(productImageSrc({ image_url: '', image_local_path: 'products/3/x.webp' }, buildUrl)).toBeNull()
  })

  it("shows a group's stored picture by the variant that has it", () => {
    expect(productImageSrc(groupImageSource({
      image_url: 'https://shop.example/a.jpg',
      image_product_id: 40,
      image_local_path: 'products/3/ff.webp',
    }), buildUrl)).toBe('http://api.test/supplier-products/40/image?v=ff')
    expect(productImageSrc(groupImageSource({ image_url: 'https://shop.example/a.jpg' }), buildUrl))
      .toBe('https://shop.example/a.jpg')
  })
})

describe('fallBackToShopImage', () => {
  const failing = (src: string) => {
    const img = document.createElement('img')
    img.src = src
    return { img, event: { target: img } as unknown as Event }
  }

  it("swaps a stored copy that fails for the shop's picture, once", () => {
    const { img, event } = failing('http://api.test/supplier-products/12/image?v=a')
    const product = { id: 12, image_url: 'https://shop.example/a.jpg', image_local_path: 'products/3/a.webp' }
    fallBackToShopImage(event, product)
    expect(img.src).toBe('https://shop.example/a.jpg')
    img.src = 'https://shop.example/other.jpg'
    fallBackToShopImage(event, product)
    expect(img.src).toBe('https://shop.example/other.jpg')
  })

  it('leaves a picture alone when there is no shop picture', () => {
    const { img, event } = failing('http://api.test/supplier-products/12/image?v=a')
    fallBackToShopImage(event, { id: 12, image_url: null, image_local_path: 'products/3/a.webp' })
    expect(img.src).toBe('http://api.test/supplier-products/12/image?v=a')
  })
})
