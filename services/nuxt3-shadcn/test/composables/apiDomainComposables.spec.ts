import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import {
  ApiError,
  onRefused,
  refusalText,
  refusedAs,
  requestApiJson,
  sendApiRequest,
  useApi,
} from '@/composables/useApi'
import { useApiConfig } from '@/composables/useApiConfig'
import { useBatches } from '@/composables/useBatches'
import { useBeerStyles } from '@/composables/useBeerStyles'
import { useDevices } from '@/composables/useDevices'
import { useEquipment } from '@/composables/useEquipment'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import { useHealth } from '@/composables/useHealth'
import { useHopSchedule } from '@/composables/useHopSchedule'
import { useImports } from '@/composables/useImports'
import { useInventory } from '@/composables/useInventory'
import { useMashProfiles } from '@/composables/useMashProfiles'
import { useNotifications } from '@/composables/useNotifications'
import { useRecipes } from '@/composables/useRecipes'
import { useReferences } from '@/composables/useReferences'
import { useSubstitutes } from '@/composables/useSubstitutes'
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import { useWaterProfiles } from '@/composables/useWaterProfiles'

/**
 * The requests moved out of components and pages into composables (#5).
 *
 * The move was meant to change nothing on the wire, so each function is
 * pinned to the request its call site used to send -- URL, method, headers,
 * body -- and to what it does with a refused answer. The real `useApiConfig`
 * builds the URLs (same-origin `/api` base), so a call site that wrote
 * `/api/x` and one that wrote `/x` are checked against the URL the browser
 * really asks for.
 */

const response = (body: unknown, status = 200, statusText = 'OK') => ({
  ok: status >= 200 && status < 300,
  status,
  statusText,
  json: () =>
    body === undefined ? Promise.reject(new SyntaxError('no body')) : Promise.resolve(body),
  blob: () => Promise.resolve(new Blob(['<references/>'])),
})

let fetchMock: ReturnType<typeof vi.fn>
const answer = (body: unknown, status = 200, statusText = 'OK') =>
  fetchMock.mockResolvedValue(response(body, status, statusText))

/** [url, init] of the one request that went out. */
const sent = () => {
  expect(fetchMock).toHaveBeenCalledTimes(1)
  return fetchMock.mock.calls[0] as [string, RequestInit | undefined]
}

const jsonHeaders = { 'Content-Type': 'application/json', Accept: 'application/json' }

beforeEach(() => {
  ;(globalThis as any).clearNuxtState?.()
  vi.stubGlobal('useRuntimeConfig', () => ({ public: { API_BASE_URL: '/api' } }))
  vi.stubGlobal('useApiConfig', useApiConfig)
  vi.stubGlobal('useApi', useApi)
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useApi request helpers', () => {
  it('passes the URL and init to fetch untouched and resolves the JSON', async () => {
    answer({ id: 1 })
    const init = { method: 'PATCH', headers: { 'X-Test': '1' }, body: '{}' }

    await expect(requestApiJson('/api/things/1', init)).resolves.toEqual({ id: 1 })
    expect(sent()).toEqual(['/api/things/1', init])
  })

  it('calls fetch with the URL alone when there is no init', async () => {
    answer([])
    await requestApiJson('/api/things')
    expect(fetchMock.mock.calls[0]).toEqual(['/api/things'])
  })

  it('sendApiRequest does not read a 2xx body', async () => {
    const res = response(undefined, 204, 'No Content')
    fetchMock.mockResolvedValue(res)
    await expect(sendApiRequest('/api/x', { method: 'DELETE' })).resolves.toBe(res)
  })

  it('rejects a non-2xx answer with an ApiError carrying status and body', async () => {
    answer({ detail: 'Name taken' }, 409, 'Conflict')

    const error = await requestApiJson('/api/x').catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 409,
      statusText: 'Conflict',
      body: { detail: 'Name taken' },
      message: 'Name taken',
    })
  })

  it('gives an ApiError an empty body and an HTTP message when the body is not JSON', async () => {
    answer(undefined, 502, 'Bad Gateway')

    const error = (await requestApiJson('/api/x').catch((e) => e)) as ApiError
    expect(error.body).toEqual({})
    expect(error.message).toBe('HTTP 502: Bad Gateway')
  })

  it('leaves a request that got no answer as fetch rejected it', async () => {
    const offline = new TypeError('Failed to fetch')
    fetchMock.mockRejectedValue(offline)
    await expect(requestApiJson('/api/x')).rejects.toBe(offline)
  })

  it('onRefused handles an ApiError and rethrows anything else', () => {
    const handler = onRefused(() => 'handled')
    expect(handler(new ApiError(500, 'Server Error', {}))).toBe('handled')
    const other = new TypeError('offline')
    expect(() => handler(other)).toThrow(other)
  })

  it('refusedAs turns a refusal into the caller sentence only', () => {
    expect(() => refusedAs('Style not found')(new ApiError(404, 'Not Found', {}))).toThrow(
      'Style not found'
    )
    const other = new TypeError('offline')
    expect(() => refusedAs('Style not found')(other)).toThrow(other)
  })

  it('refusalText reads detail, then the first validation message, then the status', () => {
    expect(refusalText(new ApiError(400, '', { detail: 'No topic' }))).toBe('No topic')
    expect(
      refusalText(new ApiError(422, '', { detail: [{ msg: 'bad url' }, { msg: 'x' }] }))
    ).toBe('bad url')
    expect(refusalText(new ApiError(500, '', {}))).toBe('Request failed (500)')
  })
})

/**
 * One row per fetch-based composable function: how to call it, the request it
 * must send, and what it resolves for a 2xx answer.
 */
type Row = {
  name: string
  call: () => Promise<unknown>
  url: string
  init?: RequestInit
  /** Checked instead of `init` for multipart bodies. */
  multipart?: boolean
  method?: string
  reply?: unknown
  resolves?: unknown
}

const rows = (): Row[] => [
  // useImports
  {
    name: 'useImports.importBeerXmlEntity',
    call: () => useImports().importBeerXmlEntity('/inventory/hops', { name: 'Saaz' }),
    url: '/api/inventory/hops',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Saaz' }),
    },
  },
  {
    name: 'useImports.listRecipes',
    call: () => useImports().listRecipes(),
    url: '/api/recipes',
    reply: [{ name: 'Pils' }],
    resolves: [{ name: 'Pils' }],
  },
  {
    name: 'useImports.createImportedRecipe',
    call: () => useImports().createImportedRecipe({ name: 'Pils' }),
    url: '/api/recipes',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Pils' }),
    },
  },
  {
    name: 'useImports.importBeerXmlFile',
    call: () => useImports().importBeerXmlFile('<RECIPES/>'),
    url: '/api/recipes/import/beerxml',
    multipart: true,
    method: 'POST',
    reply: { imported_count: 1 },
    resolves: { imported_count: 1 },
  },
  {
    name: 'useImports.importBrewfatherExport',
    call: () => useImports().importBrewfatherExport(new File(['{}'], 'export.json')),
    url: '/api/imports/brewfather',
    multipart: true,
    method: 'POST',
    reply: { message: 'ok' },
    resolves: { message: 'ok' },
  },
  // useBeerStyles
  {
    name: 'useBeerStyles.fetchStyle',
    call: () => useBeerStyles().fetchStyle('12'),
    url: '/api/beer-styles/12',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: { id: 12 },
    resolves: { id: 12 },
  },
  {
    name: 'useBeerStyles.fetchGuidelineSources',
    call: () => useBeerStyles().fetchGuidelineSources(),
    url: '/api/style-guideline-sources',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [],
    resolves: [],
  },
  {
    name: 'useBeerStyles.setFactCheck',
    call: () => useBeerStyles().setFactCheck(12, 'verified'),
    url: '/api/beer-styles/12/fact-check',
    init: {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: 'verified' }),
    },
    reply: { id: 12, fact_check_status: 'verified' },
    resolves: { id: 12, fact_check_status: 'verified' },
  },
  {
    name: 'useBeerStyles.fetchAllStyles',
    call: () => useBeerStyles().fetchAllStyles(),
    url: '/api/beer-styles?limit=1000',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [{ id: 1 }],
    resolves: [{ id: 1 }],
  },
  {
    name: 'useBeerStyles.fetchRefreshStatus',
    call: () => useBeerStyles().fetchRefreshStatus(),
    url: '/api/refresh-beer-styles/status',
    reply: { id: 3, status: 'running' },
    resolves: { id: 3, status: 'running' },
  },
  {
    name: 'useBeerStyles.bulkImportStyles',
    call: () =>
      useBeerStyles().bulkImportStyles({
        styles: [{ name: 'Pils', ebc_min: 4 }],
        source_name: 'CSV Import',
      }),
    url: '/api/beer-styles/bulk-import',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        styles: [{ name: 'Pils', ebc_min: 4 }],
        source_name: 'CSV Import',
      }),
    },
  },
  {
    name: 'useBeerStyles.refreshBeerStyles',
    call: () => useBeerStyles().refreshBeerStyles(),
    url: '/api/refresh-beer-styles',
    init: { method: 'POST' },
    reply: {},
  },
  // useEquipment
  {
    name: 'useEquipment.listEquipment',
    call: () => useEquipment().listEquipment(),
    url: '/api/equipment-profiles',
    reply: [{ id: 1 }],
    resolves: [{ id: 1 }],
  },
  {
    name: 'useEquipment.createEquipment',
    call: () => useEquipment().createEquipment({ name: 'Kettle' }),
    url: '/api/equipment-profiles',
    init: { method: 'POST', headers: jsonHeaders, body: JSON.stringify({ name: 'Kettle' }) },
  },
  {
    name: 'useEquipment.updateEquipment',
    call: () => useEquipment().updateEquipment('4', { name: 'Kettle' }),
    url: '/api/equipment-profiles/4',
    init: { method: 'PUT', headers: jsonHeaders, body: JSON.stringify({ name: 'Kettle' }) },
  },
  {
    name: 'useEquipment.listEquipmentProfiles',
    call: () => useEquipment().listEquipmentProfiles(),
    url: '/api/equipment-profiles',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [{ id: 1 }],
    resolves: [{ id: 1 }],
  },
  {
    name: 'useEquipment.updateEquipment (brew day heat profile)',
    call: () => useEquipment().updateEquipment(4, { heat_profile: { ramps: {} } }),
    url: '/api/equipment-profiles/4',
    init: {
      method: 'PUT',
      headers: jsonHeaders,
      body: JSON.stringify({ heat_profile: { ramps: {} } }),
    },
  },
  {
    name: 'useEquipment.deleteEquipment',
    call: () => useEquipment().deleteEquipment(4),
    url: '/api/equipment-profiles/4',
    init: { method: 'DELETE', headers: { Accept: 'application/json' } },
  },
  {
    name: 'useEquipment.getEquipment',
    call: () => useEquipment().getEquipment(4),
    url: '/api/equipment-profiles/4',
    reply: { id: 4, heat_profile: null },
    resolves: { id: 4, heat_profile: null },
  },
  // useReferences
  {
    name: 'useReferences.importReferencesXml',
    call: () => useReferences().importReferencesXml(new Blob(['<references/>'])),
    url: '/api/references/import',
    multipart: true,
    method: 'POST',
  },
  // useHealth
  {
    name: 'useHealth.pingHealth',
    call: () => useHealth().pingHealth(),
    url: '/api/health',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
  },
  // useFermentationReadings
  {
    name: 'useFermentationReadings.excludeReadings',
    call: () => useFermentationReadings().excludeReadings(34, { reading_ids: [1], excluded: true }),
    url: '/api/batches/34/fermentation/readings/exclude',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reading_ids: [1], excluded: true }),
    },
    reply: { count: 1 },
    resolves: { count: 1 },
  },
  {
    name: 'useFermentationReadings.deleteReadings',
    call: () => useFermentationReadings().deleteReadings(34, { reading_ids: [1, 2] }),
    url: '/api/batches/34/fermentation/readings/delete',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reading_ids: [1, 2] }),
    },
    reply: { count: 2 },
    resolves: { count: 2 },
  },
  // useFermentationReadings
  {
    name: 'useFermentationReadings.listReadings',
    call: () => useFermentationReadings().listReadings(34),
    url: '/api/batches/34/fermentation/readings',
    reply: [{ id: 1 }],
    resolves: [{ id: 1 }],
  },
  {
    name: 'useFermentationReadings.getChartData',
    call: () => useFermentationReadings().getChartData(34),
    url: '/api/batches/34/fermentation/chart-data',
    reply: { series: [] },
    resolves: { series: [] },
  },
  {
    name: 'useFermentationReadings.getFermentationPlan',
    call: () => useFermentationReadings().getFermentationPlan(34),
    url: '/api/batches/34/fermentation/plan',
    reply: { steps: [] },
    resolves: { steps: [] },
  },
  {
    name: 'useFermentationReadings.addReading',
    call: () =>
      useFermentationReadings().addReading(34, { gravity: 1.05, device_id: 2 }),
    url: '/api/batches/34/fermentation/readings',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gravity: 1.05, device_id: 2 }),
    },
  },
  {
    name: 'useFermentationReadings.updateReading',
    call: () => useFermentationReadings().updateReading(7, { gravity: 1.01, excluded: false }),
    url: '/api/fermentation/readings/7',
    init: {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gravity: 1.01, excluded: false }),
    },
  },
  {
    name: 'useFermentationReadings.deleteReading',
    call: () => useFermentationReadings().deleteReading(7),
    url: '/api/fermentation/readings/7',
    init: { method: 'DELETE' },
  },
  // useSupplierProducts
  {
    name: 'useSupplierProducts.searchSupplierProducts',
    call: () =>
      useSupplierProducts().searchSupplierProducts(
        new URLSearchParams({ limit: '30', search: 'saaz', category: 'hop' })
      ),
    url: '/api/supplier-products?limit=30&search=saaz&category=hop',
    reply: [],
    resolves: [],
  },
  {
    name: 'useSupplierProducts.getProductComparisons',
    call: () => useSupplierProducts().getProductComparisons(9),
    url: '/api/supplier-products/9/comparisons?limit=12',
    reply: [],
    resolves: [],
  },
  {
    name: 'useSupplierProducts.listCatalogProducts',
    call: () =>
      useSupplierProducts().listCatalogProducts(
        new URLSearchParams({ limit: '50', skip: '100', sort_by: 'name', sort_order: 'asc' })
      ),
    url: '/api/supplier-products?limit=50&skip=100&sort_by=name&sort_order=asc',
    reply: { products: [], total: 8000 },
    resolves: { products: [], total: 8000 },
  },
  {
    name: 'useSupplierProducts.getProductStats',
    call: () => useSupplierProducts().getProductStats(new URLSearchParams({ supplier_id: '3' })),
    url: '/api/supplier-products/stats?supplier_id=3',
    reply: { total: 2 },
    resolves: { total: 2 },
  },
  {
    name: 'useSupplierProducts.getProductStats (whole catalogue)',
    call: () => useSupplierProducts().getProductStats(new URLSearchParams()),
    url: '/api/supplier-products/stats',
    reply: { total: 2 },
  },
  {
    name: 'useSupplierProducts.getGroupedProducts',
    call: () => useSupplierProducts().getGroupedProducts(new URLSearchParams({ search: 'malt' })),
    url: '/api/supplier-products/grouped?search=malt',
    reply: { products: [] },
    resolves: { products: [] },
  },
  {
    name: 'useSupplierProducts.getGroupedProducts (no filters)',
    call: () => useSupplierProducts().getGroupedProducts(new URLSearchParams()),
    url: '/api/supplier-products/grouped',
    reply: { products: [] },
  },
  {
    name: 'useSupplierProducts.refreshMissingImages',
    call: () =>
      useSupplierProducts().refreshMissingImages(new URLSearchParams({ limit: '15' })),
    url: '/api/supplier-products/refresh-missing-images?limit=15',
    init: { method: 'POST' },
    reply: { updated: 3, remaining: 0 },
    resolves: { updated: 3, remaining: 0 },
  },
  {
    name: 'useSupplierProducts.searchSupplierProducts (inventory picker)',
    call: () =>
      useSupplierProducts().searchSupplierProducts(
        new URLSearchParams({ limit: '25', search: 'saaz', supplier_id: '3' })
      ),
    url: '/api/supplier-products?limit=25&search=saaz&supplier_id=3',
    reply: { products: [] },
    resolves: { products: [] },
  },
  {
    name: 'useSupplierProducts.setIngredientSourcing',
    call: () =>
      useSupplierProducts().setIngredientSourcing(34, {
        ingredient_type: 'hop',
        ingredient_name: 'Saaz',
        supplier_product_id: 9,
      }),
    url: '/api/batches/34/ingredient-sourcing',
    init: {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ingredient_type: 'hop',
        ingredient_name: 'Saaz',
        supplier_product_id: 9,
      }),
    },
  },
  {
    name: 'useSupplierProducts.addProductAlias',
    call: () =>
      useSupplierProducts().addProductAlias(9, {
        alias: 'Saaz',
        set_as_preferred_label: false,
      }),
    url: '/api/supplier-products/9/add-alias',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ alias: 'Saaz', set_as_preferred_label: false }),
    },
  },
  // useMashProfiles
  {
    name: 'useMashProfiles.getMashProfile',
    call: () => useMashProfiles().getMashProfile('5'),
    url: '/api/mash/5',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: { id: 5 },
    resolves: { id: 5 },
  },
  {
    name: 'useMashProfiles.getMashSteps',
    call: () => useMashProfiles().getMashSteps('5'),
    url: '/api/mash/5/steps',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [],
  },
  {
    name: 'useMashProfiles.listMashSteps',
    call: () => useMashProfiles().listMashSteps(5),
    url: '/api/mash/5/steps',
    reply: [{ step_temp: 67 }],
    resolves: [{ step_temp: 67 }],
  },
  {
    name: 'useMashProfiles.addMashStep (brew day ramp to boil)',
    call: () =>
      useMashProfiles().addMashStep(5, {
        name: 'Ramp to boil',
        type: 'Temperature',
        step_temp: 100,
        step_time: 0,
        ramp_time: 15,
      }),
    url: '/api/mash/5/steps',
    init: {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({
        name: 'Ramp to boil',
        type: 'Temperature',
        step_temp: 100,
        step_time: 0,
        ramp_time: 15,
      }),
    },
  },
  {
    name: 'useMashProfiles.addMashStep',
    call: () => useMashProfiles().addMashStep('5', { name: 'Rest', step_temp: 67 }),
    url: '/api/mash/5/steps',
    init: {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ name: 'Rest', step_temp: 67 }),
    },
  },
  {
    name: 'useMashProfiles.listMashTemplates',
    call: () => useMashProfiles().listMashTemplates(),
    url: '/api/mash/templates',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [],
  },
  // useWaterProfiles
  {
    name: 'useWaterProfiles.listWaterProfiles(source)',
    call: () => useWaterProfiles().listWaterProfiles('source'),
    url: '/api/water-profiles?profile_type=source',
    reply: [],
  },
  {
    name: 'useWaterProfiles.listWaterProfiles()',
    call: () => useWaterProfiles().listWaterProfiles(),
    url: '/api/water-profiles',
    reply: [],
  },
  {
    name: 'useWaterProfiles.getWaterProfile',
    call: () => useWaterProfiles().getWaterProfile(3),
    url: '/api/water-profiles/3',
    reply: { id: 3, bicarbonate: 120 },
    resolves: { id: 3, bicarbonate: 120 },
  },
  // useInventory
  {
    name: 'useInventory.listLibraryMiscs',
    call: () => useInventory().listLibraryMiscs(),
    url: '/api/library/miscs?active_only=true&limit=500',
    reply: [{ id: 1 }],
    resolves: [{ id: 1 }],
  },
  {
    name: 'useInventory.addBatchMisc',
    call: () => useInventory().addBatchMisc({ name: 'Campden', batch_id: 34 }),
    url: '/api/inventory/miscs',
    init: {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ name: 'Campden', batch_id: 34 }),
    },
  },
  // useNotifications
  {
    name: 'useNotifications.getNotificationSettings',
    call: () => useNotifications().getNotificationSettings(),
    url: '/api/notifications/settings',
    reply: { enabled: true },
    resolves: { enabled: true },
  },
  {
    name: 'useNotifications.saveNotificationSettings',
    call: () => useNotifications().saveNotificationSettings({ enabled: false }),
    url: '/api/notifications/settings',
    init: { method: 'PUT', headers: jsonHeaders, body: JSON.stringify({ enabled: false }) },
    reply: { enabled: false },
    resolves: { enabled: false },
  },
  {
    name: 'useNotifications.sendTestNotification',
    call: () => useNotifications().sendTestNotification(),
    url: '/api/notifications/test',
    init: { method: 'POST', headers: { Accept: 'application/json' } },
    reply: { sent: true, detail: 'HTTP 200' },
    resolves: { sent: true, detail: 'HTTP 200' },
  },
  {
    name: 'useNotifications.relayBrewAlarm',
    call: () =>
      useNotifications().relayBrewAlarm(34, {
        key: 'mash:complete',
        title: 'Mash complete',
        body: 'Start the sparge',
        run: '2026-12-10T08:00:00.000Z',
      }),
    url: '/api/batches/34/notifications/alarm',
    init: {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({
        key: 'mash:complete',
        title: 'Mash complete',
        body: 'Start the sparge',
        run: '2026-12-10T08:00:00.000Z',
      }),
    },
  },
  // useRecipes
  {
    name: 'useRecipes.listRecipes',
    call: () => useRecipes().listRecipes(),
    url: '/api/recipes',
    init: { method: 'GET', headers: { Accept: 'application/json' } },
    reply: [{ id: 1, name: 'Pils' }],
    resolves: [{ id: 1, name: 'Pils' }],
  },
  // useBatches
  {
    name: 'useBatches.createBatchFromForm',
    call: () =>
      useBatches().createBatchFromForm({ recipe_id: 42, batch_name: 'Pils - Batch 1' }),
    url: '/api/batches',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipe_id: 42, batch_name: 'Pils - Batch 1' }),
    },
    reply: { id: 77 },
    resolves: { id: 77 },
  },
  {
    name: 'useBatches.saveBrewDayState',
    call: () => useBatches().saveBrewDayState(34, { init: { mill: true } }),
    url: '/api/batches/34',
    init: {
      method: 'PUT',
      headers: jsonHeaders,
      body: JSON.stringify({ brew_day_state: { init: { mill: true } } }),
    },
  },
  // useHopSchedule
  {
    name: 'useHopSchedule.calculateHopSchedule',
    call: () =>
      useHopSchedule().calculateHopSchedule({
        hops: [{ name: 'Saaz', alpha_acid: 3.5, amount_g: 28, time_min: 60 }],
        batch_size_l: 20,
        boil_gravity: 1.05,
      }),
    url: '/api/calculators/hop-schedule',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        hops: [{ name: 'Saaz', alpha_acid: 3.5, amount_g: 28, time_min: 60 }],
        batch_size_l: 20,
        boil_gravity: 1.05,
      }),
    },
    reply: { total_ibu: 30 },
    resolves: { total_ibu: 30 },
  },
  {
    name: 'useHopSchedule.findHopSubstitutions',
    call: () => useHopSchedule().findHopSubstitutions({ hop_name: 'Saaz', alpha_acid: 3.5 }),
    url: '/api/calculators/hop-substitutions',
    init: {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hop_name: 'Saaz', alpha_acid: 3.5 }),
    },
    reply: { substitutes: [] },
    resolves: { substitutes: [] },
  },
  // useDevices
  {
    name: 'useDevices.listBatchDevices',
    call: () => useDevices().listBatchDevices(34),
    url: '/api/devices?batch_id=34',
    reply: [{ id: 2 }],
    resolves: [{ id: 2 }],
  },
  // useDevices (calibration)
  {
    name: 'useDevices.getCalibration',
    call: () => useDevices().getCalibration(3),
    url: '/api/devices/3/calibration',
    init: { method: 'GET', headers: jsonHeaders, body: undefined },
    reply: { device_id: 3, fit: null },
    resolves: { device_id: 3, fit: null },
  },
  {
    name: 'useDevices.saveCalibration',
    call: () => useDevices().saveCalibration(3, [{ angle: 50, gravity_sg: 1.06 }]),
    url: '/api/devices/3/calibration',
    init: {
      method: 'PUT',
      headers: jsonHeaders,
      body: JSON.stringify({ points: [{ angle: 50, gravity_sg: 1.06 }] }),
    },
    reply: { device_id: 3 },
  },
  {
    name: 'useDevices.applyCalibration',
    call: () => useDevices().applyCalibration(3, { batch_id: 34 }),
    url: '/api/devices/3/calibration/apply',
    init: { method: 'POST', headers: jsonHeaders, body: JSON.stringify({ batch_id: 34 }) },
    reply: { updated: 12 },
    resolves: { updated: 12 },
  },
]

describe.each(rows().map((row) => [row.name, row] as const))('%s', (_name, row) => {
  it('sends the request its call site sent', async () => {
    answer(row.reply ?? {})
    const result = await row.call()

    const [url, init] = sent()
    expect(url).toBe(row.url)
    if (row.multipart) {
      expect(init?.method).toBe(row.method)
      expect(init?.body).toBeInstanceOf(FormData)
      expect((init?.body as FormData).get('file')).toBeInstanceOf(Blob)
      // The browser writes the multipart boundary; no Content-Type of ours.
      expect(init?.headers).toBeUndefined()
    } else if (row.init) {
      expect(init).toEqual(row.init)
    } else {
      expect(fetchMock.mock.calls[0]).toHaveLength(1)
    }
    if ('resolves' in row) expect(result).toEqual(row.resolves)
  })

  it('rejects a refused request with an ApiError', async () => {
    answer({ detail: 'nope' }, 400, 'Bad Request')
    const error = (await row.call().catch((e: unknown) => e)) as ApiError
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(400)
    expect(error.body).toEqual({ detail: 'nope' })
  })
})

/**
 * The deletes that answer 204 with no body since #233. None of these may read
 * a body: `response()` with `undefined` makes `json()` reject, as a real 204
 * does.
 */
describe('deletes answered 204 No Content (#233)', () => {
  it('useFermentationReadings.deleteReading resolves without reading a body', async () => {
    answer(undefined, 204, 'No Content')
    await expect(useFermentationReadings().deleteReading(7)).resolves.toBeUndefined()
    expect(sent()).toEqual(['/api/fermentation/readings/7', { method: 'DELETE' }])
  })

  it('useDevices.deleteDevice resolves with no error and no data', async () => {
    answer(undefined, 204, 'No Content')
    const result = await useDevices().deleteDevice(3, { toastOnError: false })
    expect(sent()[0]).toBe('/api/devices/3')
    expect(sent()[1]?.method).toBe('DELETE')
    expect(result.error.value).toBeNull()
    expect(result.data.value).toBeNull()
  })

  it('useApi().delete on a water profile resolves with no error', async () => {
    answer(undefined, 204, 'No Content')
    const result = await useApi().delete('/water-profiles/5', { toastOnError: false })
    expect(sent()[0]).toBe('/api/water-profiles/5')
    expect(result.error.value).toBeNull()
  })

  // The next slice: batches, recipes, equipment, inventory ingredients, styles.
  it('useEquipment.deleteEquipment resolves without reading a body', async () => {
    answer(undefined, 204, 'No Content')
    await expect(useEquipment().deleteEquipment(4)).resolves.toBeUndefined()
    expect(sent()).toEqual([
      '/api/equipment-profiles/4',
      { method: 'DELETE', headers: { Accept: 'application/json' } },
    ])
  })

  it.each([
    ['useBatches.remove', () => useBatches().remove('7'), '/api/batches/7'],
    ['useRecipes.remove', () => useRecipes().remove('42'), '/api/recipes/42'],
  ])('%s reports success on a 204', async (_name, call, url) => {
    answer(undefined, 204, 'No Content')
    const result = await call()
    expect(sent()[0]).toBe(url)
    expect(sent()[1]?.method).toBe('DELETE')
    expect(result).toEqual({ success: true, error: null })
  })

  it.each([
    ['useInventory.removeHop', () => useInventory().removeHop('3'), '/api/inventory/hops/3'],
    [
      'useInventory.removeFermentable',
      () => useInventory().removeFermentable('3'),
      '/api/inventory/fermentables/3',
    ],
    ['useInventory.removeMisc', () => useInventory().removeMisc('3'), '/api/inventory/miscs/3'],
    ['useBeerStyles.deleteStyle', () => useBeerStyles().deleteStyle(9), '/api/beer-styles/9'],
    // Slice 5: inventory yeasts, the last of the four.
    ['useInventory.removeYeast', () => useInventory().removeYeast('3'), '/api/inventory/yeasts/3'],
  ])('%s resolves with no error and no data on a 204', async (_name, call, url) => {
    answer(undefined, 204, 'No Content')
    const result = await call()
    expect(sent()[0]).toBe(url)
    expect(sent()[1]?.method).toBe('DELETE')
    expect(result.error.value).toBeNull()
    expect(result.data.value).toBeNull()
  })
})

describe('useDevices.clearCalibration', () => {
  it('deletes, then reads back the state that is left, and resolves that', async () => {
    const left = { device_id: 3, fit: null, device_polynomial: '0.9+0.001*tilt' }
    fetchMock
      .mockResolvedValueOnce(response(undefined, 204, 'No Content'))
      .mockResolvedValueOnce(response(left))

    await expect(useDevices().clearCalibration(3)).resolves.toEqual(left)

    expect(fetchMock.mock.calls).toEqual([
      ['/api/devices/3/calibration', { method: 'DELETE', headers: jsonHeaders, body: undefined }],
      ['/api/devices/3/calibration', { method: 'GET', headers: jsonHeaders, body: undefined }],
    ])
  })

  it('rejects a refused delete with an ApiError and reads nothing back', async () => {
    answer({ detail: 'Device not found' }, 404, 'Not Found')
    const error = (await useDevices()
      .clearCalibration(3)
      .catch((e: unknown) => e)) as ApiError
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(404)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('useReferences.exportReferencesXml', () => {
  it('asks for XML and resolves the blob to download', async () => {
    answer({})
    const blob = await useReferences().exportReferencesXml()
    expect(sent()).toEqual([
      '/api/references/export',
      { method: 'GET', headers: { Accept: 'application/xml' } },
    ])
    expect(blob).toBeInstanceOf(Blob)
  })

  it('rejects a refused export with an ApiError', async () => {
    answer({}, 500, 'Server Error')
    await expect(useReferences().exportReferencesXml()).rejects.toBeInstanceOf(ApiError)
  })
})

describe('useImports multipart bodies', () => {
  it('uploads the selected BeerXML as selected-recipes.xml', async () => {
    answer({ imported_count: 1 })
    await useImports().importBeerXmlFile('<RECIPES/>')
    const file = (sent()[1]?.body as FormData).get('file') as File
    expect(file.name).toBe('selected-recipes.xml')
    expect(file.type).toBe('text/xml')
    expect(file.size).toBe('<RECIPES/>'.length)
  })

  it('resolves null when a 2xx import answer has no JSON body', async () => {
    answer(undefined)
    await expect(useImports().importBeerXmlFile('<RECIPES/>')).resolves.toBeNull()
  })
})

describe('useSupplierProducts pairing writes', () => {
  // Until #5 both resolved whatever the status, and the pairing dialog closed
  // on a refused save. A refusal now rejects with the server's message.
  it('rejects a refused pairing with the server message', async () => {
    answer(
      { detail: [{ loc: ['body', 'supplier_product_id'], msg: 'Input should be a valid integer' }] },
      422,
      'Unprocessable Entity'
    )
    const error = await useSupplierProducts()
      .setIngredientSourcing(34, {
        ingredient_type: 'hop',
        ingredient_name: 'Saaz',
        supplier_product_id: 9,
      })
      .catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).message).toBe(
      'Supplier product id: Input should be a valid integer'
    )
  })
})

describe('startBatch', () => {
  it('lives on useBatches, not useRecipes', () => {
    expect('startBatch' in useRecipes()).toBe(false)
    expect(typeof useBatches().startBatch).toBe('function')
  })
})

/** The `$fetch`-based ones keep ofetch's errors, so they are checked at `$fetch`. */
describe('$fetch-based requests', () => {
  let $fetchMock: ReturnType<typeof vi.fn>
  beforeEach(() => {
    $fetchMock = vi.fn().mockResolvedValue({ id: 7, name: 'Copy' })
    vi.stubGlobal('$fetch', $fetchMock)
  })

  it.each([
    ['useRecipes.deleteRecipe', () => useRecipes().deleteRecipe('42'), '/api/recipes/42', { method: 'DELETE' }],
    ['useRecipes.cloneRecipe', () => useRecipes().cloneRecipe('42'), '/api/recipes/42/clone', { method: 'POST' }],
    [
      'useRecipes.linkIngredient',
      () => useRecipes().linkIngredient('42', 'hop', 3, 11),
      '/api/recipes/42/ingredients/hop/3/link',
      { method: 'PUT', body: { stock_item_id: 11 } },
    ],
    [
      'useRecipes.unlinkIngredient',
      () => useRecipes().unlinkIngredient('42', 'misc', 3),
      '/api/recipes/42/ingredients/misc/3/link',
      { method: 'DELETE' },
    ],
    [
      'useBatches.startBatch',
      () => useBatches().startBatch({ recipe_id: 42 }),
      '/api/batches',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ recipe_id: 42 }),
      },
    ],
    ['useInventory.getStockItem', () => useInventory().getStockItem(11), '/api/inventory/items/11', undefined],
    [
      'useSubstitutes.listGroups',
      () => useSubstitutes().listGroups({ ingredient_type: 'hop' }),
      '/api/substitutes/groups',
      { params: { ingredient_type: 'hop' } },
    ],
    ['useSubstitutes.listManufacturers', () => useSubstitutes().listManufacturers(), '/api/substitutes/manufacturers', undefined],
    ['useSubstitutes.listEntries', () => useSubstitutes().listEntries(2), '/api/substitutes/groups/2/entries', undefined],
    [
      'useSubstitutes.createGroup',
      () => useSubstitutes().createGroup({ name: 'Pils malts' }),
      '/api/substitutes/groups',
      { method: 'POST', body: { name: 'Pils malts' } },
    ],
    [
      'useSubstitutes.addEntry',
      () => useSubstitutes().addEntry(2, { name: 'Weyermann Pils' }),
      '/api/substitutes/groups/2/entries',
      { method: 'POST', body: { name: 'Weyermann Pils' } },
    ],
    ['useSubstitutes.deleteGroup', () => useSubstitutes().deleteGroup(2), '/api/substitutes/groups/2', { method: 'DELETE' }],
    ['useSubstitutes.deleteEntry', () => useSubstitutes().deleteEntry(5), '/api/substitutes/entries/5', { method: 'DELETE' }],
  ] as const)('%s sends the request its call site sent', async (_name, call, url, init) => {
    await (call as () => Promise<unknown>)()
    expect($fetchMock).toHaveBeenCalledTimes(1)
    const args = $fetchMock.mock.calls[0]
    expect(args[0]).toBe(url)
    if (init === undefined) expect(args).toHaveLength(1)
    else expect(args[1]).toEqual(init)
  })

  it('passes ofetch errors through unchanged, data.detail included', async () => {
    const failure = Object.assign(new Error('[POST] 409'), { data: { detail: 'Name taken' } })
    $fetchMock.mockRejectedValue(failure)
    await expect(useRecipes().cloneRecipe('42')).rejects.toBe(failure)
    await expect(useSubstitutes().createGroup({})).rejects.toBe(failure)
  })
})
