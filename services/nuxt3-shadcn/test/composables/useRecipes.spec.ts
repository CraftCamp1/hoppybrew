import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useRecipes } from '@/composables/useRecipes'
import { useBatches } from '@/composables/useBatches'
import { specGlobals } from '../utils/specGlobals'

// Domain composables must expose SHARED reactive state: calling the composable
// twice has to return the very same refs so list/detail views read one cache
// instead of each call minting fresh empty state (issue #237).
describe('domain composable shared state', () => {
  beforeEach(() => {
    // Reset the keyed useState store between specs.
    specGlobals.clearNuxtState()
    // Minimal transport stub — these specs never hit the network.
    specGlobals.useApi = () => ({
      get: vi.fn(),
      post: vi.fn(),
      put: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    })
  })

  it('useRecipes returns the same reactive state across calls', () => {
    const a = useRecipes()
    const b = useRecipes()

    expect(a.recipes).toBe(b.recipes)
    expect(a.currentRecipe).toBe(b.currentRecipe)
    expect(a.loading).toBe(b.loading)
    expect(a.error).toBe(b.error)
  })

  it('useRecipes mutations are visible to every consumer (shared cache)', () => {
    const a = useRecipes()
    const b = useRecipes()

    a.recipes.value.push({ id: '1', name: 'Test IPA' } as any)

    expect(b.recipes.value).toHaveLength(1)
    expect(b.recipes.value[0].name).toBe('Test IPA')
  })

  it('useBatches returns the same reactive state across calls', () => {
    const a = useBatches()
    const b = useBatches()

    expect(a.batches).toBe(b.batches)
    expect(a.currentBatch).toBe(b.currentBatch)

    a.batches.value.push({ id: '9' } as any)
    expect(b.batches.value).toHaveLength(1)
  })
})
