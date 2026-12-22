/**
 * The packaging sheet's field groups (#66), mounted on their own. They hold
 * no state: each binds to the sheet's `form` / `raw` objects or reports up.
 * The sheet as a whole is covered by BatchPackagingSheet.spec.ts.
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import PackagingActions from '@/components/batch/packaging/PackagingActions.vue'
import PackagingCarbonationFields from '@/components/batch/packaging/PackagingCarbonationFields.vue'
import PackagingCo2Readout from '@/components/batch/packaging/PackagingCo2Readout.vue'
import PackagingReadyFields from '@/components/batch/packaging/PackagingReadyFields.vue'
import PackagingBasicsFields from '@/components/batch/packaging/PackagingBasicsFields.vue'
import PackagingKegsFields from '@/components/batch/packaging/PackagingKegsFields.vue'
import {
  emptyPackagingForm,
  emptyPackagingRaw,
  type PackagingKegRow,
} from '@/composables/packagingSheet'

const stubs = { AlertDialogFooter: { template: '<div><slot /></div>' }, Icon: true }

describe('PackagingCo2Readout', () => {
  it('asks for the inputs until there is a figure', () => {
    const w = mount(PackagingCo2Readout, { props: { co2Volumes: null, co2Error: null, co2Loading: false } })
    expect(w.text()).toContain('Fill in the fields above to see the carbonation')
    expect(w.find('[data-testid="packaging-co2-error"]').exists()).toBe(false)
  })

  it('dims while loading and keeps the previous figure under an error', () => {
    const w = mount(PackagingCo2Readout, { props: { co2Volumes: 2.4, co2Error: 'Too hot.', co2Loading: true } })
    expect(w.find('.text-3xl').classes()).toContain('opacity-50')
    expect(w.text()).toContain('2.40')
    expect(w.find('[data-testid="packaging-co2-error"]').text()).toBe(
      'Too hot. The figure above is from your previous entry.'
    )
  })
})

describe('PackagingCarbonationFields', () => {
  const mountFields = () => {
    const form = reactive(emptyPackagingForm())
    const raw = reactive(emptyPackagingRaw())
    const w = mount(PackagingCarbonationFields, {
      props: { form, raw, co2Volumes: null, co2Error: null, co2Loading: false },
    })
    return { w, form, raw }
  }

  it('shows no branch until one is chosen, then only that branch', async () => {
    const { w, form } = mountFields()
    expect(w.find('#pkg-target-co2').exists()).toBe(false)
    await w.find('[data-testid="packaging-method-forced"]').trigger('click')
    expect(form.carbonation_method).toBe('forced')
    expect(w.find('[data-testid="packaging-forced-branch"]').exists()).toBe(true)
    expect(w.find('[data-testid="packaging-priming-branch"]').exists()).toBe(false)
    expect(w.find('[data-testid="packaging-co2"]').exists()).toBe(true)
    await w.find('[data-testid="packaging-method-none"]').trigger('click')
    expect(w.find('#pkg-target-co2').exists()).toBe(false)
    expect(w.find('[data-testid="packaging-co2"]').exists()).toBe(false)
  })

  it('writes the branch fields into the sheet’s objects', async () => {
    const { w, form, raw } = mountFields()
    await w.find('[data-testid="packaging-method-priming"]').trigger('click')
    await w.find('#pkg-sugar-type').setValue('honey')
    await w.find('#pkg-sugar-g').setValue('120')
    await w.find('#pkg-target-co2').setValue('2.6')
    expect(form.priming_sugar_type).toBe('honey')
    // Vue's v-model casts a type="number" box's value, so compare as numbers.
    expect(Number(raw.priming_sugar_g)).toBe(120)
    expect(Number(raw.target_co2_volumes)).toBe(2.6)
  })
})

describe('PackagingBasicsFields', () => {
  it('binds the date, the type and the number boxes', async () => {
    const form = reactive(emptyPackagingForm())
    const raw = reactive(emptyPackagingRaw())
    const kegs = reactive<PackagingKegRow[]>([])
    const w = mount(PackagingBasicsFields, { props: { form, raw, kegs }, global: { stubs } })
    await w.find('#pkg-date').setValue('2026-12-11')
    await w.find('#pkg-type').setValue('both')
    await w.find('#pkg-og').setValue('1.050')
    expect(form.packaging_date).toBe('2026-12-11')
    expect(form.package_type).toBe('both')
    expect(Number(raw.measured_og)).toBe(1.05)
  })

  it('leaves the volume box as it was while no kegs are listed', async () => {
    const form = reactive({ ...emptyPackagingForm(), package_type: 'keg' as const })
    const raw = reactive(emptyPackagingRaw())
    const kegs = reactive<PackagingKegRow[]>([])
    const w = mount(PackagingBasicsFields, { props: { form, raw, kegs }, global: { stubs } })
    expect(w.find('#pkg-volume').attributes('readonly')).toBeUndefined()
    expect(w.find('[data-testid="pkg-volume-from-kegs"]').exists()).toBe(false)
    expect(w.text()).toContain('What actually went into the keg or bottles')
    await w.find('#pkg-volume').setValue('18.5')
    expect(Number(raw.packaged_volume_l)).toBe(18.5)
  })

  it('makes the volume read-only while a kegged batch lists its kegs', async () => {
    const form = reactive({ ...emptyPackagingForm(), package_type: 'keg' as 'keg' | 'both' })
    const raw = reactive(emptyPackagingRaw())
    const kegs = reactive<PackagingKegRow[]>([{ label: '', size_l: 19, volume_l: 19 }])
    const w = mount(PackagingBasicsFields, { props: { form, raw, kegs }, global: { stubs } })
    expect(w.find('#pkg-volume').attributes('readonly')).toBeDefined()
    expect(w.find('[data-testid="pkg-volume-from-kegs"]').text()).toContain('The sum of the kegs')
    // Kegs and bottles: the total is more than the kegs, so it is typed.
    form.package_type = 'both'
    await w.vm.$nextTick()
    expect(w.find('#pkg-volume').attributes('readonly')).toBeUndefined()
    expect(w.find('[data-testid="pkg-volume-with-bottles"]').text()).toContain(
      'at least the 19 L in the kegs above'
    )
  })
})

describe('PackagingKegsFields', () => {
  const mountKegs = (type: 'keg' | 'bottles' | 'both' | '' = 'keg', rows: PackagingKegRow[] = []) => {
    const form = reactive({ ...emptyPackagingForm(), package_type: type })
    const kegs = reactive<PackagingKegRow[]>(rows)
    const w = mount(PackagingKegsFields, { props: { form, kegs }, global: { stubs } })
    return { w, form, kegs }
  }

  it('is not there for bottles or before a type is chosen', async () => {
    expect(mountKegs('bottles').w.find('[data-testid="pkg-kegs"]').exists()).toBe(false)
    expect(mountKegs('').w.find('[data-testid="pkg-kegs"]').exists()).toBe(false)
    expect(mountKegs('both').w.find('[data-testid="pkg-keg-add"]').exists()).toBe(true)
  })

  it('offers the list without insisting on it', () => {
    const { w } = mountKegs()
    expect(w.find('[data-testid="pkg-keg-add"]').text()).toBe('Add keg')
    expect(w.find('[data-testid="pkg-kegs-total"]').exists()).toBe(false)
    expect(w.text()).toContain('Optional.')
  })

  it('adds three equal kegs in three taps, then halves the last one in one more', async () => {
    const { w, kegs } = mountKegs()
    const add = w.find('[data-testid="pkg-keg-add"]')
    await add.trigger('click')
    await add.trigger('click')
    await add.trigger('click')
    expect(kegs).toEqual([
      { label: '', size_l: 19, volume_l: 19 },
      { label: '', size_l: 19, volume_l: 19 },
      { label: '', size_l: 19, volume_l: 19 },
    ])
    expect(w.find('[data-testid="pkg-keg-add"]').text()).toBe('Add another keg')
    await w.find('[data-testid="pkg-keg-fill-2-0.5"]').trigger('click')
    expect(kegs[2]!.volume_l).toBe(9.5)
    expect(w.find('[data-testid="pkg-kegs-total"]').text()).toBe('3 kegs, 47.5 L')
    // The fill in use is the pressed one.
    expect(w.find('[data-testid="pkg-keg-fill-2-0.5"]').attributes('aria-pressed')).toBe('true')
    expect(w.find('[data-testid="pkg-keg-fill-2-1"]').attributes('aria-pressed')).toBe('false')
    expect(w.find('[data-testid="pkg-keg-fill-0-1"]').attributes('aria-pressed')).toBe('true')
  })

  it('takes litres typed by hand, a name and another size', async () => {
    const { w, kegs } = mountKegs('keg', [{ label: '', size_l: 19, volume_l: 19 }])
    await w.find('#pkg-keg-volume-0').setValue('12.5')
    await w.find('[data-testid="pkg-keg-label-0"]').setValue('Left tap')
    expect(kegs[0]).toMatchObject({ label: 'Left tap', volume_l: 12.5 })
    await w.find('[data-testid="pkg-keg-add"]').trigger('click')
    // A full keg stays full at its new size; the next one copies that size.
    await w.find('#pkg-keg-size-1').setValue('9.5')
    expect(kegs[1]).toMatchObject({ size_l: 9.5, volume_l: 9.5 })
    await w.find('[data-testid="pkg-keg-add"]').trigger('click')
    expect(kegs[2]).toMatchObject({ size_l: 9.5, volume_l: 9.5 })
  })

  it('says when a keg holds more than its size', async () => {
    const { w } = mountKegs('keg', [{ label: '', size_l: 19, volume_l: 19 }])
    expect(w.find('[data-testid="pkg-keg-overfull-0"]').exists()).toBe(false)
    await w.find('#pkg-keg-volume-0').setValue('20')
    expect(w.find('[data-testid="pkg-keg-overfull-0"]').text()).toBe('That is more than the keg holds.')
  })

  it('removes a keg and renumbers the rest', async () => {
    const { w, kegs } = mountKegs('keg', [
      { label: 'A', size_l: 19, volume_l: 19 },
      { label: 'B', size_l: 19, volume_l: 9.5 },
    ])
    await w.find('[data-testid="pkg-keg-remove-0"]').trigger('click')
    expect(kegs).toEqual([{ label: 'B', size_l: 19, volume_l: 9.5 }])
    expect(w.findAll('li')).toHaveLength(1)
    expect(w.find('[data-testid="pkg-keg-0"]').text()).toContain('Keg 1')
  })
})

describe('PackagingReadyFields', () => {
  it('reports a hand-edited ready date and shows the hint', async () => {
    const form = reactive(emptyPackagingForm())
    const w = mount(PackagingReadyFields, { props: { form, readyDateHint: 'Suggested: 7 days' } })
    expect(w.text()).toContain('Suggested: 7 days')
    await w.find('#pkg-ready-date').setValue('2027-01-03')
    expect(form.ready_to_drink_date).toBe('2027-01-03')
    expect(w.emitted('touch-ready-date')).toHaveLength(1)
  })
})

describe('PackagingActions', () => {
  it('emits cancel and save, and shows the refusal in the bar', async () => {
    const w = mount(PackagingActions, {
      props: { saving: false, saveError: 'Package type: required' },
      global: { stubs },
    })
    expect(w.find('[data-testid="packaging-error"]').text()).toBe('Package type: required')
    await w.find('[data-testid="packaging-cancel"]').trigger('click')
    await w.find('[data-testid="packaging-save"]').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
    expect(w.emitted('save')).toHaveLength(1)
  })

  it('disables Save while saving', () => {
    const w = mount(PackagingActions, { props: { saving: true, saveError: null }, global: { stubs } })
    const save = w.find('[data-testid="packaging-save"]')
    expect(save.attributes('disabled')).toBeDefined()
    expect(save.text()).toBe('Saving...')
    expect(w.find('[data-testid="packaging-error"]').exists()).toBe(false)
  })
})
