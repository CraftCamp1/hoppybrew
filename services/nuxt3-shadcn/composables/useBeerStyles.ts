/**
 * Beer Styles API composable
 * Provides methods for interacting with the beer styles management API
 */

import type {
  BeerStyle,
  StyleGuidelineSource,
  StyleCategory,
  BeerStyleSearchParams,
} from '~/types/beer-style'
import { requestApiJson, sendApiRequest } from '~/composables/useApi'

// Domain types live in types/beer-style.ts (single source of truth). Re-exported
// here so existing `import { ..., type BeerStyle } from '~/composables/useBeerStyles'`
// call sites keep working.
export type {
  BeerStyle,
  StyleGuidelineSource,
  StyleCategory,
  BeerStyleSearchParams,
}

export const useBeerStyles = () => {
  const api = useApi()
  const { buildUrl } = useApiConfig()

  /**
   * Get all beer styles with optional filters
   */
  const getStyles = async (params?: {
    guideline_source_id?: number
    category_id?: number
    is_custom?: boolean
    /** Only styles of this beverage type (lib/beverageTypes.ts). */
    beverage_type?: string
    limit?: number
    offset?: number
  }) => {
    const queryParams = new URLSearchParams()
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) {
          queryParams.append(key, String(value))
        }
      })
    }
    const endpoint = `/beer-styles${queryParams.toString() ? '?' + queryParams.toString() : ''}`
    return api.get<BeerStyle[]>(endpoint)
  }

  /**
   * Search beer styles with advanced criteria
   */
  const searchStyles = async (params: BeerStyleSearchParams) => {
    const queryParams = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined) {
        queryParams.append(key, String(value))
      }
    })
    const endpoint = `/beer-styles/search?${queryParams.toString()}`
    return api.get<BeerStyle[]>(endpoint)
  }

  /**
   * Get a specific beer style by ID
   */
  const getStyle = async (id: number) => {
    return api.get<BeerStyle>(`/beer-styles/${id}`)
  }

  /**
   * Create a new custom beer style
   */
  const createStyle = async (
    style: Omit<BeerStyle, 'id' | 'created_at' | 'updated_at'>
  ) => {
    return api.post<BeerStyle, typeof style>('/beer-styles', style)
  }

  /**
   * Update an existing custom beer style
   */
  const updateStyle = async (id: number, style: Partial<BeerStyle>) => {
    return api.put<BeerStyle, typeof style>(`/beer-styles/${id}`, style)
  }

  /**
   * Delete a custom beer style
   */
  const deleteStyle = async (id: number) => {
    return api.delete(`/beer-styles/${id}`)
  }

  /**
   * Get all style guideline sources
   */
  const getGuidelineSources = async (is_active?: boolean) => {
    const endpoint =
      is_active !== undefined
        ? `/style-guideline-sources?is_active=${is_active}`
        : '/style-guideline-sources'
    return api.get<StyleGuidelineSource[]>(endpoint)
  }

  /**
   * Get a specific guideline source
   */
  const getGuidelineSource = async (id: number) => {
    return api.get<StyleGuidelineSource>(`/style-guideline-sources/${id}`)
  }

  /**
   * Create a new guideline source
   */
  const createGuidelineSource = async (
    source: Omit<StyleGuidelineSource, 'id' | 'created_at' | 'updated_at'>
  ) => {
    return api.post<StyleGuidelineSource, typeof source>(
      '/style-guideline-sources',
      source
    )
  }

  /**
   * Get all style categories
   */
  const getCategories = async (params?: {
    guideline_source_id?: number
    parent_category_id?: number
  }) => {
    const queryParams = new URLSearchParams()
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) {
          queryParams.append(key, String(value))
        }
      })
    }
    const endpoint = `/style-categories${queryParams.toString() ? '?' + queryParams.toString() : ''}`
    return api.get<StyleCategory[]>(endpoint)
  }

  /**
   * Get a specific category
   */
  const getCategory = async (id: number) => {
    return api.get<StyleCategory>(`/style-categories/${id}`)
  }

  /**
   * Create a new category
   */
  const createCategory = async (category: Omit<StyleCategory, 'id'>) => {
    return api.post<StyleCategory, typeof category>(
      '/style-categories',
      category
    )
  }

  // -- Requests that reject instead of returning an error ref (#5) -----------
  //
  // Moved out of the style list and detail pages and the "Trigger Script"
  // button with the requests unchanged. They reject with an `ApiError` on a non-2xx answer
  // and with fetch's own error when there is no answer, which is what those
  // screens were written against; `getStyle` and friends above swallow both
  // into an `error` ref instead.

  /** Every style (up to 1000), for the style list page. */
  const fetchAllStyles = async () =>
    await requestApiJson<BeerStyle[]>(buildUrl('/beer-styles?limit=1000'), {
      method: 'GET',
      headers: { Accept: 'application/json' },
    })

  /** One style, for its detail page. */
  const fetchStyle = async (id: number | string) =>
    await requestApiJson<BeerStyle>(buildUrl(`/beer-styles/${id}`), {
      method: 'GET',
      headers: { Accept: 'application/json' },
    })

  /** Every guideline source, to name the one a style comes from. */
  const fetchGuidelineSources = async () =>
    await requestApiJson<StyleGuidelineSource[]>(
      buildUrl('/style-guideline-sources'),
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      }
    )

  /** Mark a style draft, verified or disputed (#45). Resolves the style. */
  const setFactCheck = async (
    id: number | string,
    status: 'draft' | 'verified' | 'disputed'
  ) =>
    await requestApiJson<BeerStyle>(buildUrl(`/beer-styles/${id}/fact-check`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    })

  /**
   * The latest refresh run (`queued`, `running`, `success` or `failed`), or
   * `null` when none has been started (#46).
   */
  const fetchRefreshStatus = async <T = unknown>() =>
    await requestApiJson<T | null>(buildUrl('/refresh-beer-styles/status'))

  /**
   * Import styles parsed from a CSV file in the browser:
   * `{ styles, source_name }`. The answer's body is not read.
   */
  const bulkImportStyles = async (body: Record<string, unknown>) => {
    await sendApiRequest(buildUrl('/beer-styles/bulk-import'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  /** Ask the backend to re-run its beer-style refresh script. */
  const refreshBeerStyles = async () =>
    await requestApiJson(buildUrl('/refresh-beer-styles'), {
      method: 'POST',
    })

  return {
    // Beer Styles
    getStyles,
    searchStyles,
    getStyle,
    createStyle,
    updateStyle,
    deleteStyle,

    // Guideline Sources
    getGuidelineSources,
    getGuidelineSource,
    createGuidelineSource,

    // Categories
    getCategories,
    getCategory,
    createCategory,

    // Rejecting requests (#5)
    fetchAllStyles,
    fetchStyle,
    fetchGuidelineSources,
    setFactCheck,
    refreshBeerStyles,
    fetchRefreshStatus,
    bulkImportStyles,
  }
}
