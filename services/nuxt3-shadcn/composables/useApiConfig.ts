/**
 * Centralized API Configuration
 *
 * This composable provides a single source of truth for API configuration.
 * It handles environment detection and provides the correct API base URL
 * for different deployment scenarios (Docker, local development, production).
 *
 * Usage:
 *   const { apiBaseUrl, buildUrl } = useApiConfig()
 *   const response = await fetch(buildUrl('/recipes'))
 */

export const useApiConfig = () => {
  const config = useRuntimeConfig()

  /**
   * Get the API base URL from runtime config
   * Uses API_BASE_URL for client-side (browser) requests
   * Falls back to API_URL, then to localhost:8000 for local development
   */
  const getApiBaseUrl = (): string => {
    // Prefer API_BASE_URL for client-side requests (browser accessible URL)
    // Fall back to API_URL (may be internal Docker URL)
    const baseUrl = config.public.API_BASE_URL || config.public.API_URL || 'http://localhost:8000'
    // Remove trailing slash if present
    return baseUrl.endsWith('/') ? baseUrl.slice(0, -1) : baseUrl
  }

  const apiBaseUrl = getApiBaseUrl()

  /**
   * Normalize an endpoint path so it concatenates correctly with the base.
   *
   * Many call sites pass endpoints that already start with `/api/`; with a
   * same-origin base of `/api` that would produce `/api/api/...` (404). Strip a
   * single leading `/api` segment so both `/api/x` and `/x` resolve to the same
   * endpoint.
   *
   * The backend serves its routes under `/api` and nowhere else (#378), so the
   * prefix always has to come from the base: the default `/api`, or an
   * absolute URL that itself ends in `/api`. A base without it resolves every
   * call to a path the backend answers with 404.
   */
  const normalizePath = (path: string): string => {
    const withSlash = path.startsWith('/') ? path : `/${path}`
    return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
  }

  /**
   * Build a complete API URL from an endpoint path
   * @param path - API endpoint path (with or without leading slash)
   * @returns Complete URL to the API endpoint
   *
   * @example
   * buildUrl('/recipes')      // => '<base>/recipes'
   * buildUrl('/api/recipes')  // => '<base>/recipes'  (no double /api)
   */
  const buildUrl = (path: string): string => {
    return `${apiBaseUrl}${normalizePath(path)}`
  }

  /**
   * Check if the API is reachable
   * @returns Promise that resolves to true if API is healthy
   */
  const checkHealth = async (): Promise<boolean> => {
    try {
      const response = await fetch(buildUrl('/health'), {
        method: 'GET',
        headers: { Accept: 'application/json' },
      })
      return response.ok
    } catch (error) {
      console.error('API health check failed:', error)
      return false
    }
  }

  /**
   * Log current API configuration (useful for debugging)
   */
  const logConfig = () => {
    /* eslint-disable no-console -- intentional debug output, called by hand while debugging */
    console.group('🔧 API Configuration')
    console.log('Base URL:', apiBaseUrl)
    console.log('Runtime Config API_URL:', config.public.API_URL)
    console.log('Runtime Config API_BASE_URL:', config.public.API_BASE_URL)
    console.log('Environment:', process.env.NODE_ENV)
    console.groupEnd()
    /* eslint-enable no-console */
  }

  return {
    /** The configured API base URL */
    apiBaseUrl,
    /** Build a complete URL from a path */
    buildUrl,
    /** Normalize an endpoint path (strips a redundant leading /api) */
    normalizePath,
    /** Check if API is healthy and reachable */
    checkHealth,
    /** Log current configuration for debugging */
    logConfig,
  }
}
