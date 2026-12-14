/**
 * The one pressure box (owner, 12 Dec 2026: "both pressure types everywhere,
 * psi and bar").
 *
 * The brewer types in psi or bar, whichever the gauge in front of them reads;
 * what is stored stays in the column's own unit (a profile step and a keg in
 * psi, a gauge reading in bar). The other unit is shown under the box.
 */
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it } from 'vitest'

import PressureInput from '@/components/PressureInput.vue'

type Wrapper = ReturnType<typeof mountInput>

const mountInput = (props: Record<string, unknown>, attrs: Record<string, unknown> = {}) =>
  mount(PressureInput, {
    props: { modelValue: null, storedUnit: 'psi', ...props },
    attrs: { id: 'p', 'data-testid': 'pressure', ...attrs },
  })

const box = (w: Wrapper) => w.get('[data-testid="pressure"]')
const emitted = (w: Wrapper) =>
  (w.emitted('update:modelValue') ?? []).map((args) => args[0])
const unitButton = (w: Wrapper, unit: 'psi' | 'bar') =>
  w.get(`[data-testid="pressure-unit-${unit}"]`)

const setPreferredUnit = (unit: 'psi' | 'bar' | undefined) => {
  const state = (globalThis as unknown as {
    useState: (key: string, init?: () => unknown) => { value: Record<string, unknown> }
  }).useState('user-preferences', () => ({}))
  state.value = { ...(state.value ?? {}), pressureUnit: unit }
}

beforeEach(() => {
  ;(globalThis as unknown as { clearNuxtState: () => void }).clearNuxtState()
})

describe('PressureInput', () => {
  it('shows a psi column in psi by default, with bar underneath', () => {
    const w = mountInput({ modelValue: 10, storedUnit: 'psi' })
    expect((box(w).element as HTMLInputElement).value).toBe('10')
    expect(unitButton(w, 'psi').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="pressure-other"]').text()).toBe('= 0.69 bar')
  })

  it('starts in the preferred unit, whatever the column stores', () => {
    setPreferredUnit('bar')
    const w = mountInput({ modelValue: 10, storedUnit: 'psi' })
    expect((box(w).element as HTMLInputElement).value).toBe('0.689')
    expect(unitButton(w, 'bar').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="pressure-other"]').text()).toBe('= 10 psi')
  })

  it('stores a value typed in bar as psi in a psi column', async () => {
    const w = mountInput({ modelValue: null, storedUnit: 'psi' })
    await unitButton(w, 'bar').trigger('click')
    await box(w).setValue('0.83')
    expect(emitted(w).at(-1)).toBe(12.04)
  })

  it('stores a value typed in psi as bar in a bar column', async () => {
    const w = mountInput({ modelValue: '', storedUnit: 'bar' })
    await box(w).setValue('10')
    expect(emitted(w).at(-1)).toBe(0.6895)
  })

  it('stores a value typed in the column unit unchanged, decimal comma too', async () => {
    const w = mountInput({ modelValue: null, storedUnit: 'bar' })
    await unitButton(w, 'bar').trigger('click')
    await box(w).setValue('0,7')
    expect(emitted(w).at(-1)).toBe(0.7)
  })

  it('emits null for an emptied box', async () => {
    const w = mountInput({ modelValue: 10, storedUnit: 'psi' })
    await box(w).setValue('')
    expect(emitted(w).at(-1)).toBeNull()
  })

  it('switching the unit converts what the box shows and stores nothing', async () => {
    const w = mountInput({ modelValue: 15, storedUnit: 'psi' })
    await unitButton(w, 'bar').trigger('click')
    expect((box(w).element as HTMLInputElement).value).toBe('1.034')
    await unitButton(w, 'psi').trigger('click')
    expect((box(w).element as HTMLInputElement).value).toBe('15')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })

  it('keeps what is being typed while the parent echoes the stored value back', async () => {
    const w = mountInput({ modelValue: null, storedUnit: 'psi' })
    await unitButton(w, 'bar').trigger('click')
    await box(w).setValue('0.8')
    await w.setProps({ modelValue: emitted(w).at(-1) })
    expect((box(w).element as HTMLInputElement).value).toBe('0.8')
  })

  it('follows a new value from outside (a reset form, a reloaded step)', async () => {
    const w = mountInput({ modelValue: 10, storedUnit: 'psi' })
    await w.setProps({ modelValue: null })
    expect((box(w).element as HTMLInputElement).value).toBe('')
    expect(w.find('[data-testid="pressure-other"]').exists()).toBe(false)
    await w.setProps({ modelValue: '12.00' })
    expect((box(w).element as HTMLInputElement).value).toBe('12')
  })

  it('passes id and listeners to the box, so a label and a save-on-blur still work', async () => {
    let blurred = 0
    const w = mountInput({ modelValue: 10 }, { onBlur: () => { blurred += 1 } })
    expect(box(w).attributes('id')).toBe('p')
    await box(w).trigger('blur')
    expect(blurred).toBe(1)
  })

  it('shows its placeholder in the unit shown', async () => {
    const w = mountInput({ modelValue: null, storedUnit: 'psi', placeholder: 15 })
    expect(box(w).attributes('placeholder')).toBe('15')
    await unitButton(w, 'bar').trigger('click')
    expect(box(w).attributes('placeholder')).toBe('1.03')
  })
})
