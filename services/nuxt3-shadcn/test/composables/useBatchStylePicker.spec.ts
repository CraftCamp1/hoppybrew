/**
 * Which style the planning card's style picker starts on (#239).
 *
 * The server sends `batch.recipe.style_id` (`BatchRecipeRef`). The picker also
 * reads a legacy `recipe.style`, a name or a `{ id }` object, that the server
 * no longer sends. Typing the batch showed that the `{ id }` fallback could
 * never work: scoring every style called `recipe.style.toLowerCase()` first,
 * which throws on an object, so the load failed and nothing was selected.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, ref } from 'vue'
import { useBatchStylePicker, type StylePickerBatch } from '@/composables/useBatchStylePicker'

const STYLES = [
  { id: 1, name: 'American IPA', guideline_source_id: 1, abv_min: 5.5, abv_max: 7.5 },
  { id: 2, name: 'Irish Red Ale', guideline_source_id: 1, abv_min: 3.8, abv_max: 5 },
  { id: 3, name: 'Dry Stout', guideline_source_id: 1, abv_min: 4, abv_max: 5 },
]

const answer = (body: unknown) =>
  ({ ok: true, json: async () => body }) as unknown as Response

const picker = (batch: StylePickerBatch) =>
  useBatchStylePicker(
    ref(batch),
    computed(() => ({ abv: 5, ibu: 20, og: 1.05, fg: 1.012, color: 20 })),
    () => {},
    (path) => `/api${path}`
  )

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      answer(url.includes('style-guideline-sources') ? [{ id: 1, name: 'BJCP', is_active: true }] : STYLES)
    )
  )
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the style the picker starts on', () => {
  it("is the recipe's stored style_id, as the server sends it", async () => {
    const p = picker({ recipe: { style_id: 3 } })
    await p.fetchStyles()
    expect(p.selectedStyle.value?.id).toBe(3)
  })

  it('is matched by name from a legacy style name', async () => {
    const p = picker({ recipe: { style: 'Irish Red' } })
    await p.fetchStyles()
    expect(p.selectedStyle.value?.id).toBe(2)
  })

  it('is the id of a legacy { id } style (the load used to throw on it)', async () => {
    const p = picker({ recipe: { style: { id: 2 } } })
    await p.fetchStyles()
    expect(p.allStyles.value).toHaveLength(3)
    expect(p.selectedStyle.value?.id).toBe(2)
  })

  it('is the best-scored style when the recipe names none', async () => {
    const p = picker({ recipe: {} })
    await p.fetchStyles()
    expect(p.allStyles.value).toHaveLength(3)
    expect(p.selectedStyle.value?.id).toBe(p.allStyles.value[0].id)
  })
})
