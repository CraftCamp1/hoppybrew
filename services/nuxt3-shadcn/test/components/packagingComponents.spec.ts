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
import { emptyPackagingForm, emptyPackagingRaw } from '@/composables/packagingSheet'

const stubs = { AlertDialogFooter: { template: '<div><slot /></div>' } }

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
    const w = mount(PackagingBasicsFields, { props: { form, raw } })
    await w.find('#pkg-date').setValue('2026-12-11')
    await w.find('#pkg-type').setValue('both')
    await w.find('#pkg-og').setValue('1.050')
    expect(form.packaging_date).toBe('2026-12-11')
    expect(form.package_type).toBe('both')
    expect(Number(raw.measured_og)).toBe(1.05)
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
