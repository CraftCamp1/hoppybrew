/**
 * The packaging sheet's pure rules (#66), split out of
 * BatchPackagingSheet.vue. The sheet's own spec drives them through the real
 * request path; these pin the edges one function at a time.
 */
import { describe, it, expect, afterEach, vi } from 'vitest'
import {
  PACKAGING_CARBONATION_CHOICES,
  emptyPackagingForm,
  emptyPackagingRaw,
  packagingAddDays,
  packagingApplyPreset,
  packagingCo2Request,
  packagingDateValue,
  packagingFormFromBatch,
  packagingInputValue,
  packagingKegFill,
  packagingKegIsFilled,
  packagingKegOverfull,
  packagingKegResize,
  packagingKegsFromBatch,
  packagingKegsPayload,
  packagingKegsSummary,
  packagingKegsTotal,
  packagingNewKeg,
  packagingNumber,
  packagingPayload,
  packagingReadyHint,
  packagingSuggestedReadyDate,
  packagingToday,
  packagingTotalFromKegs,
  type PackagingKegRow,
} from '@/composables/packagingSheet'

const form = (over: Partial<ReturnType<typeof emptyPackagingForm>> = {}) => ({
  ...emptyPackagingForm(),
  ...over,
})
const raw = (over: Partial<ReturnType<typeof emptyPackagingRaw>> = {}) => ({
  ...emptyPackagingRaw(),
  ...over,
})

afterEach(() => {
  vi.useRealTimers()
})

describe('packaging number boxes', () => {
  it('keeps an empty box apart from 0', () => {
    // What `v-model` leaves in a type="number" box (#587): a number, or "".
    expect(packagingNumber('')).toBeNull()
    expect(packagingNumber(0)).toBe(0)
    expect(packagingNumber(19.5)).toBe(19.5)
    expect(packagingNumber(Number.NaN)).toBeNull()
    expect(packagingNumber(null)).toBeNull()
    expect(packagingNumber(undefined)).toBeNull()
  })

  it('still reads text, which Vue leaves in place when it cannot parse it', () => {
    expect(packagingNumber('   ')).toBeNull()
    expect(packagingNumber('0')).toBe(0)
    expect(packagingNumber('19.5')).toBe(19.5)
    expect(packagingNumber('1e')).toBeNull()
  })

  it('shows a stored null as an empty box and a number as a number', () => {
    expect(packagingInputValue(null)).toBe('')
    expect(packagingInputValue(undefined)).toBe('')
    expect(packagingInputValue(0)).toBe(0)
    expect(packagingInputValue(5.6)).toBe(5.6)
    // A column that comes back as text still fills the box as a number.
    expect(packagingInputValue('5.6')).toBe(5.6)
    expect(packagingInputValue('not a number')).toBe('')
    expect(packagingInputValue({})).toBe('')
  })

  it('cuts a date-time down to the date input format', () => {
    expect(packagingDateValue('2021-12-27T00:00:00Z')).toBe('2021-12-27')
    expect(packagingDateValue('2021-12-27')).toBe('2021-12-27')
    expect(packagingDateValue(null)).toBe('')
  })
})

describe('packaging dates', () => {
  it('gives today in the local zone', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 0, 5, 23, 30))
    expect(packagingToday()).toBe('2026-01-05')
  })

  it('adds days across a month and a year end', () => {
    expect(packagingAddDays('2026-12-25', 14)).toBe('2027-01-08')
    expect(packagingAddDays('2026-02-27', 2)).toBe('2026-03-01')
    expect(packagingAddDays('not a date', 3)).toBe('')
  })
})

describe('packagingFormFromBatch', () => {
  it('keeps every recorded field and falls back to today only for the date', () => {
    const { form: f, raw: r } = packagingFormFromBatch(
      {
        packaging_date: null,
        package_type: 'keg',
        carbonation_method: 'forced',
        priming_sugar_type: null,
        ready_to_drink_date: '2026-12-20T00:00:00',
        measured_abv: 5.6,
        carb_pressure_psi: 11.5,
        carb_temp_c: 0,
      },
      '2026-12-11'
    )
    expect(f).toEqual({
      packaging_date: '2026-12-11',
      package_type: 'keg',
      carbonation_method: 'forced',
      priming_sugar_type: 'table',
      ready_to_drink_date: '2026-12-20',
      notes: '',
    })
    expect(r).toEqual({
      ...emptyPackagingRaw(),
      measured_abv: 5.6,
      carb_pressure_psi: 11.5,
      carb_temp_c: 0,
    })
  })

  it('starts the keg temperature from the conditioning one (one temperature, 2.3.0)', () => {
    const { raw: r } = packagingFormFromBatch({ conditioning_temp_c: 3 }, '2026-12-21')
    expect(r.carb_temp_c).toBe(3)
    const { raw: own } = packagingFormFromBatch(
      { conditioning_temp_c: 3, carb_temp_c: 4 },
      '2026-12-21'
    )
    expect(own.carb_temp_c).toBe(4)
  })

  it('treats a missing batch as a blank one', () => {
    expect(packagingFormFromBatch(null, '2026-12-11')).toEqual({
      form: { ...emptyPackagingForm(), packaging_date: '2026-12-11' },
      raw: emptyPackagingRaw(),
      kegs: [],
    })
  })
})

describe('ready-to-drink suggestion', () => {
  const days = { forced: 7, priming: 14, none: null as number | null }

  it('suggests the method offset from the packaging date', () => {
    expect(
      packagingSuggestedReadyDate(days, { carbonation_method: 'priming', packaging_date: '2026-12-11' })
    ).toBe('2026-12-25')
    expect(
      packagingSuggestedReadyDate(days, { carbonation_method: 'none', packaging_date: '2026-12-11' })
    ).toBe('')
    expect(packagingSuggestedReadyDate(days, { carbonation_method: 'forced', packaging_date: '' })).toBe('')
    expect(packagingSuggestedReadyDate({}, { carbonation_method: 'forced', packaging_date: '2026-12-11' })).toBe('')
  })

  it('explains the suggestion until the date is his', () => {
    expect(packagingReadyHint(days, 'priming', false)).toBe(
      'Suggested: 14 days after packaging, which is how long bottles usually need warm. Change it to whatever you expect.'
    )
    expect(packagingReadyHint(days, 'forced', false)).toContain('a keg usually needs at pressure')
    expect(packagingReadyHint(days, 'forced', true)).toMatch(/^Leave this empty/)
    expect(packagingReadyHint(days, 'none', false)).toMatch(/^Leave this empty/)
  })
})

describe('packagingCo2Request', () => {
  it('asks the priming inverse only with a positive volume, sugar and temperature', () => {
    const f = form({ carbonation_method: 'priming', priming_sugar_type: 'corn' })
    expect(packagingCo2Request(f, raw({ packaged_volume_l: 19, priming_sugar_g: 111 }))).toBeNull()
    expect(
      packagingCo2Request(f, raw({ packaged_volume_l: 0, priming_sugar_g: 111, priming_temp_c: 20 }))
    ).toBeNull()
    expect(
      packagingCo2Request(f, raw({ packaged_volume_l: 19, priming_sugar_g: 111, priming_temp_c: 20 }))
    ).toEqual({
      path: '/api/calculators/co2-volumes-from-priming',
      body: { volume_l: 19, sugar_g: 111, temp_c: 20, sugar_type: 'corn' },
    })
  })

  it('asks the pressure inverse with a pressure and a temperature', () => {
    const f = form({ carbonation_method: 'forced' })
    expect(packagingCo2Request(f, raw({ carb_pressure_psi: 10.8 }))).toBeNull()
    expect(packagingCo2Request(f, raw({ carb_pressure_psi: 10.8, carb_temp_c: 4 }))).toEqual({
      path: '/api/calculators/co2-volumes-from-pressure',
      body: { psi: 10.8, temp_c: 4 },
    })
  })

  it('asks nothing for a still beer or before a method is chosen', () => {
    const full = raw({ packaged_volume_l: 19, priming_sugar_g: 1, priming_temp_c: 2, carb_pressure_psi: 3, carb_temp_c: 4 })
    expect(packagingCo2Request(form({ carbonation_method: 'none' }), full)).toBeNull()
    expect(packagingCo2Request(form(), full)).toBeNull()
  })
})

describe('packagingPayload', () => {
  const everything = raw({
    packaged_volume_l: 19,
    measured_og: 1.052,
    measured_fg: '',
    measured_abv: 5.4,
    target_co2_volumes: 2.4,
    priming_sugar_g: 111,
    priming_temp_c: 20,
    carb_pressure_psi: 10.8,
    carb_temp_c: 4,
  })

  it('sends only the chosen branch and nulls for empty boxes', () => {
    expect(
      packagingPayload(
        form({ packaging_date: '2026-12-11', package_type: 'bottles', carbonation_method: 'priming', notes: '  hi  ' }),
        everything
      )
    ).toEqual({
      packaging_date: '2026-12-11',
      package_type: 'bottles',
      packaged_volume_l: 19,
      measured_og: 1.052,
      measured_fg: null,
      measured_abv: 5.4,
      carbonation_method: 'priming',
      target_co2_volumes: 2.4,
      priming_sugar_type: 'table',
      priming_sugar_g: 111,
      priming_temp_c: 20,
      carb_pressure_psi: null,
      carb_temp_c: null,
      ready_to_drink_date: null,
      notes: 'hi',
      kegs: [],
    })
  })

  it('drops the target and both branches for a still beer, and sends empties as null', () => {
    const body = packagingPayload(form({ carbonation_method: 'none' }), everything)
    expect(body).toMatchObject({
      packaging_date: null,
      package_type: null,
      carbonation_method: 'none',
      target_co2_volumes: null,
      priming_sugar_type: null,
      priming_sugar_g: null,
      carb_pressure_psi: null,
      notes: null,
    })
    expect(packagingPayload(form(), everything).carbonation_method).toBeNull()
  })

  it('keeps the forced branch for a keg', () => {
    const body = packagingPayload(form({ carbonation_method: 'forced' }), everything)
    expect(body).toMatchObject({ carb_pressure_psi: 10.8, carb_temp_c: 4, priming_sugar_type: null, priming_temp_c: null })
  })
})

describe('the kegs, one by one', () => {
  const keg = (over: Partial<PackagingKegRow> = {}): PackagingKegRow => ({
    label: '',
    size_l: 19,
    volume_l: 19,
    ...over,
  })

  it('starts the first keg at 19 L and full, and the next like the last one', () => {
    expect(packagingNewKeg([])).toEqual({ label: '', size_l: 19, volume_l: 19 })
    expect(packagingNewKeg([keg(), keg({ size_l: 9.5, volume_l: 4, label: 'Small' })])).toEqual({
      label: '',
      size_l: 9.5,
      volume_l: 9.5,
    })
    // A size that was cleared is no size to copy.
    expect(packagingNewKeg([keg({ size_l: '' })]).size_l).toBe(19)
  })

  it('answers "how full?" in litres of the keg\'s own size', () => {
    expect(packagingKegFill(19, 1)).toBe(19)
    expect(packagingKegFill(19, 0.75)).toBe(14.25)
    expect(packagingKegFill(19, 0.5)).toBe(9.5)
    expect(packagingKegFill('', 0.5)).toBe('')
    expect(packagingKegIsFilled(keg({ volume_l: 9.5 }), 0.5)).toBe(true)
    expect(packagingKegIsFilled(keg({ volume_l: 9.5 }), 1)).toBe(false)
    expect(packagingKegIsFilled(keg({ volume_l: '' }), 1)).toBe(false)
  })

  it('keeps a quick fill when the size changes, and leaves typed litres alone', () => {
    const full = keg()
    packagingKegResize(full, 9.5)
    expect(full).toMatchObject({ size_l: 9.5, volume_l: 9.5 })
    const half = keg({ volume_l: 9.5 })
    packagingKegResize(half, 30)
    expect(half.volume_l).toBe(15)
    const typed = keg({ volume_l: 12 })
    packagingKegResize(typed, 30)
    expect(typed).toMatchObject({ size_l: 30, volume_l: 12 })
  })

  it('adds the kegs up, without the ones that have no volume yet', () => {
    expect(packagingKegsTotal([])).toBeNull()
    expect(packagingKegsTotal([keg({ volume_l: '' })])).toBeNull()
    expect(packagingKegsTotal([keg(), keg(), keg({ volume_l: 9.5 })])).toBe(47.5)
    // Floats: 0.1 + 0.2 is 0.3 here.
    expect(packagingKegsTotal([keg({ volume_l: 0.1 }), keg({ volume_l: 0.2 })])).toBe(0.3)
    expect(packagingKegsSummary([])).toBe('')
    expect(packagingKegsSummary([keg()])).toBe('1 keg, 19 L')
    expect(packagingKegsSummary([keg(), keg(), keg({ volume_l: 9.5 })])).toBe('3 kegs, 47.5 L')
    expect(packagingKegsSummary([keg({ volume_l: '' })])).toBe('1 keg')
  })

  it('spots a keg holding more than its size', () => {
    expect(packagingKegOverfull(keg({ volume_l: 19.5 }))).toBe(true)
    expect(packagingKegOverfull(keg())).toBe(false)
    expect(packagingKegOverfull(keg({ size_l: '' }))).toBe(false)
  })

  it('reads the batch\'s kegs into rows, and none from a record without them', () => {
    expect(packagingKegsFromBatch(null)).toEqual([])
    expect(packagingKegsFromBatch({ id: 1 })).toEqual([])
    expect(
      packagingKegsFromBatch({
        kegs: [
          { id: 4, position: 1, label: null, size_l: 19, volume_l: 19 },
          { id: 5, position: 2, label: 'Small keg', size_l: 9.5, volume_l: 6 },
        ],
      })
    ).toEqual([
      { label: '', size_l: 19, volume_l: 19 },
      { label: 'Small keg', size_l: 9.5, volume_l: 6 },
    ])
    expect(
      packagingFormFromBatch({ kegs: [{ size_l: 19, volume_l: 12 }] }, '2026-12-11').kegs
    ).toEqual([{ label: '', size_l: 19, volume_l: 12 }])
  })

  it('takes the total from the kegs only for a kegged batch that lists them', () => {
    expect(packagingTotalFromKegs('keg', [keg()])).toBe(true)
    expect(packagingTotalFromKegs('keg', [])).toBe(false)
    expect(packagingTotalFromKegs('both', [keg()])).toBe(false)
    expect(packagingTotalFromKegs('bottles', [keg()])).toBe(false)
  })

  it('sends the kegs for a keg record and none for bottles', () => {
    const rows = [keg({ label: '  Left  ' }), keg({ volume_l: 9.5 }), keg({ size_l: '', volume_l: '' })]
    expect(packagingKegsPayload('keg', rows)).toEqual([
      { label: 'Left', size_l: 19, volume_l: 19 },
      { label: null, size_l: 19, volume_l: 9.5 },
      // An unfinished row goes as it is: the server says what is missing.
      { label: null, size_l: null, volume_l: null },
    ])
    expect(packagingKegsPayload('both', [keg()])).toHaveLength(1)
    expect(packagingKegsPayload('bottles', rows)).toEqual([])
    expect(packagingKegsPayload('', rows)).toEqual([])
  })

  it('makes the packaged volume the kegs\' sum for a keg record', () => {
    const rows = [keg(), keg(), keg({ volume_l: 9.5 })]
    const typed = raw({ packaged_volume_l: 40 })
    const kegged = packagingPayload(form({ package_type: 'keg' }), typed, rows)
    expect(kegged.packaged_volume_l).toBe(47.5)
    expect(kegged.kegs).toHaveLength(3)
    // With bottles as well the total is more than the kegs: it stays typed.
    const both = packagingPayload(form({ package_type: 'both' }), typed, rows)
    expect(both.packaged_volume_l).toBe(40)
    expect(both.kegs).toHaveLength(3)
    // Bottles: the rows left in the sheet are not sent.
    const bottled = packagingPayload(form({ package_type: 'bottles' }), typed, rows)
    expect(bottled).toMatchObject({ packaged_volume_l: 40, kegs: [] })
  })
})

it('offers the three carbonation branches in order', () => {
  expect(PACKAGING_CARBONATION_CHOICES.map((c) => c.value)).toEqual(['priming', 'forced', 'none'])
})

describe('packagingApplyPreset', () => {
  it('fills in kegs and forced CO2, or bottles and priming', () => {
    const kegs = form()
    packagingApplyPreset(kegs, 'keg')
    expect([kegs.package_type, kegs.carbonation_method]).toEqual(['keg', 'forced'])
    const bottles = form()
    packagingApplyPreset(bottles, 'bottles')
    expect([bottles.package_type, bottles.carbonation_method]).toEqual(['bottles', 'priming'])
  })

  it('never overwrites what is recorded, and does nothing without a choice', () => {
    const recorded = form({ package_type: 'both', carbonation_method: 'none' })
    packagingApplyPreset(recorded, 'keg')
    expect([recorded.package_type, recorded.carbonation_method]).toEqual(['both', 'none'])
    const blank = form()
    packagingApplyPreset(blank, null)
    expect(blank).toEqual(form())
  })
})
