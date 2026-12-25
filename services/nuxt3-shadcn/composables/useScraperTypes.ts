/**
 * The scraper types this server can run: `GET /suppliers/scraper-types`.
 *
 * The backend's registry lists its built-in types and the ones its plugins
 * add (services/backend/modules/plugins.py), so the "Scraper Type" list of
 * the Configure Scraper dialog follows the server instead of a hard-coded
 * list: a plugin's scraper appears without rebuilding the frontend.
 */
import { ref } from 'vue'
import { ApiError, requestApiJson } from '@/composables/useApi'
import { tx } from '@/lib/translate'

export interface ScraperTypeDefaults {
  base_url?: string
  rate_limit_seconds?: number
}

export interface ScraperTypeOption {
  name: string
  label: string
  /** `catalogue`: a whole-catalogue scraper; `page`: an older page scraper. */
  kind: string
  default_config: ScraperTypeDefaults
  /** Website hosts (without `www.`) whose suppliers get this type. */
  hosts: string[]
  /** `built-in`, or the name of the plugin that added it. */
  source: string
}

const hostOf = (url: string | null | undefined): string => {
  if (!url) return ''
  try {
    const host = new URL(url.includes('//') ? url : `https://${url}`).hostname.toLowerCase()
    return host.startsWith('www.') ? host.slice(4) : host
  } catch {
    return ''
  }
}

/** The type whose hosts include this website's host, if any. */
export const scraperTypeForUrl = (
  types: readonly ScraperTypeOption[],
  url: string | null | undefined
): ScraperTypeOption | undefined => {
  const host = hostOf(url)
  if (!host) return undefined
  return types.find(type =>
    type.hosts.some(known => host === known || host.endsWith(`.${known}`))
  )
}

/** The label to show for a type name, including one this server lacks. */
export const scraperTypeLabel = (
  types: readonly ScraperTypeOption[],
  name: string | null | undefined
): string => {
  if (!name) return ''
  return types.find(type => type.name === name)?.label ?? tx('{0} (not available on this server)', [name])
}

export const useScraperTypes = () => {
  const { buildUrl } = useApiConfig()
  const scraperTypes = ref<ScraperTypeOption[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const loadScraperTypes = async () => {
    loading.value = true
    error.value = null
    try {
      scraperTypes.value = await requestApiJson<ScraperTypeOption[]>(
        buildUrl('/suppliers/scraper-types'),
        { headers: { Accept: 'application/json' } }
      )
    } catch (e) {
      error.value =
        e instanceof ApiError
          ? tx('Could not load the scraper types ({0})', [e.status])
          : tx('Could not load the scraper types')
    } finally {
      loading.value = false
    }
  }

  return { scraperTypes, loading, error, loadScraperTypes }
}
