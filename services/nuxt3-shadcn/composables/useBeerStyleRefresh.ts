/**
 * "Refresh from Source" on the beer-style list (#46): queue a scraper run,
 * then poll its status every 3 s until it succeeds or fails.
 *
 * Extracted from pages/beer-styles/index.vue (#66). The poll stops when the
 * page unmounts.
 */
import { computed, onUnmounted, ref } from 'vue'
import { refusedAs } from '@/composables/useApi'
import { useBeerStyles } from '@/composables/useBeerStyles'
import { useToast } from '@/composables/useToast'
import { beerStyleRefreshSummary, type BeerStyleRefreshRun } from '@/composables/beerStyleList'
import { tx } from '@/lib/translate'

export const BEER_STYLE_REFRESH_POLL_MS = 3000

/**
 * `onFinished` runs once a run has ended (the page reloads its styles). After a
 * failed run too: one that could not download the beer styles has still
 * loaded the cider styles, which need no download.
 */
export function useBeerStyleRefresh(onFinished: () => Promise<void>) {
  const { fetchRefreshStatus: requestRefreshStatus, refreshBeerStyles } = useBeerStyles()
  const toast = useToast()

  const refreshRun = ref<BeerStyleRefreshRun | null>(null)
  const refreshSummary = computed(() => beerStyleRefreshSummary(refreshRun.value))
  const refreshing = ref(false)
  let refreshPoll: ReturnType<typeof setInterval> | null = null

  const refreshInProgress = computed(
    () =>
      refreshing.value ||
      refreshRun.value?.status === 'queued' ||
      refreshRun.value?.status === 'running'
  )

  async function fetchRefreshStatus() {
    try {
      // A refused request, and no answer at all, both mean no run to show.
      refreshRun.value = await requestRefreshStatus<BeerStyleRefreshRun>()
    } catch {
      refreshRun.value = null
    }
  }

  function stopRefreshPoll() {
    if (refreshPoll) {
      clearInterval(refreshPoll)
      refreshPoll = null
    }
  }

  function startRefreshPoll() {
    stopRefreshPoll()
    refreshPoll = setInterval(async () => {
      await fetchRefreshStatus()
      const s = refreshRun.value?.status
      if (s === 'success' || s === 'failed') {
        stopRefreshPoll()
        refreshing.value = false
        await onFinished()
      }
    }, BEER_STYLE_REFRESH_POLL_MS)
  }

  async function triggerRefresh() {
    if (refreshInProgress.value) return
    refreshing.value = true
    try {
      await refreshBeerStyles().catch(refusedAs(tx('Failed to queue refresh')))
      await fetchRefreshStatus()
      startRefreshPoll()
    } catch (e) {
      refreshing.value = false
      console.error('Beer style refresh failed to start:', e)
      toast.error(tx('Failed to start the style refresh'))
    }
  }

  onUnmounted(stopRefreshPoll)

  return {
    refreshRun,
    refreshSummary,
    refreshInProgress,
    fetchRefreshStatus,
    startRefreshPoll,
    stopRefreshPoll,
    triggerRefresh,
  }
}
