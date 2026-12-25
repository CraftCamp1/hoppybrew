/**
 * The dated tastings of a batch, the latest first.
 *
 * Every caller with the same batch shares one list, so what is saved in the
 * tasting sheet is at once in the list behind it and on any other view of the
 * batch. `load()` reads it from the server; nothing is read before that.
 *
 *     const { tastings, latest, load } = useBatchTastings(() => props.batch.id)
 *     onMounted(load)
 */
import { computed, ref } from 'vue'
import { requestApiJson, sendApiRequest } from '@/composables/useApi'
import { errorMessage } from '@/lib/errors'
import { readTastings, type Tasting, type TastingPayload } from '@/lib/tastings'
import { tx } from '@/lib/translate'

// The number of the last request for each batch: an older answer that arrives
// late must not undo a newer one, whichever view asked for it.
const newest = new Map<string, number>()

export function useBatchTastings(batchId: () => number | string | null | undefined) {
  const { buildUrl } = useApiConfig()
  const store = useState<Record<string, Tasting[]>>('batches:tastings', () => ({}))
  const id = computed(() => String(batchId() ?? ''))

  const tastings = computed<readonly Tasting[]>(() => store.value[id.value] ?? [])
  const latest = computed<Tasting | null>(() => tastings.value[0] ?? null)
  /** The list is known: an empty one means there are no tastings. */
  const loaded = computed(() => id.value in store.value)
  /** Why the list could not be read, as a sentence; null when it was. */
  const loadError = ref<string | null>(null)

  async function load(): Promise<void> {
    const batch = id.value
    if (!batch) return
    const request = (newest.get(batch) ?? 0) + 1
    newest.set(batch, request)
    try {
      const body = await requestApiJson(buildUrl(`/batches/${batch}/tastings`))
      if (newest.get(batch) !== request) return
      store.value = { ...store.value, [batch]: readTastings(body) }
      loadError.value = null
    } catch (err) {
      if (newest.get(batch) === request) {
        loadError.value = errorMessage(err, tx('The tastings could not be loaded.'))
      }
    }
  }

  /** Add a tasting, or change the one with `tastingId`. Resolves why not, or null. */
  async function save(payload: TastingPayload, tastingId: number | null = null): Promise<string | null> {
    const batch = id.value
    const request = {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
    try {
      if (tastingId === null) {
        await sendApiRequest(buildUrl(`/batches/${batch}/tastings`), { ...request, method: 'POST' })
      } else {
        await sendApiRequest(buildUrl(`/batches/${batch}/tastings/${tastingId}`), { ...request, method: 'PUT' })
      }
    } catch (err) {
      return errorMessage(err, tx('The tasting was not saved.'))
    }
    await load()
    return null
  }

  /** Delete a tasting. Resolves why not, or null. */
  async function remove(tastingId: number): Promise<string | null> {
    try {
      await sendApiRequest(buildUrl(`/batches/${id.value}/tastings/${tastingId}`), { method: 'DELETE' })
    } catch (err) {
      return errorMessage(err, tx('The tasting was not deleted.'))
    }
    await load()
    return null
  }

  return { tastings, latest, loaded, loadError, load, save, remove }
}
