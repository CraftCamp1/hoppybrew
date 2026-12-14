/**
 * The equipment and water profile pages' components (#66), split out of
 * pages/profiles/equipment/index.vue and pages/profiles/water.vue. They hold
 * no state: what each shows from its props, which inputs write into the
 * page's form object, and which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'

import EquipmentDeleteDialog from '@/components/profiles/equipment/EquipmentDeleteDialog.vue'
import EquipmentEditDialog from '@/components/profiles/equipment/EquipmentEditDialog.vue'
import EquipmentNewProfileDialog from '@/components/profiles/equipment/EquipmentNewProfileDialog.vue'
import EquipmentProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import WaterProfileFormDialog from '@/components/profiles/water/WaterProfileFormDialog.vue'
import WaterProfilesTable from '@/components/profiles/water/WaterProfilesTable.vue'
import WaterProfileViewDialog from '@/components/profiles/water/WaterProfileViewDialog.vue'
import {
  newEquipmentProfileForm,
  type EquipmentProfileRow,
} from '@/composables/equipmentProfilePage'
import {
  blankWaterProfileForm,
  type WaterProfileRow,
} from '@/composables/waterProfilePage'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true,
  Dialog: slot,
  DialogTrigger: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
  Checkbox: { props: ['id', 'checked'], template: '<input type="checkbox" :id="id" :checked="checked" />' },
  WaterRadarChart: { props: ['ions', 'target', 'size'], template: '<svg class="radar" :data-size="size" :data-target="target ? target.label : \'\'" />' },
}
const buttonWith = (wrapper: ReturnType<typeof mount>, text: string) =>
  wrapper.findAll('button').find((b) => b.text().trim() === text)

const KETTLE: EquipmentProfileRow = {
  id: 7, name: 'Kettle 70', notes: 'Garage kettle', version: 2,
  max_volume: 70, tun_volume: 40, trub_chiller_loss: 1, lauter_deadspace: 2,
  top_up_water: 0, top_up_kettle: 0, hop_utilization: 100, calc_boil_volume: true,
  tun_weight: 5, tun_specific_heat: 0.38, evap_rate: 9.5,
}

describe('EquipmentProfileCard', () => {
  const card = (item: EquipmentProfileRow = KETTLE) =>
    mount(EquipmentProfileCard, { props: { equipmentItem: item }, global: { stubs } })

  it('shows the pot, its losses and its estimate', () => {
    const text = card().text()
    expect(text).toContain('Kettle 70')
    expect(text).toContain('v2')
    expect(text).toContain('Garage kettle')
    expect(card().find('[data-testid="equipment-capacity"]').text()).toBe('70 L')
    expect(text).toContain('67 L') // usable per brew
    expect(text).toContain('40 L') // mash tun
    expect(text).toContain('73.5%')
    expect(text).toContain('Trub/Chiller: 1 L')
    expect(text).toContain('Deadspace: 2 L')
    expect(text).toContain('Hop Utilization: 100%')
    expect(text).toContain('Evaporation: 9.5%/hr')
  })

  it('says "--" for an unknown capacity and "not measured" without brews', () => {
    const wrapper = card({ ...KETTLE, max_volume: null, version: undefined, notes: undefined })
    expect(wrapper.find('[data-testid="equipment-capacity"]').text()).toBe('--')
    expect(wrapper.find('[data-testid="equipment-measured"]').text()).toContain('Not measured yet.')
  })

  it('lists what the brews measured', () => {
    const wrapper = card({ ...KETTLE, measured_from_brews: { evaporation_pct_per_h: { mean: 9.6, brews: 3 } } })
    const measured = wrapper.find('[data-testid="equipment-measured"]')
    expect(measured.find('dl').exists()).toBe(true)
    expect(measured.text()).toContain('9.6 %/h')
    expect(measured.text()).toContain('over 3 brews')
  })

  it('sends Duplicate, Edit and Delete with the row', async () => {
    const wrapper = card()
    for (const title of ['Duplicate', 'Edit', 'Delete']) {
      await wrapper.find(`button[title="${title}"]`).trigger('click')
    }
    expect(wrapper.emitted('duplicate')).toEqual([[KETTLE]])
    expect(wrapper.emitted('edit')).toEqual([[KETTLE]])
    expect(wrapper.emitted('delete')).toEqual([[KETTLE]])
  })
})

describe('the equipment dialogs', () => {
  it('New Profile writes into the page\'s form and creates only with a name', async () => {
    const form = reactive(newEquipmentProfileForm())
    const wrapper = mount(EquipmentNewProfileDialog, { props: { open: true, form }, global: { stubs } })
    expect(wrapper.text()).toContain('Create Equipment Profile')
    expect(buttonWith(wrapper, 'Create Profile')!.attributes('disabled')).toBeDefined()
    for (const id of ['new-name', 'new-version', 'new-notes', 'new-max-volume', 'new-tun-volume', 'new-trub-loss',
      'new-lauter-deadspace', 'new-top-up-water', 'new-top-up-kettle', 'new-hop-util', 'new-evap-rate', 'new-calc-boil']) {
      expect(wrapper.find(`#${id}`).exists(), id).toBe(true)
    }
    expect(wrapper.find('#new-name').attributes('placeholder')).toBe('e.g., 65 L all-in-one')
    await wrapper.find('#new-name').setValue('Brew pot')
    await wrapper.find('#new-max-volume').setValue('55')
    expect(form.name).toBe('Brew pot')
    expect(form.max_volume).toBe(55)
    await buttonWith(wrapper, 'Create Profile')!.trigger('click')
    expect(wrapper.emitted('create')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel')!.trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('Edit writes into the page\'s copy and asks to save', async () => {
    const profile = reactive({ ...KETTLE })
    const wrapper = mount(EquipmentEditDialog, { props: { open: true, profile }, global: { stubs } })
    expect((wrapper.find('#edit-name').element as HTMLInputElement).value).toBe('Kettle 70')
    await wrapper.find('#edit-tun-volume').setValue('45')
    expect(profile.tun_volume).toBe(45)
    await buttonWith(wrapper, 'Update Profile')!.trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel')!.trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('New Profile asks for a whole-number version, not "v1.0" (#626)', async () => {
    const form = reactive(newEquipmentProfileForm())
    const wrapper = mount(EquipmentNewProfileDialog, { props: { open: true, form }, global: { stubs } })
    const version = wrapper.find('#new-version')
    expect(version.attributes('type')).toBe('number')
    expect(version.attributes('step')).toBe('1')
    expect(version.attributes('placeholder')).toBe('e.g., 1')
    await version.setValue('3')
    expect(form.version).toBe(3)
  })

  it('each equipment dialog says why the server refused it, and nothing when it did not (#626)', () => {
    const dialogs = [
      mount(EquipmentNewProfileDialog, { props: { open: true, form: reactive(newEquipmentProfileForm()), error: 'version: Input should be a valid integer' }, global: { stubs } }),
      mount(EquipmentEditDialog, { props: { open: true, profile: reactive({ ...KETTLE }), error: 'version: Input should be a valid integer' }, global: { stubs } }),
      mount(EquipmentDeleteDialog, { props: { open: true, name: 'Kettle 70', error: 'version: Input should be a valid integer' }, global: { stubs } }),
    ]
    for (const wrapper of dialogs) {
      expect(wrapper.find('[data-testid="dialog-error"]').text()).toBe('version: Input should be a valid integer')
      expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    }
    const quiet = mount(EquipmentEditDialog, { props: { open: true, profile: reactive({ ...KETTLE }) }, global: { stubs } })
    expect(quiet.find('[data-testid="dialog-error"]').exists()).toBe(false)
  })

  it('Edit shows no form without a row', () => {
    const wrapper = mount(EquipmentEditDialog, { props: { open: true, profile: null }, global: { stubs } })
    expect(wrapper.find('#edit-name').exists()).toBe(false)
  })

  it('Delete names the profile and asks to confirm', async () => {
    const wrapper = mount(EquipmentDeleteDialog, { props: { open: true, name: 'Kettle 70' }, global: { stubs } })
    expect(wrapper.text()).toContain('Are you sure you want to delete "Kettle 70"?')
    await buttonWith(wrapper, 'Delete Profile')!.trigger('click')
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel')!.trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })
})

const TAP: WaterProfileRow = {
  id: 1, name: 'Tap', profile_type: 'source', calcium: 40, magnesium: 8,
  sodium: 10, chloride: 50, sulfate: 100, bicarbonate: 120, ph: 7.6,
  total_alkalinity: 98, notes: 'From the kitchen', is_default: false,
}
const BURTON: WaterProfileRow = {
  id: 2, name: 'Burton', profile_type: 'target', calcium: 275, magnesium: 40,
  sodium: 25, chloride: 35, sulfate: 610, bicarbonate: 270, is_default: true,
}

describe('WaterProfilesTable', () => {
  it('lists the profiles with their ions', () => {
    const wrapper = mount(WaterProfilesTable, { props: { profiles: [TAP, BURTON] }, global: { stubs } })
    // The count is the page header's (#122): listPagesScaffoldRest.spec.ts.
    expect(wrapper.text()).not.toContain('available')
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[1].text()).toContain('Burton')
    expect(rows[1].text()).toContain('Default')
    expect(rows[1].findAll('td').map((td) => td.text()).slice(2, 8)).toEqual(['275', '40', '25', '35', '610', '270'])
  })

  it('sends the row actions, with Edit and Delete off for a default', async () => {
    const wrapper = mount(WaterProfilesTable, { props: { profiles: [TAP, BURTON] }, global: { stubs } })
    const [tap, burton] = wrapper.findAll('tbody tr')
    for (const label of ['View', 'Apply Profile', 'Edit', 'Delete']) {
      await tap.find(`button[aria-label="${label}"]`).trigger('click')
    }
    expect(wrapper.emitted('view')).toEqual([[TAP]])
    expect(wrapper.emitted('apply')).toEqual([[TAP]])
    expect(wrapper.emitted('edit')).toEqual([[TAP]])
    expect(wrapper.emitted('delete')).toEqual([[TAP]])
    expect(burton.find('button[aria-label="Edit"]').attributes('disabled')).toBeDefined()
    expect(burton.find('button[aria-label="Delete"]').attributes('disabled')).toBeDefined()
  })
})

describe('WaterProfileFormDialog', () => {
  it('writes into the page\'s form and submits as a save', async () => {
    const form = reactive(blankWaterProfileForm())
    const wrapper = mount(WaterProfileFormDialog, {
      props: { open: true, form, isEditing: false, saving: false },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Create Water Profile')
    await wrapper.find('#name').setValue('Soft')
    await wrapper.find('#calcium').setValue('12.5')
    await wrapper.find('#notes').setValue('For lagers')
    expect(form).toMatchObject({ name: 'Soft', calcium: 12.5, notes: 'For lagers' })
    expect(wrapper.find('#style_category').attributes('placeholder')).toBe('e.g., IPA, Stout')
    await wrapper.find('form').trigger('submit')
    expect(wrapper.emitted('save')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel')!.trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('requires every ion (the server keeps a number for each), not pH or alkalinity (#626)', () => {
    const wrapper = mount(WaterProfileFormDialog, {
      props: { open: true, form: reactive(blankWaterProfileForm()), isEditing: false, saving: false },
      global: { stubs },
    })
    for (const id of ['calcium', 'magnesium', 'sodium', 'chloride', 'sulfate', 'bicarbonate']) {
      expect(wrapper.find(`#${id}`).attributes('required'), id).toBeDefined()
      expect(wrapper.find(`#${id}`).attributes('min'), id).toBe('0')
    }
    expect(wrapper.find('#ph').attributes('required')).toBeUndefined()
    expect(wrapper.find('#alkalinity').attributes('required')).toBeUndefined()
  })

  it('says why the server refused the save, in the dialog (#626)', () => {
    const wrapper = mount(WaterProfileFormDialog, {
      props: { open: true, form: reactive(blankWaterProfileForm()), isEditing: true, saving: false, error: 'Calcium is too high' },
      global: { stubs },
    })
    expect(wrapper.find('[data-testid="dialog-error"]').text()).toBe('Calcium is too high')
  })

  it('reads Edit / Update, and the submit is off while saving', () => {
    const wrapper = mount(WaterProfileFormDialog, {
      props: { open: true, form: reactive(blankWaterProfileForm()), isEditing: true, saving: true },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Edit Water Profile')
    expect(wrapper.find('button[type="submit"]').text()).toBe('Update')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
  })
})

describe('WaterProfileViewDialog', () => {
  const TARGETS = {
    hoppy: { label: 'Hoppy Pale Ale / IPA', so4_cl: { min: 1.5, max: 9, balance: 'hoppy' } },
  }

  it('shows the profile, the ratio and its wording', () => {
    const wrapper = mount(WaterProfileViewDialog, {
      props: { open: true, profile: TAP, styleTargets: TARGETS, target: null, styleKey: '' },
      global: { stubs },
    })
    const text = wrapper.text()
    expect(text).toContain('Tap')
    expect(text).toContain('98 ppm')
    expect(text).toContain('0.50')
    expect(text).toContain('Balanced')
    expect(text).toContain('From the kitchen')
    expect(wrapper.find('svg.radar').attributes('data-size')).toBe('280')
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['Compare to style…', 'Hoppy Pale Ale / IPA'])
  })

  it('sends the chosen style to the page and shows its band', async () => {
    const wrapper = mount(WaterProfileViewDialog, {
      props: { open: true, profile: TAP, styleTargets: TARGETS, target: null, styleKey: '' },
      global: { stubs },
    })
    await wrapper.find('select').setValue('hoppy')
    expect(wrapper.emitted('update:styleKey')).toEqual([['hoppy']])
    await wrapper.setProps({ target: TARGETS.hoppy })
    expect(wrapper.text()).toContain('Hoppy Pale Ale / IPA — recommended SO₄:Cl 1.5–9 (hoppy)')
    expect(wrapper.find('svg.radar').attributes('data-target')).toBe('Hoppy Pale Ale / IPA')
  })

  it('shows no body without a profile', () => {
    const wrapper = mount(WaterProfileViewDialog, {
      props: { open: true, profile: null, styleTargets: {}, target: null },
      global: { stubs },
    })
    expect(wrapper.find('select').exists()).toBe(false)
  })
})
