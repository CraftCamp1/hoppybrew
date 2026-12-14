/**
 * The equipment and water profile pages' helpers (#66), split out of
 * pages/profiles/equipment/index.vue and pages/profiles/water.vue: the pure
 * ones (equipmentProfilePage.ts, waterProfilePage.ts) and the page state
 * (useEquipmentProfilesPage, useWaterProfilesPage). The stateful ones run
 * inside a tiny host component with `fetch` stubbed, so the requests are the
 * real ones the pages send.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import {
  equipmentEstimatedEfficiency,
  equipmentLitres,
  equipmentPercent,
  equipmentUsableVolume,
  newEquipmentProfileForm,
  type EquipmentProfileRow,
} from '@/composables/equipmentProfilePage'
import {
  blankWaterProfileForm,
  filterWaterProfiles,
  waterProfileCharacter,
  waterProfileFormFrom,
  type WaterProfileRow,
} from '@/composables/waterProfilePage'
import { useEquipmentProfilesPage } from '@/composables/useEquipmentProfilesPage'
import { useWaterProfilesPage } from '@/composables/useWaterProfilesPage'

const KETTLE: EquipmentProfileRow = {
  id: 7,
  name: 'Kettle 70',
  notes: 'Garage',
  version: 2,
  max_volume: 70,
  tun_volume: 40,
  trub_chiller_loss: 1,
  lauter_deadspace: 2,
  top_up_water: 0,
  top_up_kettle: 0,
  hop_utilization: 100,
  calc_boil_volume: true,
  tun_weight: 5,
  tun_specific_heat: 0.38,
  evap_rate: 9.5,
  measured_from_brews: { evaporation_pct_per_h: { mean: 9.6, brews: 3 } },
}

const TAP: WaterProfileRow = {
  id: 1, name: 'Tap', profile_type: 'source', calcium: 40, magnesium: 8,
  sodium: 10, chloride: 50, sulfate: 100, bicarbonate: 120, ph: 7.6,
  total_alkalinity: 98, style_category: 'IPA', notes: 'From the kitchen', is_default: false,
}
const BURTON: WaterProfileRow = {
  id: 2, name: 'Burton', profile_type: 'target', calcium: 275, magnesium: 40,
  sodium: 25, chloride: 35, sulfate: 610, bicarbonate: 270, is_default: true,
}

describe('equipmentProfilePage (pure)', () => {
  it('opens the new-profile form with the page\'s starting values, a fresh object each time', () => {
    const a = newEquipmentProfileForm()
    expect(a).toEqual({
      name: '', notes: '', max_volume: null, tun_volume: 30,
      trub_chiller_loss: 1.3, lauter_deadspace: 2.5, top_up_water: 0,
      top_up_kettle: 0, hop_utilization: 100, calc_boil_volume: true,
      tun_weight: 5, tun_specific_heat: 0.38, evap_rate: 8,
    })
    a.name = 'changed'
    expect(newEquipmentProfileForm().name).toBe('')
  })

  it('estimates efficiency as 75 % less half the losses, kept within 65-95', () => {
    expect(equipmentEstimatedEfficiency(KETTLE)).toBe(73.5)
    expect(equipmentEstimatedEfficiency({ ...KETTLE, trub_chiller_loss: 30, lauter_deadspace: 10 })).toBe(65)
    expect(equipmentEstimatedEfficiency({ ...KETTLE, trub_chiller_loss: -60, lauter_deadspace: 0 })).toBe(95)
  })

  it('takes the losses off the capacity, never below 0, and has no figure without a capacity', () => {
    expect(equipmentUsableVolume(KETTLE)).toBe(67)
    expect(equipmentUsableVolume({ ...KETTLE, max_volume: 2 })).toBe(0)
    expect(equipmentUsableVolume({ ...KETTLE, max_volume: null })).toBeNull()
    expect(
      equipmentUsableVolume({ ...KETTLE, trub_chiller_loss: null, lauter_deadspace: undefined } as unknown as EquipmentProfileRow)
    ).toBe(70)
  })

  it('prints litres and percentages to one decimal, and a dash for nothing', () => {
    expect(equipmentLitres(1.26)).toBe('1.3 L')
    expect(equipmentLitres(0)).toBe('0 L')
    expect(equipmentLitres(null)).toBe('--')
    expect(equipmentLitres(undefined)).toBe('--')
    expect(equipmentPercent(9.54, '/hr')).toBe('9.5%/hr')
    expect(equipmentPercent(100)).toBe('100%')
    expect(equipmentPercent(null, '/hr')).toBe('--')
  })
})

describe('waterProfilePage (pure)', () => {
  it('filters by tab, and the All tab is the list itself', () => {
    const all = [TAP, BURTON]
    expect(filterWaterProfiles(all, null)).toBe(all)
    expect(filterWaterProfiles(all, 'source')).toEqual([TAP])
    expect(filterWaterProfiles(all, 'target')).toEqual([BURTON])
  })

  it('opens a blank form, a fresh object each time', () => {
    const blank = blankWaterProfileForm()
    expect(blank).toEqual({
      name: '', profile_type: 'source', calcium: 0, magnesium: 0, sodium: 0,
      chloride: 0, sulfate: 0, bicarbonate: 0, ph: 7.0, total_alkalinity: 0,
      style_category: '', notes: '',
    })
    blank.name = 'x'
    expect(blankWaterProfileForm().name).toBe('')
  })

  it('fills the form from a profile, in the order it is sent, defaulting the missing extras', () => {
    const form = waterProfileFormFrom(TAP)
    expect(Object.keys(form)).toEqual([
      'name', 'profile_type', 'calcium', 'magnesium', 'sodium', 'chloride',
      'sulfate', 'bicarbonate', 'ph', 'total_alkalinity', 'style_category', 'notes',
    ])
    expect(form).toMatchObject({ name: 'Tap', ph: 7.6, total_alkalinity: 98, notes: 'From the kitchen' })
    const bare = waterProfileFormFrom(BURTON)
    // No pH stays no pH: it used to open as 7.0, which a save then wrote (#626).
    expect(bare.ph).toBeNull()
    expect(bare.total_alkalinity).toBeUndefined()
    expect(bare.style_category).toBe('')
    expect(bare.notes).toBe('')
    // A missing alkalinity is left out of the JSON body, as before.
    expect(JSON.parse(JSON.stringify(bare))).not.toHaveProperty('total_alkalinity')
  })

  it('words the Cl:SO4 ratio', () => {
    expect(waterProfileCharacter(0.49)).toBe('Hoppy/Bitter (High Sulfate)')
    expect(waterProfileCharacter(0.5)).toBe('Balanced')
    expect(waterProfileCharacter(1.49)).toBe('Balanced')
    expect(waterProfileCharacter(1.5)).toBe('Malty/Sweet (High Chloride)')
  })
})

// --- the stateful halves ---------------------------------------------------

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>

beforeEach(() => {
  sent = []
  replies = []
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (path: string) => path,
    buildUrl: (path: string) => `/api${path}`,
  }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const i = replies.findIndex((r) => r.method === method && url === r.path)
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: [] as unknown[] }
    const text = JSON.stringify(reply.body ?? null)
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: 'Nope',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => reply.body ?? null,
      text: async () => text,
      clone() { return this },
    }
  }))
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const calls = () => sent.map((s) => `${s.method} ${s.url}`)

describe('useEquipmentProfilesPage', () => {
  const mounted = async () => {
    replies.push({ method: 'GET', path: '/api/equipment-profiles', status: 200, body: [KETTLE] })
    const page = withSetup(() => useEquipmentProfilesPage())
    await flushPromises()
    return page
  }

  it('loads the list on mount', async () => {
    const page = await mounted()
    expect(calls()).toEqual(['GET /api/equipment-profiles'])
    expect(page.equipment.value).toEqual([KETTLE])
    expect(page.loading.value).toBe(false)
    expect(page.error.value).toBeNull()
  })

  it('says the list failed to load in its own words', async () => {
    replies.push({ method: 'GET', path: '/api/equipment-profiles', status: 500, body: { detail: 'boom' } })
    const page = withSetup(() => useEquipmentProfilesPage())
    await flushPromises()
    expect(page.error.value).toBe('Failed to load equipment profiles')
  })

  it('creates from the form, reloads, closes and resets the form', async () => {
    const page = await mounted()
    page.newEquipmentDialog.value = true
    page.newEquipment.value.name = 'New pot'
    page.newEquipment.value.max_volume = 50
    await page.createEquipment()
    expect(calls().slice(1)).toEqual(['POST /api/equipment-profiles', 'GET /api/equipment-profiles'])
    expect(sent[1].body).toMatchObject({ name: 'New pot', max_volume: 50, tun_volume: 30 })
    expect(page.newEquipmentDialog.value).toBe(false)
    expect(page.newEquipment.value).toEqual(newEquipmentProfileForm())
  })

  it('keeps the dialog, the form and the list when the create is refused, and says why in the dialog (#626)', async () => {
    const page = await mounted()
    page.newEquipmentDialog.value = true
    page.newEquipment.value.name = 'New pot'
    replies.push({
      method: 'POST', path: '/api/equipment-profiles', status: 422,
      body: { detail: [{ loc: ['body', 'version'], msg: 'Input should be a valid integer' }] },
    })
    await page.createEquipment()
    expect(page.formError.value).toBe('Version: Input should be a valid integer')
    expect(page.error.value).toBeNull()
    expect(page.equipment.value).toEqual([KETTLE])
    expect(page.newEquipmentDialog.value).toBe(true)
    expect(page.newEquipment.value.name).toBe('New pot')
    // No answer at all reads in the page's own words.
    vi.mocked(fetch).mockRejectedValueOnce({ name: 'TypeError' })
    await page.createEquipment()
    expect(page.formError.value).toBe('Failed to create equipment profile')
  })

  it('sends a cleared number box as null, on create and on edit (#626)', async () => {
    const page = await mounted()
    // What `v-model.number` leaves in a box that was cleared.
    Object.assign(page.newEquipment.value, { name: 'Pot', version: '', evap_rate: '' })
    replies.push({ method: 'GET', path: '/api/equipment-profiles', status: 200, body: [KETTLE] })
    await page.createEquipment()
    expect(sent[1].body).toMatchObject({ name: 'Pot', version: null, evap_rate: null, tun_volume: 30 })
    page.openEditDialog(page.equipment.value[0])
    Object.assign(page.selectedEquipment.value!, { tun_volume: '', max_volume: ' ' })
    await page.updateEquipment()
    const put = sent.find((s) => s.method === 'PUT')!
    expect(put.body).toMatchObject({ name: 'Kettle 70', tun_volume: null, max_volume: null, evap_rate: 9.5 })
    expect(put.body).not.toHaveProperty('id')
  })

  it('keeps the edit dialog open with the server\'s reason, and the list, when an edit is refused (#626)', async () => {
    const page = await mounted()
    page.openEditDialog(page.equipment.value[0])
    replies.push({ method: 'PUT', path: '/api/equipment-profiles/7', status: 422, body: { detail: 'Name is taken' } })
    await page.updateEquipment()
    expect(page.formError.value).toBe('Name is taken')
    expect(page.error.value).toBeNull()
    expect(page.editDialogOpen.value).toBe(true)
    expect(page.equipment.value).toEqual([KETTLE])
    // Opening a dialog again starts without the old reason.
    page.editDialogOpen.value = false
    await flushPromises()
    page.openEditDialog(page.equipment.value[0])
    await flushPromises()
    expect(page.formError.value).toBeNull()
  })

  it('says a refused delete in its dialog and a refused duplicate above the list (#626)', async () => {
    const page = await mounted()
    page.openDeleteDialog(page.equipment.value[0])
    replies.push({ method: 'DELETE', path: '/api/equipment-profiles/7', status: 409, body: { detail: 'Used by 3 batches' } })
    await page.deleteEquipment()
    expect(page.formError.value).toBe('Used by 3 batches')
    expect(page.deleteDialogOpen.value).toBe(true)
    expect(page.error.value).toBeNull()
    replies.push({ method: 'POST', path: '/api/equipment-profiles', status: 500, body: {} })
    await page.duplicateEquipment(KETTLE)
    expect(page.actionError.value).toBe('HTTP 500: Nope')
    expect(page.error.value).toBeNull()
    expect(page.equipment.value).toEqual([KETTLE])
  })

  it('edits a copy of the row and sends only the settings', async () => {
    const page = await mounted()
    page.openEditDialog(page.equipment.value[0])
    expect(page.editDialogOpen.value).toBe(true)
    expect(page.selectedEquipment.value).not.toBe(page.equipment.value[0])
    page.selectedEquipment.value!.name = 'Renamed'
    expect(page.equipment.value[0].name).toBe('Kettle 70')
    await page.updateEquipment()
    expect(calls().slice(1)).toEqual(['PUT /api/equipment-profiles/7', 'GET /api/equipment-profiles'])
    expect(sent[1].body).toMatchObject({ name: 'Renamed' })
    expect(sent[1].body).not.toHaveProperty('id')
    expect(sent[1].body).not.toHaveProperty('measured_from_brews')
    expect(page.editDialogOpen.value).toBe(false)
  })

  it('deletes the chosen row, then clears the choice', async () => {
    const page = await mounted()
    // The delete answers 204 with no body (#233).
    replies.push({ method: 'DELETE', path: '/api/equipment-profiles/7', status: 204, body: undefined })
    page.openDeleteDialog(page.equipment.value[0])
    expect(page.deleteDialogOpen.value).toBe(true)
    await page.deleteEquipment()
    expect(calls().slice(1)).toEqual(['DELETE /api/equipment-profiles/7', 'GET /api/equipment-profiles'])
    expect(page.deleteDialogOpen.value).toBe(false)
    expect(page.selectedEquipment.value).toBeNull()
  })

  it('duplicates the settings under "(Copy)"', async () => {
    const page = await mounted()
    await page.duplicateEquipment(KETTLE)
    expect(calls().slice(1)).toEqual(['POST /api/equipment-profiles', 'GET /api/equipment-profiles'])
    expect(sent[1].body).toMatchObject({ name: 'Kettle 70 (Copy)', max_volume: 70 })
    expect(sent[1].body).not.toHaveProperty('id')
  })

  it('does nothing to save or delete without a chosen row', async () => {
    const page = await mounted()
    await page.updateEquipment()
    await page.deleteEquipment()
    expect(calls()).toEqual(['GET /api/equipment-profiles'])
  })
  it('copies one measured figure into the profile, and only that field (#457)', async () => {
    const page = await mounted()
    await page.applyMeasured(KETTLE, {
      field: 'evap_rate', label: 'Evaporation', value: 10.6,
      measured: '10.6 %/h', current: '9.5 %/h', basis: 'over 4 brews',
    })
    expect(calls().slice(1)).toEqual(['PUT /api/equipment-profiles/7', 'GET /api/equipment-profiles'])
    expect(sent[1].body).toEqual({ evap_rate: 10.6 })
  })

  it('says a refused copy above the list (#457)', async () => {
    const page = await mounted()
    replies.push({ method: 'PUT', path: '/api/equipment-profiles/7', status: 422, body: { detail: 'No' } })
    await page.applyMeasured(KETTLE, {
      field: 'trub_chiller_loss', label: 'Trub/chiller loss', value: 2.2,
      measured: '2.2 L', current: '1 L', basis: 'over 2 brews',
    })
    expect(page.actionError.value).toBe('No')
    expect(page.error.value).toBeNull()
  })
})

describe('useWaterProfilesPage', () => {
  const FAMILIES = {
    hoppy: { label: 'Hoppy Pale Ale / IPA', so4_cl: { min: 1.5, max: 9, balance: 'hoppy' } },
  }
  const mounted = async () => {
    replies.push({ method: 'GET', path: '/api/water-profiles', status: 200, body: [TAP, BURTON] })
    replies.push({ method: 'GET', path: '/api/water-profiles/style-targets', status: 200, body: { families: FAMILIES } })
    const page = withSetup(() => useWaterProfilesPage())
    await flushPromises()
    return page
  }

  it('asks for the list first, then the style targets', async () => {
    const page = await mounted()
    expect(calls()).toEqual(['GET /api/water-profiles', 'GET /api/water-profiles/style-targets'])
    expect(page.profiles.value).toEqual([TAP, BURTON])
    expect(page.styleTargets.value).toEqual(FAMILIES)
  })

  it('filters by tab and picks a style target by key', async () => {
    const page = await mounted()
    page.filterType.value = 'target'
    expect(page.filteredProfiles.value).toEqual([BURTON])
    expect(page.selectedTarget.value).toBeNull()
    page.selectedStyleKey.value = 'hoppy'
    expect(page.selectedTarget.value).toEqual(FAMILIES.hoppy)
    page.selectedStyleKey.value = 'nope'
    expect(page.selectedTarget.value).toBeNull()
  })

  it('shows the load failure and an empty list', async () => {
    replies.push({ method: 'GET', path: '/api/water-profiles', status: 500 })
    const page = withSetup(() => useWaterProfilesPage())
    await flushPromises()
    expect(page.error.value).toBe('HTTP 500: Nope')
    expect(page.profiles.value).toEqual([])
  })

  it('creates from a blank form, then closes and reloads', async () => {
    const page = await mounted()
    page.openCreateDialog()
    expect(page.isEditing.value).toBe(false)
    expect(page.dialogOpen.value).toBe(true)
    page.formData.value.name = 'Soft'
    await page.saveProfile()
    expect(calls().slice(2)).toEqual(['POST /api/water-profiles', 'GET /api/water-profiles'])
    expect(sent[2].body).toEqual({ ...blankWaterProfileForm(), name: 'Soft' })
    expect(page.dialogOpen.value).toBe(false)
    expect(page.saving.value).toBe(false)
  })

  it('edits a profile with a PUT, and keeps the dialog open with the reason, and the table, when refused (#626)', async () => {
    const page = await mounted()
    page.editProfile(TAP)
    expect(page.isEditing.value).toBe(true)
    expect(page.formData.value).toEqual(waterProfileFormFrom(TAP))
    replies.push({ method: 'PUT', path: '/api/water-profiles/1', status: 422, body: { detail: 'Calcium is too high' } })
    await page.saveProfile()
    expect(calls().slice(2)).toEqual(['PUT /api/water-profiles/1'])
    expect(page.formError.value).toBe('Calcium is too high')
    expect(page.error.value).toBeNull()
    expect(page.profiles.value).toEqual([TAP, BURTON])
    expect(page.dialogOpen.value).toBe(true)
    expect(page.saving.value).toBe(false)
    // The next dialog opens without it.
    page.openCreateDialog()
    expect(page.formError.value).toBeNull()
  })

  it('sends a cleared number box as null (#626)', async () => {
    const page = await mounted()
    page.editProfile(TAP)
    // What `v-model.number` leaves in a box that was cleared.
    Object.assign(page.formData.value, { total_alkalinity: '', ph: '' })
    await page.saveProfile()
    expect(sent[2].body).toMatchObject({ name: 'Tap', calcium: 40, total_alkalinity: null, ph: null, notes: 'From the kitchen' })
  })

  it('says a refused delete above the table, which stays (#626)', async () => {
    const page = await mounted()
    vi.stubGlobal('confirm', vi.fn(() => true))
    replies.push({ method: 'DELETE', path: '/api/water-profiles/1', status: 409, body: { detail: 'In use by a batch' } })
    await page.deleteProfile(TAP)
    expect(page.actionError.value).toBe('In use by a batch')
    expect(page.error.value).toBeNull()
    expect(page.profiles.value).toEqual([TAP, BURTON])
  })

  it('never edits or deletes a default profile', async () => {
    const page = await mounted()
    page.editProfile(BURTON)
    await page.deleteProfile(BURTON)
    expect(page.dialogOpen.value).toBe(false)
    expect(calls()).toHaveLength(2)
  })

  it('deletes after the confirm, and not without it', async () => {
    const page = await mounted()
    vi.stubGlobal('confirm', vi.fn(() => false))
    await page.deleteProfile(TAP)
    expect(calls()).toHaveLength(2)
    const confirm = vi.fn(() => true)
    vi.stubGlobal('confirm', confirm)
    await page.deleteProfile(TAP)
    expect(confirm).toHaveBeenCalledWith('Are you sure you want to delete "Tap"?')
    expect(calls().slice(2)).toEqual(['DELETE /api/water-profiles/1', 'GET /api/water-profiles'])
  })

  it('opens the viewer on a profile; Apply does nothing yet', async () => {
    const page = await mounted()
    page.viewProfile(TAP)
    expect(page.viewDialogOpen.value).toBe(true)
    expect(page.selectedProfile.value).toStrictEqual(TAP)
    await page.applyProfile(TAP)
    expect(calls()).toHaveLength(2)
  })
})
