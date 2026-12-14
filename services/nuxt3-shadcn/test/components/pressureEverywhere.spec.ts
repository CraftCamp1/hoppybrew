/**
 * Every place a pressure is shown or typed says psi and bar (owner, 12 Dec
 * 2026: "both pressure types everywhere, psi and bar").
 *
 * The wording is `lib/pressure`'s, "10 psi (0.69 bar)" with the preferred
 * unit first, and each box takes either unit while storing the column's own
 * (a keg in psi, a gauge reading in bar).
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { ref } from 'vue'

import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import FermentationReadingsTable from '@/components/batch/FermentationReadingsTable.vue'
import FermentationReadingDialog from '@/components/batch/fermentation/FermentationReadingDialog.vue'
import PackagingForcedFields from '@/components/batch/packaging/PackagingForcedFields.vue'
import VesselTile from '@/components/dashboard/VesselTile.vue'
import type { DashboardVessel } from '@/composables/useDashboardSummary'
import EditProfilePage from '@/pages/profiles/fermentation/[id].vue'
import NewProfilePage from '@/pages/profiles/fermentation/new.vue'
import { emptyReadingForm, readingPayload } from '@/composables/fermentationTracker'
import { emptyPackagingRaw } from '@/composables/packagingSheet'
import { buildFermentationChartOptions } from '@/composables/fermentationSeries/chartOptions'
import { tooltipRows } from '@/composables/fermentationSeries/tooltip'

const profileApi = vi.hoisted(() => ({
  createProfile: vi.fn(),
  getProfile: vi.fn(),
  updateStep: vi.fn(),
}))
vi.mock('@/composables/useFermentationProfiles', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/composables/useFermentationProfiles')>()
  return {
    ...actual,
    useFermentationProfiles: () => ({
      ...actual.useFermentationProfiles(),
      createProfile: profileApi.createProfile,
      getProfile: profileApi.getProfile,
      updateStep: profileApi.updateStep,
    }),
  }
})
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ params: { id: '7' } }),
}))

vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const g = globalThis as unknown as {
  useState: (key: string, init: () => object) => { value: object }
  clearNuxtState: () => void
}
const preferBar = () => {
  g.useState('user-preferences', () => ({})).value = { pressureUnit: 'bar' }
}

afterEach(() => g.clearNuxtState())

const global = { stubs: { Icon: true, NuxtLink: true } }

describe('the readings table', () => {
  const reading = {
    id: 1,
    batch_id: 1,
    timestamp: '2026-12-09T08:00:00Z',
    gravity: 1.02,
    temperature: 18,
    ph: null as number | null,
    pressure_bar: 0.7,
    source: 'manual',
    device_id: null as number | null,
    excluded: false,
  }

  it('shows a gauge reading in psi and bar', () => {
    const w = mount(FermentationReadingsTable, {
      props: { batchId: 1, readings: [reading], deviceNames: {} },
      global,
    })
    expect(w.get('[data-testid="reading-pressure-cell"]').text()).toBe('10.2 psi (0.70 bar)')
  })

  it('puts bar first when preferred', () => {
    preferBar()
    const w = mount(FermentationReadingsTable, {
      props: { batchId: 1, readings: [reading], deviceNames: {} },
      global,
    })
    expect(w.get('[data-testid="reading-pressure-cell"]').text()).toBe('0.70 bar (10.2 psi)')
  })
})

describe('the reading dialog', () => {
  const mountDialog = (form = emptyReadingForm()) =>
    mount(FermentationReadingDialog, {
      props: {
        editingReading: null,
        fermenterRequired: false,
        feedingDevices: [],
        open: true,
        form,
      },
      global,
    })

  it('takes the gauge in psi and stores bar', async () => {
    const form = emptyReadingForm()
    const w = mountDialog(form)
    await w.get('[data-testid="reading-pressure"]').setValue('10')
    const emitted = w.emitted('update:form') ?? []
    const last = (emitted.at(-1)?.[0] ?? form) as ReturnType<typeof emptyReadingForm>
    expect(readingPayload(last, null).pressure_bar).toBe(0.6895)
  })

  it('takes the gauge in bar too, and shows psi under it', async () => {
    const form = { ...emptyReadingForm(), pressure_bar: '0.7' }
    const w = mountDialog(form)
    await w.get('[data-testid="pressure-unit-bar"]').trigger('click')
    expect((w.get('[data-testid="reading-pressure"]').element as HTMLInputElement).value).toBe('0.7')
    expect(w.get('[data-testid="pressure-other"]').text()).toBe('= 10.2 psi')
  })
})

describe('the packaging sheet, forced carbonation', () => {
  it('takes the keg pressure in bar and stores psi', async () => {
    const raw = emptyPackagingRaw()
    const w = mount(PackagingForcedFields, { props: { raw }, global })
    await w.get('[data-testid="pressure-unit-bar"]').trigger('click')
    await w.get('#pkg-psi').setValue('0.83')
    expect(raw.carb_pressure_psi).toBe(12.04)
  })

  it('stores an emptied box as empty, as the sheet expects', async () => {
    const raw = { ...emptyPackagingRaw(), carb_pressure_psi: 10.8 as number | '' }
    const w = mount(PackagingForcedFields, { props: { raw }, global })
    await w.get('#pkg-psi').setValue('')
    expect(raw.carb_pressure_psi).toBe('')
  })
})

describe('the packaging record', () => {
  it('says the keg pressure in psi and bar', () => {
    const w = mount(BatchMeasuredResults, {
      props: {
        batch: asBatch({ id: 11, status: 'packaging', carbonation_method: 'forced', carb_pressure_psi: 10.8, carb_temp_c: 4 }),
        section: 'packaging',
      },
      global,
    })
    expect(w.text()).toContain('10.8 psi (0.74 bar)')
  })
})

describe('the dashboard vessel tile', () => {
  it('says the last gauge reading in psi and bar', () => {
    const vessel: DashboardVessel = {
      device_id: 1,
      device_name: 'FermZilla A',
      device_type: 'ispindel',
      batch_id: 34,
      batch_name: 'Test batch',
      batch_status: 'fermenting',
      plan_status: 'in_progress',
      step: null,
      next_step: null,
      gravity: 1.02,
      gravity_at: '2026-12-08T11:55:00Z',
      temperature_c: 18,
      temperature_at: '2026-12-08T11:55:00Z',
      pressure_bar: 0.7,
      target_temperature_c: null,
      temperature_delta_c: null,
      og: null,
      og_source: null,
      attenuation_pct: null,
      abv_pct: null,
      battery_v: null,
      battery_low: false,
      last_seen_at: '2026-12-08T11:55:00Z',
      interval_s: 900,
      quiet: false,
      series: [],
    }
    const w = mount(VesselTile, { props: { vessel }, global })
    expect(w.get('[data-testid="vessel-pressure"]').text()).toBe('10.2 psi (0.70 bar)')
  })
})

describe('the fermentation chart', () => {
  const t = Date.parse('2026-12-09T08:00:00Z')
  const series = [
    { id: 'pressure:manual', name: 'Pressure', data: [[t, 0.7]], decimals: 2, suffix: ' bar' },
    { id: 'target-pressure', name: 'Target pressure', data: [[t - 1000, 0.83], [t + 1000, 0.83]], step: 'end', decimals: 2, suffix: ' bar' },
    { id: 'temperature:manual', name: 'Temperature', data: [[t, 18]], decimals: 1, suffix: ' °C' },
  ]

  it('says a pressure in the tooltip in psi and bar', () => {
    const rows = tooltipRows(series, t)
    expect(rows.map((r) => r.text)).toEqual(['10.2 psi (0.70 bar)', '12 psi (0.83 bar)', '18.0 °C'])
  })

  it('puts bar first in the tooltip when preferred', () => {
    const rows = tooltipRows(series, t, 'bar')
    expect(rows[0].text).toBe('0.70 bar (10.2 psi)')
  })

  const chartWith = (view: Record<string, unknown> = {}) =>
    buildFermentationChartOptions(
      [{ key: 'manual', name: 'Manual', deviceId: null, points: [{ time: t, gravity: null, temperature: null, ph: null, pressure: 0.7, abv: null, attenuation: null, readingId: 1 }] }],
      {},
      null,
      t,
      view
    ) as unknown as {
      yAxis: Array<{ id?: string; name?: string; axisLabel?: { formatter?: (value: number) => string } }>
    }

  it('names both units on the pressure axis, bar and psi on each tick', () => {
    const axis = chartWith().yAxis.find((a) => a.id === 'pressure-axis')
    expect(axis?.name).toBe('Pressure (bar / psi)')
    expect(axis?.axisLabel?.formatter?.(0.5)).toBe('0.5 / 7.3')
  })

  it('passes the preferred unit to the tooltip', () => {
    const options = chartWith({ pressureUnit: 'bar' }) as unknown as {
      tooltip: { formatter: (params: unknown) => string }
    }
    const html = options.tooltip.formatter([{ axisValue: t }])
    expect(html).toContain('0.70 bar (10.2 psi)')
  })
})

describe('the fermentation profile editor', () => {
  it('a new profile step takes its pressure in bar and stores psi', async () => {
    profileApi.createProfile.mockResolvedValue({ error: ref(null), data: ref({ id: 1 }) })
    const w = mount(NewProfilePage, { global, attachTo: document.body })
    await w.get('#name').setValue('Pressure ale')
    await w.get('#pressurized').trigger('click')
    const add = w.findAll('button').find((b) => b.text() === 'Add Step')!
    await add.trigger('click')
    await w.get('[data-testid="pressure-unit-bar"]').trigger('click')
    await w.get('#step-pressure-0').setValue('0.83')
    const save = w.findAll('button').filter((b) => /Create|Save/.test(b.text())).at(-1)!
    await save.trigger('click')
    await flushPromises()
    expect(profileApi.createProfile).toHaveBeenCalled()
    const sent = profileApi.createProfile.mock.calls.at(-1)![0]
    expect(sent.steps[0].pressure_psi).toBe(12.04)
    w.unmount()
  })

  it('an existing step shows psi and bar and saves a psi value on blur', async () => {
    profileApi.getProfile.mockResolvedValue({
      error: ref(null),
      data: ref({
        id: 7,
        name: 'Pressure ale',
        is_pressurized: true,
        is_template: false,
        steps: [{ id: 3, step_order: 1, name: 'Primary', step_type: 'primary', temperature: 18, duration_days: 4, ramp_days: 0, pressure_psi: '10.00' }],
      }),
    })
    profileApi.updateStep.mockResolvedValue({ error: ref(null), data: ref({}) })
    const w = mount(EditProfilePage, { global })
    await flushPromises()
    const input = w.get('#step-pressure-0')
    expect((input.element as HTMLInputElement).value).toBe('10')
    expect(w.text()).toContain('= 0.69 bar')
    await input.setValue('12')
    await input.trigger('blur')
    expect(profileApi.updateStep).toHaveBeenCalledWith(3, expect.objectContaining({ pressure_psi: 12 }), expect.anything())
  })
})
