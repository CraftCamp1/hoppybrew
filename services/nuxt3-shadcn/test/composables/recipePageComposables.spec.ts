/**
 * The recipe page's stateful composables (#66), split out of
 * pages/recipes/[id]/index.vue: useRecipeStockLinks (the linked stock item of
 * every ingredient line, link / unlink / "create new"), useRecipeImageDialog
 * (photo or colour glass, and the dialog that sets the image) and
 * useRecipeDetail (Start Batch, Clone, Delete). The page-level specs in
 * test/pages/recipeDetail*.spec.ts cover the mode, the form and the snapshot.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from 'vitest'
import { defineComponent, h, nextTick, ref, type Ref } from 'vue'

import { useRecipeDetail } from '@/composables/useRecipeDetail'
import { useRecipeImageDialog } from '@/composables/useRecipeImageDialog'
import { useRecipes } from '@/composables/useRecipes'
import { useRecipeStockLinks } from '@/composables/useRecipeStockLinks'
import type { Recipe } from '@/types/recipe'
import { specGlobals } from '../utils/specGlobals'

const mocks = vi.hoisted(() => ({
  getStockItem: vi.fn(),
  hasAnyStockItem: vi.fn(),
  checkUploadSize: vi.fn(),
  startBatch: vi.fn(),
}))
vi.mock('@/composables/useInventory', () => ({
  useInventory: () => ({ getStockItem: mocks.getStockItem, hasAnyStockItem: mocks.hasAnyStockItem }),
}))
vi.mock('@/composables/useUploadLimits', () => ({
  useUploadLimits: () => ({ checkUploadSize: mocks.checkUploadSize }),
}))
vi.mock('@/composables/useBatches', () => ({
  useBatches: () => ({ startBatch: mocks.startBatch }),
}))

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

const recipeWithLines = (): Recipe =>
  ({
    id: '42',
    name: 'Citrus IPA',
    type: 'All Grain',
    batch_size: 20,
    boil_size: 26,
    boil_time: 60,
    efficiency: 72,
    brewer: 'Alice',
    fermentables: [
      { id: 1, name: 'Pale Ale Malt', stock_item_id: 11 },
      { id: 2, name: 'Munich Malt' },
    ],
    hops: [
      { id: 5, name: 'Magnum', stock_item_id: 14 },
      { id: 6, name: 'Citra' },
    ],
    yeasts: [{ id: 8, name: 'US-05', stock_item_id: 15 }],
    miscs: [{ id: 9, name: 'Irish Moss' }],
  }) as Recipe

type ToastFn = (message: string) => void
let toast: { success: Mock<ToastFn>; error: Mock<ToastFn> }
let navigateTo: ReturnType<typeof vi.fn>

beforeEach(() => {
  mocks.getStockItem.mockReset()
  mocks.getStockItem.mockImplementation(async (id: number) => ({ id, name: `Stock ${id}` }))
  mocks.hasAnyStockItem.mockReset()
  mocks.hasAnyStockItem.mockResolvedValue(false)
  mocks.checkUploadSize.mockReset()
  mocks.checkUploadSize.mockResolvedValue(null)
  mocks.startBatch.mockReset()
  toast = { success: vi.fn<ToastFn>(), error: vi.fn<ToastFn>() }
  navigateTo = vi.fn()
  vi.stubGlobal('navigateTo', navigateTo)
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useRecipeStockLinks', () => {
  const setup = (recipe: Ref<Recipe | null> = ref(recipeWithLines())) => {
    const linkIngredient = vi.fn().mockResolvedValue(undefined)
    const unlinkIngredient = vi.fn().mockResolvedValue(undefined)
    const links = withSetup(() =>
      useRecipeStockLinks({ recipeId: '42', recipe, linkIngredient, unlinkIngredient, toast })
    )
    return { recipe, links, linkIngredient, unlinkIngredient }
  }

  it('reads the stock item of every linked line: fermentables, hops, yeasts, then miscs', async () => {
    const { links } = setup()
    await links.refreshLinkedInventoryItems()

    expect(mocks.getStockItem.mock.calls.map((c) => c[0])).toEqual([11, 14, 15])
    expect([...links.linkedFermentables.value]).toEqual([[1, { id: 11, name: 'Stock 11' }]])
    expect([...links.linkedHops.value]).toEqual([[5, { id: 14, name: 'Stock 14' }]])
    expect([...links.linkedYeasts.value]).toEqual([[8, { id: 15, name: 'Stock 15' }]])
    expect(links.linkedMiscs.value.size).toBe(0)
  })

  it('leaves a line out when its stock item cannot be read', async () => {
    mocks.getStockItem.mockImplementation(async (id: number) => {
      if (id === 14) throw new Error('gone')
      return { id, name: `Stock ${id}` }
    })
    const { links } = setup()
    await links.refreshLinkedInventoryItems()

    expect(links.linkedHops.value.size).toBe(0)
    expect(links.linkedFermentables.value.size).toBe(1)
    expect(toast.error).not.toHaveBeenCalled()
  })

  describe('is there any stock to link to? (the "unlinked" badge)', () => {
    const unlinkedOnly = (): Recipe =>
      ({ ...recipeWithLines(), fermentables: [{ id: 2, name: 'Munich Malt' }], hops: [], yeasts: [], miscs: [] }) as Recipe

    it('is false on an install with no stock items, and asks only once', async () => {
      const { links } = setup(ref(unlinkedOnly()))
      expect(links.hasStock.value).toBe(false)
      await links.refreshLinkedInventoryItems()
      expect(links.hasStock.value).toBe(false)
      expect(mocks.hasAnyStockItem).toHaveBeenCalledTimes(1)
      mocks.hasAnyStockItem.mockResolvedValue(true)
      await links.refreshLinkedInventoryItems()
      expect(mocks.hasAnyStockItem).toHaveBeenCalledTimes(1)
    })

    it('is true when the install has a stock item', async () => {
      mocks.hasAnyStockItem.mockResolvedValue(true)
      const { links } = setup(ref(unlinkedOnly()))
      await links.refreshLinkedInventoryItems()
      expect(links.hasStock.value).toBe(true)
    })

    it('is true without asking when a line is linked already', async () => {
      const { links } = setup()
      await links.refreshLinkedInventoryItems()
      expect(links.hasStock.value).toBe(true)
      expect(mocks.hasAnyStockItem).not.toHaveBeenCalled()
    })

    it('stays false when the question fails, and asks again next time', async () => {
      mocks.hasAnyStockItem.mockRejectedValueOnce(new Error('offline'))
      const { links } = setup(ref(unlinkedOnly()))
      await links.refreshLinkedInventoryItems()
      expect(links.hasStock.value).toBe(false)
      mocks.hasAnyStockItem.mockResolvedValue(true)
      await links.refreshLinkedInventoryItems()
      expect(links.hasStock.value).toBe(true)
    })

    it('does not ask for a recipe with no ingredients', async () => {
      const { links } = setup(ref({ ...unlinkedOnly(), fermentables: [] } as Recipe))
      await links.refreshLinkedInventoryItems()
      expect(mocks.hasAnyStockItem).not.toHaveBeenCalled()
    })

    it('becomes true once a line is linked', async () => {
      const { links } = setup(ref(unlinkedOnly()))
      await links.refreshLinkedInventoryItems()
      await links.handleFermentableLink(2, 77)
      expect(links.hasStock.value).toBe(true)
    })
  })

  it('reads nothing while there is no recipe', async () => {
    const { links } = setup(ref(null))
    await links.refreshLinkedInventoryItems()
    expect(mocks.getStockItem).not.toHaveBeenCalled()
  })

  it.each([
    ['fermentable', 'fermentables', 2, 'handleFermentableLink', 'linkedFermentables'],
    ['hop', 'hops', 6, 'handleHopLink', 'linkedHops'],
    ['yeast', 'yeasts', 8, 'handleYeastLink', 'linkedYeasts'],
    ['misc', 'miscs', 9, 'handleMiscLink', 'linkedMiscs'],
  ] as const)('links a %s: the request, the line, then the linked item', async (kind, list, lineId, handler, map) => {
    const { recipe, links, linkIngredient } = setup()
    const before = links[map].value
    await links[handler](lineId, 77)

    expect(linkIngredient).toHaveBeenCalledWith('42', kind, lineId, 77)
    const line = (recipe.value![list] as Array<{ id?: number; stock_item_id?: number }>).find((l) => l.id === lineId)
    expect(line?.stock_item_id).toBe(77)
    expect(mocks.getStockItem).toHaveBeenCalledWith(77)
    expect(links[map].value.get(lineId)).toEqual({ id: 77, name: 'Stock 77' })
    // A new Map, so the block that shows it re-renders.
    expect(links[map].value).not.toBe(before)
  })

  it.each([
    ['fermentable', 'fermentables', 1, 'handleFermentableUnlink', 'linkedFermentables'],
    ['hop', 'hops', 5, 'handleHopUnlink', 'linkedHops'],
    ['yeast', 'yeasts', 8, 'handleYeastUnlink', 'linkedYeasts'],
  ] as const)('unlinks a %s: the request, the line, then the linked item', async (kind, list, lineId, handler, map) => {
    const { recipe, links, unlinkIngredient } = setup()
    await links.refreshLinkedInventoryItems()
    expect(links[map].value.has(lineId)).toBe(true)
    await links[handler](lineId)

    expect(unlinkIngredient).toHaveBeenCalledWith('42', kind, lineId)
    const line = (recipe.value![list] as Array<{ id?: number; stock_item_id?: number | null }>).find((l) => l.id === lineId)
    expect(line?.stock_item_id).toBeNull()
    expect(links[map].value.has(lineId)).toBe(false)
  })

  it('sends the request but changes nothing for a line the recipe does not have', async () => {
    const { links, linkIngredient } = setup()
    await links.handleHopLink(999, 77)
    expect(linkIngredient).toHaveBeenCalledWith('42', 'hop', 999, 77)
    expect(mocks.getStockItem).not.toHaveBeenCalled()
    expect(links.linkedHops.value.size).toBe(0)
  })

  it('does nothing for a kind the recipe has no lines of', async () => {
    const recipe = ref({ ...recipeWithLines(), miscs: undefined } as Recipe)
    const { links, linkIngredient, unlinkIngredient } = setup(recipe)
    await links.handleMiscLink(9, 77)
    await links.handleMiscUnlink(9)
    expect(linkIngredient).not.toHaveBeenCalled()
    expect(unlinkIngredient).not.toHaveBeenCalled()
  })

  it('toasts the server\'s sentence when a link is refused, and leaves the line alone', async () => {
    const { recipe, links, linkIngredient } = setup()
    linkIngredient.mockRejectedValue({ data: { detail: 'A brewed snapshot cannot be changed' }, message: 'HTTP 409' })
    await links.handleHopLink(6, 77)

    expect(toast.error).toHaveBeenCalledWith('A brewed snapshot cannot be changed')
    expect(console.error).toHaveBeenCalledWith('Failed to link hop:', expect.anything())
    expect(recipe.value!.hops![1].stock_item_id).toBeUndefined()
    expect(links.linkedHops.value.size).toBe(0)
  })

  it('falls back to the error message, then to a sentence naming the kind', async () => {
    const { links, linkIngredient, unlinkIngredient } = setup()
    linkIngredient.mockRejectedValueOnce(new Error('Network down'))
    await links.handleYeastLink(8, 77)
    expect(toast.error).toHaveBeenLastCalledWith('Network down')

    linkIngredient.mockRejectedValueOnce({})
    await links.handleMiscLink(9, 77)
    expect(toast.error).toHaveBeenLastCalledWith('Failed to link misc')

    unlinkIngredient.mockRejectedValueOnce({})
    await links.handleFermentableUnlink(1)
    expect(toast.error).toHaveBeenLastCalledWith('Failed to unlink fermentable')
    expect(console.error).toHaveBeenLastCalledWith('Failed to unlink fermentable:', expect.anything())
  })

  it('"create new" opens the inventory page for the kind, searching the line\'s name', () => {
    const { links } = setup()
    links.handleCreateNewFermentable({ name: 'Munich Malt' })
    links.handleCreateNewHop({ name: 'Citra' })
    links.handleCreateNewYeast({})
    links.handleCreateNewMisc({ name: 'Irish Moss' })

    expect(navigateTo.mock.calls.map((c) => c[0])).toEqual([
      { path: '/inventory/manage', query: { category: 'fermentable', search: 'Munich Malt' } },
      { path: '/inventory/manage', query: { category: 'hop', search: 'Citra' } },
      { path: '/inventory/manage', query: { category: 'yeast', search: '' } },
      { path: '/inventory/manage', query: { category: 'misc', search: 'Irish Moss' } },
    ])
  })
})

describe('useRecipeImageDialog', () => {
  const setup = (imageUrl?: string) => {
    const recipe = ref<Recipe | null>({ ...recipeWithLines(), image_url: imageUrl } as Recipe)
    const update = vi.fn(async (_id: string, data: Partial<Recipe>) => ({
      data: ref({ ...recipe.value!, ...data } as Recipe),
      error: ref<string | null>(null),
    }))
    const image = withSetup(() => useRecipeImageDialog({ recipe, update, toast }))
    return { recipe, update, image }
  }

  it('shows the photo for a URL that can resolve, the glass for one that cannot', () => {
    expect(setup('/uploads/recipes/42/a.jpg').image.hasCustomImage.value).toBe(true)
    const brewfather = setup('users/abc/images/recipes/a.jpg').image
    expect(brewfather.hasCustomImage.value).toBe(false)
    // Something is stored all the same, so the button reads "Change".
    expect(brewfather.hasStoredImageUrl.value).toBe(true)
    const none = setup(undefined).image
    expect(none.hasCustomImage.value).toBe(false)
    expect(none.hasStoredImageUrl.value).toBe(false)
  })

  it('falls back to the glass for a URL that failed to load, until another is saved', async () => {
    const { recipe, image } = setup('https://example.com/dead.jpg')
    expect(image.hasCustomImage.value).toBe(true)
    image.markImageFailed()
    expect(image.hasCustomImage.value).toBe(false)

    recipe.value = { ...recipe.value!, image_url: '/uploads/recipes/42/new.jpg' }
    await nextTick()
    expect(image.hasCustomImage.value).toBe(true)
    recipe.value = { ...recipe.value!, image_url: 'https://example.com/dead.jpg' }
    await nextTick()
    expect(image.hasCustomImage.value).toBe(false)
  })

  it('saves the typed URL, takes the answer and closes the dialog', async () => {
    const { recipe, update, image } = setup()
    image.imageDialogOpen.value = true
    image.imageUrlInput.value = 'https://example.com/a.jpg'
    const saving = image.onImageUrlSave()
    expect(image.imageSaving.value).toBe(true)
    await saving

    expect(update).toHaveBeenCalledWith('42', { image_url: 'https://example.com/a.jpg' })
    expect(recipe.value!.image_url).toBe('https://example.com/a.jpg')
    expect(image.imageSaving.value).toBe(false)
    expect(image.imageDialogOpen.value).toBe(false)
  })

  it('sends null for an empty box and for Remove Image, and empties the box', async () => {
    const { update, image } = setup('https://example.com/a.jpg')
    image.imageUrlInput.value = ''
    await image.onImageUrlSave()
    expect(update).toHaveBeenLastCalledWith('42', { image_url: null })

    image.imageUrlInput.value = 'typed and not saved'
    await image.removeImage()
    expect(update).toHaveBeenLastCalledWith('42', { image_url: null })
    expect(image.imageUrlInput.value).toBe('')
  })

  it('keeps the recipe as it was when the save is refused, and still closes the dialog', async () => {
    const { recipe, update, image } = setup('https://example.com/a.jpg')
    update.mockResolvedValueOnce({ data: null as never, error: ref<string | null>('Not enough permissions') })
    image.imageDialogOpen.value = true
    image.imageUrlInput.value = 'https://example.com/b.jpg'
    await image.onImageUrlSave()

    expect(recipe.value!.image_url).toBe('https://example.com/a.jpg')
    expect(image.imageUrlInput.value).toBe('https://example.com/b.jpg')
    expect(image.imageSaving.value).toBe(false)
    expect(image.imageDialogOpen.value).toBe(false)
  })

  it('does nothing without a recipe', async () => {
    const recipe = ref<Recipe | null>(null)
    const update = vi.fn()
    const image = withSetup(() => useRecipeImageDialog({ recipe, update, toast }))
    await image.removeImage()
    expect(update).not.toHaveBeenCalled()
    expect(image.hasCustomImage.value).toBe(false)
  })

  const fileEvent = (file?: File) => {
    const target = { files: file ? [file] : [], value: 'C:\\fakepath\\photo.png' }
    return { event: { target } as unknown as Event, target }
  }

  it('refuses a file over the limit before reading it, and clears the file box', async () => {
    mocks.checkUploadSize.mockResolvedValue('photo.png is 25 MB; the limit is 20 MB.')
    const { update, image } = setup()
    const { event, target } = fileEvent(new File(['x'], 'photo.png', { type: 'image/png' }))
    await image.onFileSelected(event)

    expect(mocks.checkUploadSize).toHaveBeenCalledWith(expect.any(File), 'attachment')
    expect(toast.error).toHaveBeenCalledWith('photo.png is 25 MB; the limit is 20 MB.')
    expect(target.value).toBe('')
    expect(update).not.toHaveBeenCalled()
  })

  it('saves an accepted file as a data: URL', async () => {
    const { update, image } = setup()
    const { event } = fileEvent(new File(['abc'], 'photo.png', { type: 'image/png' }))
    await image.onFileSelected(event)
    await vi.waitFor(() => expect(update).toHaveBeenCalled())

    expect(update).toHaveBeenCalledWith('42', { image_url: 'data:image/png;base64,YWJj' })
    await flushPromises()
    expect(image.imageUrlInput.value).toBe('data:image/png;base64,YWJj')
  })

  it('ignores a change event with no file', async () => {
    const { update, image } = setup()
    await image.onFileSelected(fileEvent().event)
    expect(mocks.checkUploadSize).not.toHaveBeenCalled()
    expect(update).not.toHaveBeenCalled()
  })
})

describe('useRecipeDetail', () => {
  let push: ReturnType<typeof vi.fn>
  let replace: ReturnType<typeof vi.fn>
  let fetchLog: Array<{ method: string; url: string }>
  let $fetch: ReturnType<typeof vi.fn>
  let currentUser: {
    isAdmin: Ref<boolean>
    readOnly: Ref<boolean>
    loaded: Ref<boolean>
    load: ReturnType<typeof vi.fn>
  }

  const setup = async (recipe: Record<string, unknown> | null = { ...recipeWithLines() }) => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown, init: RequestInit = {}) => {
        const url = String(input)
        fetchLog.push({ method: (init.method || 'GET').toUpperCase(), url })
        const found = recipe && url.endsWith('/recipes/42')
        return {
          ok: !!found,
          status: found ? 200 : 404,
          statusText: found ? 'OK' : 'Not Found',
          json: async () => (found ? recipe : { detail: 'Recipe not found' }),
        } as unknown as Response
      })
    )
    const detail = withSetup(() => useRecipeDetail())
    await flushPromises()
    await flushPromises()
    return detail
  }

  beforeEach(() => {
    push = vi.fn()
    replace = vi.fn()
    fetchLog = []
    $fetch = vi.fn()
    // A brewer, known already.
    currentUser = { isAdmin: ref(false), readOnly: ref(false), loaded: ref(true), load: vi.fn() }
    specGlobals.clearNuxtState?.()
    vi.stubGlobal('$fetch', $fetch)
    vi.stubGlobal('useRecipes', useRecipes)
    vi.stubGlobal('useRoute', () => ({ path: '/recipes/42', params: { id: '42' }, query: {} }))
    vi.stubGlobal('useRouter', () => ({ push, replace }))
    vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
    vi.stubGlobal('useCurrentUser', () => currentUser)
    vi.stubGlobal('useApiConfig', () => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => p,
      buildUrl: (p: string) => `/api${p}`,
    }))
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-12T12:00:00'))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('loads the recipe, fills the form and reads the linked stock items', async () => {
    const detail = await setup()

    expect(fetchLog).toEqual([{ method: 'GET', url: '/api/recipes/42' }])
    expect(detail.recipe.value?.name).toBe('Citrus IPA')
    expect(detail.form.value.name).toBe('Citrus IPA')
    expect(detail.isEditMode.value).toBe(false)
    expect(detail.isSnapshot.value).toBe(false)
    expect(mocks.getStockItem.mock.calls.map((c) => c[0])).toEqual([11, 14, 15])
    expect(detail.linkedHops.value.get(5)).toEqual({ id: 14, name: 'Stock 14' })
  })

  it('logs a failed load and leaves the page without a recipe', async () => {
    const detail = await setup(null)
    expect(detail.recipe.value).toBeNull()
    expect(console.error).toHaveBeenCalledWith('Failed to load recipe:', expect.anything())
    expect(mocks.getStockItem).not.toHaveBeenCalled()
  })

  it('Start Batch creates batch 1 of the recipe, brewed today, and opens it', async () => {
    mocks.startBatch.mockResolvedValue({ id: 31 })
    const detail = await setup()
    await detail.startBatchFromRecipe()

    expect(mocks.startBatch).toHaveBeenCalledWith({
      recipe_id: 42,
      batch_name: 'Citrus IPA - Batch 1',
      batch_number: 1,
      batch_size: 20,
      brewer: 'Alice',
      brew_date: '2026-12-12',
    })
    expect(push).toHaveBeenCalledWith('/batches/31')
  })

  it('Start Batch stays on the recipe and says why when the batch is refused (#638)', async () => {
    // What $fetch (ofetch) rejects with on a 403: the status and the body.
    for (const status of [403, 401]) {
      mocks.startBatch.mockRejectedValueOnce(
        Object.assign(new Error(`${status}`), {
          status,
          statusCode: status,
          data: { detail: 'Not enough permissions' },
        })
      )
    }
    const detail = await setup()
    await detail.startBatchFromRecipe()
    expect(toast.error).toHaveBeenLastCalledWith('Could not start a batch: Not enough permissions')
    await detail.startBatchFromRecipe()

    expect(push).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalledTimes(2)
  })

  it('Start Batch falls back to the pre-filled new-batch form when the batch fails otherwise', async () => {
    mocks.startBatch.mockRejectedValue(
      Object.assign(new Error('422'), { status: 422, statusCode: 422, data: { detail: [] } })
    )
    const detail = await setup()
    await detail.startBatchFromRecipe()

    expect(push).toHaveBeenCalledWith({
      path: '/batches/newBatch',
      query: {
        prefill: JSON.stringify({ recipe_id: '42', recipe_name: 'Citrus IPA', batch_size: 20, brewer: 'Alice' }),
      },
    })
  })

  it('asks who is signed in, and offers a writer the actions', async () => {
    const detail = await setup()
    expect(currentUser.load).toHaveBeenCalled()
    expect(detail.canWrite.value).toBe(true)
  })

  it('offers a viewer nothing to change, not even edit mode from ?edit=1 (#638)', async () => {
    currentUser.readOnly.value = true
    vi.stubGlobal('useRoute', () => ({ path: '/recipes/42', params: { id: '42' }, query: { edit: '1' } }))
    const detail = await setup()

    expect(detail.canWrite.value).toBe(false)
    expect(detail.isEditMode.value).toBe(false)
  })

  it('offers nothing until it knows who is signed in', async () => {
    currentUser.loaded.value = false
    const detail = await setup()
    expect(detail.canWrite.value).toBe(false)

    currentUser.loaded.value = true
    expect(detail.canWrite.value).toBe(true)
  })

  it('Clone copies the recipe, says so and opens the copy', async () => {
    $fetch.mockResolvedValue({ id: 77, name: 'Citrus IPA (Copy)' })
    const detail = await setup()
    await detail.cloneRecipe()

    expect($fetch).toHaveBeenCalledWith('/api/recipes/42/clone', { method: 'POST' })
    expect(toast.success).toHaveBeenCalledWith('Copied to "Citrus IPA (Copy)"')
    expect(push).toHaveBeenCalledWith('/recipes/77')
  })

  it('Clone toasts the reason when the copy is refused or comes back without an id', async () => {
    const detail = await setup()
    $fetch.mockRejectedValueOnce({ data: { detail: 'Not enough permissions' } })
    await detail.cloneRecipe()
    expect(toast.error).toHaveBeenLastCalledWith('Not enough permissions')

    $fetch.mockResolvedValueOnce({ name: 'No id' })
    await detail.cloneRecipe()
    expect(toast.error).toHaveBeenLastCalledWith('The copy came back without an id')
    expect(push).not.toHaveBeenCalled()
  })

  it('Delete sends the request, closes the dialog and goes back to the list', async () => {
    $fetch.mockResolvedValue(undefined)
    const detail = await setup()
    detail.deleteDialogOpen.value = true
    await detail.deleteRecipe()

    expect($fetch).toHaveBeenCalledWith('/api/recipes/42', { method: 'DELETE' })
    expect(detail.deleteDialogOpen.value).toBe(false)
    expect(push).toHaveBeenCalledWith('/recipes')
  })

  it('a refused Delete closes the dialog and stays on the page', async () => {
    $fetch.mockRejectedValue(new Error('403'))
    const detail = await setup()
    detail.deleteDialogOpen.value = true
    await detail.deleteRecipe()

    expect(detail.deleteDialogOpen.value).toBe(false)
    expect(push).not.toHaveBeenCalled()
  })

  it('names the batch of a brewed snapshot and says when it is still the plan', async () => {
    const detail = await setup({
      ...recipeWithLines(),
      is_batch: true,
      brewed_batch: { id: 31, batch_number: 3, batch_name: 'Citrus IPA - Batch 1', status: 'planning' },
    })
    expect(detail.isSnapshot.value).toBe(true)
    expect(detail.snapshotBatchLabel.value).toBe('#3 Citrus IPA - Batch 1')
    expect(detail.snapshotIsPlan.value).toBe(true)
    // A snapshot never enters edit mode.
    detail.toggleMode()
    expect(detail.isEditMode.value).toBe(false)
  })
})
