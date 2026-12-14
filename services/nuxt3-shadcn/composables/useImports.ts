/**
 * Imports from other tools: BeerXML (recipes, and single entities such as hops
 * or yeasts) and a Brewfather export.
 *
 * Moved out of the import dialogs and pages (#5) with the requests unchanged:
 * the same URL, method, headers and body each call site sent. Failures reject
 * with an `ApiError` (see `useApi.ts`), which carries the status and the error
 * body, so every screen still words its message the way it did.
 *
 * File uploads are multipart and deliberately set no Content-Type header: the
 * browser has to write the boundary itself. The auth plugin adds the bearer
 * token, as for every request that goes through `fetch`.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'

export const useImports = () => {
  const { buildUrl } = useApiConfig()

  /**
   * POST one parsed BeerXML entity (a hop, a yeast, ...) to its collection.
   * `endpoint` comes from the entity description the dialog was opened with.
   */
  const importBeerXmlEntity = async (endpoint: string, item: unknown) => {
    await sendApiRequest(buildUrl(endpoint), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(item),
    })
  }

  /** Every recipe, for the import dialog's "already exists" check. */
  const listRecipes = async <T = unknown>() =>
    await requestApiJson<T[]>(buildUrl('/recipes'))

  /** Create one recipe parsed from BeerXML in the browser. */
  const createImportedRecipe = async (recipe: unknown) => {
    await sendApiRequest(buildUrl('/recipes'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(recipe),
    })
  }

  /**
   * Upload a BeerXML document for the backend to import.
   *
   * Resolves the import summary (`imported_count`, `skipped_count`,
   * `errors`), or `null` when a 2xx answer had no JSON body.
   */
  const importBeerXmlFile = async (xml: string) => {
    const body = new FormData()
    body.append(
      'file',
      new Blob([xml], { type: 'text/xml' }),
      'selected-recipes.xml'
    )
    const response = await sendApiRequest(
      buildUrl('/api/recipes/import/beerxml'),
      {
        method: 'POST',
        body,
      }
    )
    return await response.json().catch((): null => null)
  }

  /**
   * Upload a Brewfather export JSON file.
   *
   * Resolves the backend's `{ message, stats }`, or `null` when a 2xx answer
   * had no JSON body.
   */
  const importBrewfatherExport = async (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    const response = await sendApiRequest(buildUrl('/api/imports/brewfather'), {
      method: 'POST',
      body: formData,
    })
    return await response.json().catch((): null => null)
  }

  return {
    importBeerXmlEntity,
    listRecipes,
    createImportedRecipe,
    importBeerXmlFile,
    importBrewfatherExport,
  }
}
