/**
 * Only web addresses become links (release phase 4, M1).
 *
 * Supplier sites, product pages, reference links and style sources come from
 * people and from imports: a references XML file, a supplier CSV, a scraped
 * shop page. Vue puts whatever string it is given into `href`, and a
 * `javascript:` address there runs on the app's own origin when it is
 * clicked, with the signed-in user's session. `safeExternalUrl` is the one
 * gate every external link goes through.
 */
import { describe, expect, it } from 'vitest'

import { safeExternalUrl } from '@/lib/safeUrl'

describe('safeExternalUrl', () => {
  it.each([
    'https://shop.example/hops',
    'http://192.0.2.10:8080/notes',
    'HTTPS://Shop.Example/Path?q=1#x',
  ])('keeps a web address: %s', (url) => {
    expect(safeExternalUrl(url)).toBe(url)
  })

  it('trims the spaces a paste brings along', () => {
    expect(safeExternalUrl('  https://shop.example/  ')).toBe('https://shop.example/')
  })

  it('treats a bare host name as https, where it used to be a broken relative link', () => {
    expect(safeExternalUrl('shop.example')).toBe('https://shop.example')
    expect(safeExternalUrl('www.shop.example/beer/hops')).toBe('https://www.shop.example/beer/hops')
  })

  it.each([
    'javascript:alert(document.cookie)',
    'JaVaScRiPt:alert(1)',
    ' javascript:alert(1)',
    'java\tscript:alert(1)',
    'java\nscript:alert(1)',
    '\u0000javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:msgbox(1)',
    'file:///etc/passwd',
    'blob:https://shop.example/1234',
    'ftp://files.example/x',
    'mailto:someone@example.org',
  ])('refuses anything that is not http(s): %s', (url) => {
    expect(safeExternalUrl(url)).toBeUndefined()
  })

  it.each(['/recipes/1', '//evil.example/x', 'notes', '', '   '])(
    'refuses relative and protocol-relative addresses and empty strings: %j',
    (url) => {
      expect(safeExternalUrl(url)).toBeUndefined()
    },
  )

  it('refuses null and undefined', () => {
    expect(safeExternalUrl(null)).toBeUndefined()
    expect(safeExternalUrl(undefined)).toBeUndefined()
  })
})
