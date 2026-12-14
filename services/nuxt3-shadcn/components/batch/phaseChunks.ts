/**
 * The batch page's phases, each in a chunk of its own (#647).
 *
 * The batch page took every phase in one chunk, over Vite's 500 kB warning,
 * though a visit shows one phase: the fermentation tracker, brew day's
 * timers and the planning card's calculators were all fetched and parsed for
 * any of them. The page now loads them with `defineAsyncComponent`, and calls
 * `preloadBatchPhases` while it sets up -- alongside the batch's own request,
 * which the first paint waits for anyway -- so the phase on screen is not a
 * round trip later than it was.
 */
export const batchPhaseLoaders = {
  planning: () => import('@/components/batch/BatchPlanningPhase.vue'),
  brewing: () => import('@/components/batch/BatchBrewingPhase.vue'),
  fermenting: () => import('@/components/batch/BatchFermentationPhase.vue'),
  conditioning: () => import('@/components/batch/BatchConditioningPhase.vue'),
  packaging: () => import('@/components/batch/BatchPackagedPhase.vue'),
  complete: () => import('@/components/batch/BatchCompletedPhase.vue'),
}

/**
 * Start loading every phase. Settles when all have loaded or failed: a
 * failed preload is not an error here, as the phase's own load retries it
 * and that one shows.
 */
export function preloadBatchPhases(): Promise<unknown> {
  return Promise.allSettled(Object.values(batchPhaseLoaders).map((load) => load()))
}
