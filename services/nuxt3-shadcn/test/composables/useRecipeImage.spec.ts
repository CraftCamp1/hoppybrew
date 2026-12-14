/**
 * `isRenderableImageUrl` keeps a doomed URL out of an `<img src>` (#382, T10).
 *
 * The shapes below are the real ones: the `users/...` paths are copied from the
 * live install's `recipes.image_url` column (all 31 non-empty values there are
 * bare-relative paths of that shape), and the `data:image/...` one is what the
 * recipe image dialog writes when a file is picked.
 */

import { describe, expect, it } from 'vitest'

import { isRenderableImageUrl } from '@/composables/useRecipeImage'

describe('isRenderableImageUrl', () => {
  it('refuses the Brewfather storage paths that 404', () => {
    // Verbatim from the live dump (truncated ids), the shape on all 31 rows.
    for (const url of [
      'users/QU083H2SrlPM2CcJ7euSwZUaXly2/images/recipes/rjaRMBAKF3R8/x.jpeg',
      'users/wloJMgA5d7fUi5G5uubaqpsWDat2/images/recipes/AGfdk18REENz/y.jpeg',
      'users/mT8UDVwX1SPrifafaw1R7VPuxtI3/images/recipes/W8ECYbmZOPw2/z.jpeg',
    ]) {
      expect(isRenderableImageUrl(url), url).toBe(false)
    }
  })

  it('refuses a bare relative path generally, not just the users/ prefix', () => {
    for (const url of ['images/x.png', './x.png', '../x.png', 'x.jpeg']) {
      expect(isRenderableImageUrl(url), url).toBe(false)
    }
  })

  it('accepts a data: image URL, which needs no request at all', () => {
    expect(
      isRenderableImageUrl(
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB'
      )
    ).toBe(true)
    expect(isRenderableImageUrl('data:image/jpeg;base64,/9j/4AAQ')).toBe(true)
  })

  it('refuses a non-image data URL', () => {
    // Renders nothing in an `<img>`, and the file picker is `accept="image/*"`.
    expect(isRenderableImageUrl('data:text/html,<p>hi</p>')).toBe(false)
  })

  it('accepts a local upload served by this app', () => {
    expect(isRenderableImageUrl('/uploads/recipes/42/photo.jpg')).toBe(true)
    expect(isRenderableImageUrl('/api/recipes/42/attachments/7')).toBe(true)
  })

  it('accepts an absolute URL the brewer pasted into the dialog', () => {
    expect(isRenderableImageUrl('https://example.com/image.jpg')).toBe(true)
    expect(isRenderableImageUrl('http://example.com/image.jpg')).toBe(true)
    expect(isRenderableImageUrl('//example.com/image.jpg')).toBe(true)
  })

  it('refuses a root-relative path this app does not serve', () => {
    // Would hit the SPA fallback and come back as HTML, not an image.
    expect(isRenderableImageUrl('/users/abc/images/x.jpeg')).toBe(false)
    expect(isRenderableImageUrl('/x.png')).toBe(false)
  })

  it('refuses nothing-at-all', () => {
    for (const url of [null, undefined, '', '   ']) {
      expect(isRenderableImageUrl(url as any), String(url)).toBe(false)
    }
  })

  it('is case-insensitive about the scheme', () => {
    expect(isRenderableImageUrl('HTTPS://example.com/x.jpg')).toBe(true)
    expect(isRenderableImageUrl('DATA:IMAGE/PNG;base64,AAAA')).toBe(true)
  })
})
