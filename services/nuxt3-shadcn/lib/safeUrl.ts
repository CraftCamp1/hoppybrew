/**
 * The address an external link may point at, or `undefined` for no link
 * (release phase 4).
 *
 * Supplier sites, product pages, reference links and style sources are text
 * that came from a person or an import (a references XML file, a supplier
 * CSV, a scraped shop page). Vue binds whatever string it gets into `href`,
 * and a `javascript:` or `data:` address there runs script on the app's
 * origin, with the signed-in user's session, the moment it is clicked. So an
 * external link is only ever `http:` or `https:`.
 *
 * A bare host name (`shop.example`, `www.shop.example/hops`) is taken as
 * https: as an `href` it used to be a relative link to a page of this app
 * that does not exist. Anything else - other schemes, relative paths,
 * protocol-relative `//host` addresses - gives no link; the text can still
 * be shown.
 */

// Browsers delete ASCII tab and newline anywhere in a URL, and leading
// control characters and spaces, before they look at the scheme; so
// `java\tscript:` is `javascript:` to them. Judge the string they would.
const STRIPPED_ANYWHERE = /[\t\n\r]/g
// eslint-disable-next-line no-control-regex
const STRIPPED_AT_ENDS = /^[\u0000- ]+|[\u0000- ]+$/g

// A host name with at least one dot, optionally followed by a path: what
// people type into a "website" field without the scheme.
const BARE_HOST = /^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d+)?([/?#]|$)/i

export function safeExternalUrl(value: string | null | undefined): string | undefined {
  if (typeof value !== 'string') return undefined
  const text = value.replace(STRIPPED_AT_ENDS, '')
  if (!text) return undefined
  const judged = text.replace(STRIPPED_ANYWHERE, '')
  if (judged !== text) return undefined
  const candidate = BARE_HOST.test(text) ? `https://${text}` : text
  let parsed: URL
  try {
    parsed = new URL(candidate)
  } catch {
    return undefined
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return undefined
  return candidate
}
