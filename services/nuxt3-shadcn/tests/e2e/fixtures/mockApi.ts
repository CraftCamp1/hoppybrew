/**
 * Answer one list endpoint in the browser with a fixed list.
 *
 * Most specs use the real backend. These two helpers are for the cases where a
 * page has to show an exact, known list -- "1 of 3 recipes" after a search --
 * which a database shared with the other specs cannot promise.
 *
 * The matcher is the API path and nothing else. The helpers used to match
 * `**\/recipes*` and `**\/equipment*`, which also matched the PAGE at /recipes
 * and /profiles/equipment: the browser was handed the JSON fixture instead of
 * the app, and every test in those specs failed on a page of raw JSON (#247).
 * The API lives under /api/ only (#378), so an exact pathname cannot collide
 * with a page route. Everything else -- the app shell, the session check,
 * every other endpoint -- still goes to the server under test.
 */
import type { Page, Route } from '@playwright/test'
import { equipmentFixtures, recipeFixtures } from './testData'

const fulfillJson = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })

const apiPath = (pathname: string) => (url: URL) => url.pathname === pathname

/** `GET /api/recipes` answers with `recipeFixtures`. */
export const mockRecipeList = (page: Page) =>
  page.route(apiPath('/api/recipes'), (route) =>
    route.request().method() === 'GET'
      ? fulfillJson(route, recipeFixtures)
      : route.fallback()
  )

/**
 * `GET /api/equipment-profiles` answers with `equipmentFixtures`, and a `POST` is
 * accepted without reaching the database (the spec reads what was posted).
 */
export const mockEquipmentList = (page: Page) =>
  page.route(apiPath('/api/equipment-profiles'), (route) => {
    const method = route.request().method()
    if (method === 'GET') return fulfillJson(route, equipmentFixtures)
    if (method === 'POST') {
      return fulfillJson(
        route,
        { ...route.request().postDataJSON(), id: 9199 },
        201
      )
    }
    return route.fallback()
  })
