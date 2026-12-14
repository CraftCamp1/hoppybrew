/**
 * Which `image_url` values the app can actually render (#382, option 2).
 *
 * 31 of the 70 recipes on the self-hosted install carry an `image_url` like
 * `users/<id>/images/recipes/<id>/<id>.jpeg` -- Brewfather storage paths that
 * arrived with the recipe import. The image files were never copied here, so
 * every one of them 404s: the browser shows a broken image, and the app log
 * fills with a miss per thumbnail on every list render.
 *
 * The fix is to decide **from the string alone** whether a URL can resolve, and
 * never put a failing one in an `<img src>`. That matters for more than
 * tidiness: the list renders a thumbnail per recipe, so a rule that needed a
 * request to decide would cost one request per image -- exactly the 404s being
 * removed. `isRenderableImageUrl` is a pure function over the string, so a
 * rejected URL costs nothing and logs nothing.
 *
 * `image_url` is never rewritten. The Brewfather path stays in the column
 * exactly as stored, so importing those photos later is still possible (option
 * 1 on #382, a decision for another day). New imports no longer store such a
 * path at all (`_image_url` in the backend's Brewfather importer), so this test
 * is what keeps the rows imported before that from showing a broken image.
 */

/** Paths this app serves itself. A recipe photo that lives here resolves. */
const LOCAL_PREFIXES = ['/uploads/', '/api/']

/**
 * True when `url` is something the browser can load without a guaranteed miss.
 *
 * Renderable:
 * - `data:image/...` -- what the recipe image dialog's "Upload from device"
 *   stores (the file is read into the column as base64). Renders with no
 *   request at all.
 * - `/uploads/...` or `/api/...` -- a local upload, served by this app.
 * - an absolute `http(s)://` URL -- what the same dialog's "Image URL" box
 *   invites the brewer to paste. Strictly not "a local upload", but it is a
 *   working feature and a deliberate act, so it is kept. The `@error` fallback
 *   on the `<img>` stays as the net for one of those going dead later.
 *
 * Everything else is refused, which in practice means a **bare relative path**
 * with no leading slash -- the 31 Brewfather rows, and the only shape of
 * `image_url` on the install that is not one of the three above. Such a path
 * can never resolve: the app serves no `users/` route, and resolving it
 * relative to `/recipes/42` asks for `/recipes/users/...`.
 */
export function isRenderableImageUrl(url: string | null | undefined): boolean {
  if (typeof url !== 'string') return false
  const trimmed = url.trim()
  if (!trimmed) return false

  const lower = trimmed.toLowerCase()

  // Only image data URLs. A `data:text/html` in an `<img>` renders nothing,
  // and the column is written by a file picker restricted to `image/*`.
  if (lower.startsWith('data:image/')) return true

  if (lower.startsWith('http://') || lower.startsWith('https://')) return true

  // A protocol-relative URL (`//host/path`) is an absolute URL too, and has to
  // be tested before the root-relative prefixes below -- `'//h/x'` starts with
  // a slash but is not a path on this host.
  if (trimmed.startsWith('//')) return true

  return LOCAL_PREFIXES.some((prefix) => trimmed.startsWith(prefix))
}

export function useRecipeImage() {
  return { isRenderableImageUrl }
}
