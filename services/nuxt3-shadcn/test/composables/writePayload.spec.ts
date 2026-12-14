import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useApi } from '@/composables/useApi'
import { useFermentationProfiles } from '@/composables/useFermentationProfiles'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { WRITE_SCHEMA_KEYS, pickWriteFields } from '@/composables/writePayload'

/**
 * Since #430 every write endpoint refuses a key its schema does not declare.
 * The pages that save the row they fetched send it through `pickWriteFields`;
 * these tests hold that the fetched extras (id, timestamps, read-only
 * figures, nested rows) never reach the request, and that a real field is
 * never lost on the way. The lists themselves are held to the backend
 * schemas by `tests/test_endpoints/test_write_schema_extra_keys.py`.
 */

// A batch as GET /batches/{id} returns it, abridged to one of each kind.
const fetchedBatch = {
  id: 34,
  created_at: '2026-12-01T10:00:00',
  updated_at: '2026-12-02T10:00:00',
  owner_id: 1,
  owner: { id: 1, username: 'brewer' },
  recipe: { id: 12, name: 'Pale Ale' },
  recipe_id: 12,
  batch_name: 'Pale Ale',
  batch_number: 1,
  batch_size: 20,
  brewer: 'Brewer',
  brew_date: '2026-12-01',
  status: 'fermenting',
  equipment_id: 1,
  mash_profile_id: 2,
  water_profile_id: null as number | null,
  source_water_profile_id: 3,
  target_water_profile_id: 4,
  fermentation_profile_id: 5,
  yeast_calc_settings: { cells: 200 },
  inventory_hops: [{ id: 9 }],
  brewfather_data: { _id: 'x' },
  brew_day_state: { step: 3 },
  measured_og: 1.05,
  fermenter_volume_l: 23,
  taste_rating: 80,
  notes: 'Mashed in at 8',
}

describe('pickWriteFields', () => {
  it('takes only what POST /batches declares from a fetched batch', () => {
    const picked = pickWriteFields(fetchedBatch, 'BatchCreate')
    expect(Object.keys(picked).sort()).toEqual(
      [...WRITE_SCHEMA_KEYS.BatchCreate].sort()
    )
    expect(picked).not.toHaveProperty('id')
    expect(picked).not.toHaveProperty('owner')
    expect(picked).not.toHaveProperty('measured_og')
    expect(picked).not.toHaveProperty('notes')
    // Profiles and settings carry over to the copy, nulls included.
    expect(picked.fermentation_profile_id).toBe(5)
    expect(picked.water_profile_id).toBeNull()
    expect(picked.yeast_calc_settings).toEqual({ cells: 200 })
  })

  it('leaves out a key the row does not have, so a partial save stays partial', () => {
    expect(
      pickWriteFields({ id: 7, name: 'Primary' }, 'FermentationStepUpdate')
    ).toEqual({ name: 'Primary' })
  })

  it('drops the read-only measured figures from an equipment row', () => {
    const picked = pickWriteFields(
      {
        id: 1,
        name: 'Kettle',
        max_volume: 70,
        heat_profile: { ramp_c_per_min: 1.2 },
        measured_from_brews: { brews: 3 },
      },
      'EquipmentProfileBase'
    )
    expect(picked).toEqual({
      name: 'Kettle',
      max_volume: 70,
      heat_profile: { ramp_c_per_min: 1.2 },
    })
  })
})

const okJson = (body: unknown) =>
  vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(body),
  })

const sentBody = (fetchMock: ReturnType<typeof vi.fn>) =>
  JSON.parse(fetchMock.mock.calls[0][1].body as string)

describe('the composables that save a fetched row', () => {
  beforeEach(() => {
    vi.stubGlobal('useApiConfig', () => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    vi.stubGlobal('useApi', useApi)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('updateStep sends the step without its id, profile id or created_at', async () => {
    const fetchMock = okJson({})
    vi.stubGlobal('fetch', fetchMock)
    await useFermentationProfiles().updateStep(7, {
      id: 7,
      fermentation_profile_id: 2,
      created_at: '2026-12-01T10:00:00',
      step_order: 1,
      name: 'Primary',
      step_type: 'primary',
      temperature: 18,
      duration_days: 7,
      ramp_days: 0,
    })
    expect(fetchMock.mock.calls[0][0]).toContain('/fermentation-steps/7')
    expect(sentBody(fetchMock)).toEqual({
      step_order: 1,
      name: 'Primary',
      step_type: 'primary',
      temperature: 18,
      duration_days: 7,
      ramp_days: 0,
    })
  })

  it('updateSupplier and saveScraperConfig send only the update fields', async () => {
    const fetchMock = okJson({ id: 2 })
    vi.stubGlobal('fetch', fetchMock)
    const scraper = useSupplierScraper()

    await scraper.updateSupplier(2, {
      id: 2,
      name: 'Shop',
      website_url: 'https://shop.example.com',
      country_code: 'DK',
      currency: 'DKK',
      is_active: true,
      last_scraped_at: '2026-12-01T10:00:00',
      created_at: '2026-12-01T10:00:00',
      updated_at: '2026-12-01T10:00:00',
    } as any)
    expect(sentBody(fetchMock)).toEqual({
      name: 'Shop',
      website_url: 'https://shop.example.com',
      country_code: 'DK',
      currency: 'DKK',
      is_active: true,
    })

    fetchMock.mockClear()
    await scraper.saveScraperConfig(2, {
      id: 5,
      supplier_id: 2,
      scraper_type: 'generic',
      base_url: 'https://shop.example.com',
      rate_limit_seconds: 3,
      last_validated_at: null,
      created_at: '2026-12-01T10:00:00',
    } as any)
    expect(sentBody(fetchMock)).toEqual({
      scraper_type: 'generic',
      base_url: 'https://shop.example.com',
      rate_limit_seconds: 3,
    })
  })

  it('createScraperConfig sends the supplier id the create schema requires', async () => {
    const fetchMock = okJson({ id: 5 })
    vi.stubGlobal('fetch', fetchMock)
    await useSupplierScraper().createScraperConfig(2, {
      scraper_type: 'generic',
      base_url: 'https://shop.example.com',
    } as any)
    expect(sentBody(fetchMock)).toMatchObject({ supplier_id: 2 })
  })
})
