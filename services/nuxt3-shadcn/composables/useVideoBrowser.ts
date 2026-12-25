/**
 * The state of `/library/videos` (#560): the overview (sections, "Continue
 * watching", counts) and one page of the filtered list, with the filters
 * living in the URL.
 *
 * `route.query` is the single source of truth. Changing a filter writes the
 * URL (`router.replace`, or `push` for a page change so Back steps through
 * pages), and the watcher on the query loads the list. That one path is what
 * makes a shared link, a reload and the Back button all show the same thing.
 * Replies that arrive after a newer request are dropped (`useLatestRequest`).
 */
import { computed, ref, shallowRef, watch } from 'vue'
import { useLatestRequest } from '@/composables/useLatestRequest'
import {
  PAGE_SIZE,
  apiParamsFromFilters,
  filtersFromQuery,
  queryFromFilters,
  type VideoFilters,
} from '@/composables/videoLibraryQuery'
import { emptyOverview, useVideoLibrary, type VideoCard, type VideoOverview } from '@/composables/useVideoLibrary'
import { tx } from '@/lib/translate'

export const useVideoBrowser = () => {
  const route = useRoute()
  const router = useRouter()
  const library = useVideoLibrary()
  const latest = useLatestRequest()

  const filters = computed<VideoFilters>(() => filtersFromQuery(route.query as Record<string, unknown>))
  const overview = shallowRef<VideoOverview>(emptyOverview())
  const items = shallowRef<VideoCard[]>([])
  const total = ref(0)
  const loadingOverview = ref(true)
  const loadingList = ref(true)
  const error = ref<string | null>(null)

  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))

  const loadOverview = async () => {
    loadingOverview.value = true
    try {
      overview.value = await library.getOverview()
      error.value = null
    } catch (e) {
      error.value = e instanceof Error ? e.message : tx('Could not load the video library.')
    } finally {
      loadingOverview.value = false
    }
  }

  const loadList = async () => {
    loadingList.value = true
    try {
      const { value, stale, latest: newest } = await latest.run(() =>
        library.listVideos(apiParamsFromFilters(filters.value))
      )
      if (!stale) {
        items.value = value.items
        total.value = value.total
      }
      if (newest) loadingList.value = false
    } catch (e) {
      error.value = e instanceof Error ? e.message : tx('Could not load the videos.')
      loadingList.value = false
    }
  }

  const setFilters = (next: VideoFilters) => {
    const target = { path: route.path, query: queryFromFilters(next) }
    return next.page !== filters.value.page ? router.push(target) : router.replace(target)
  }

  const refresh = async () => {
    await Promise.all([loadOverview(), loadList()])
  }

  watch(
    () => JSON.stringify(queryFromFilters(filters.value)),
    () => loadList(),
    { immediate: true }
  )

  return {
    filters,
    overview,
    items,
    total,
    pageCount,
    loadingOverview,
    loadingList,
    error,
    loadOverview,
    setFilters,
    refresh,
  }
}
