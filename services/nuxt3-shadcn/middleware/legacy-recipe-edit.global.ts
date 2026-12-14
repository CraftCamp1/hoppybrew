/**
 * `/recipes/{id}/edit` opens the recipe card's edit mode (#419).
 *
 * That path used to hold a second, lesser recipe editor -- its own card said
 * "This is a placeholder for the recipe editor" -- and it never rendered once.
 * It was a **child route** of `pages/recipes/[id].vue`, and that parent renders
 * no `<NuxtPage />`, so the URL showed the recipe detail page in *view* mode:
 *
 *     name:"recipes-id",      path:"/recipes/:id()"   <- parent, no <NuxtPage/>
 *     name:"recipes-id-edit", path:"edit"             <- child, never mounted
 *
 * Both of the recipe list's "Edit" controls pointed there, so neither opened an
 * editor. The detail page already has a full edit mode that edits the same
 * fields better, so the stub page is deleted rather than resurrected, and both
 * controls now link to `/recipes/{id}?edit=1` directly. This middleware is only
 * for what is already out there: an old bookmark, a browser history entry, a
 * link in a note. Without it that URL is a 404.
 *
 * **Why middleware rather than something closer to the page.** Two nearer
 * options were tried and measured on the preview first:
 *
 *   - a `navigateTo` in the page's `<script setup>`: the URL changed and then
 *     *nothing rendered at all*, because starting a navigation from a
 *     component's setup while the router is still resolving the navigation
 *     that is mounting it leaves the app with no page;
 *   - `definePageMeta({ middleware: [...] })` with an inline function: it never
 *     fired. Nuxt's page-meta scanner only hoists a static subset into the
 *     route record, and the built record came out as
 *     `{name, path, component}` with no `meta` at all.
 *
 * A global middleware is registered up front and runs before any component is
 * created, which is what a redirect needs. `auth.global.ts` is the same shape.
 *
 * `replace` so the Back button goes where the brewer came from rather than
 * bouncing off this route again.
 */

/** `/recipes/<id>/edit`, with the id captured and nothing after it. */
const LEGACY_EDIT_PATH = /^\/recipes\/([^/]+)\/edit\/?$/

export default defineNuxtRouteMiddleware((to) => {
  const match = LEGACY_EDIT_PATH.exec(to.path)
  if (!match) return

  return navigateTo(
    { path: `/recipes/${match[1]}`, query: { ...to.query, edit: '1' } },
    { replace: true }
  )
})
