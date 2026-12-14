/**
 * The mash step editor's required boxes are required (#676, item 1).
 *
 * Temperature and Duration are marked `*`, but the editor's own check only
 * compared them with their limits, and an emptied box (the `""` that
 * `v-model.number` leaves) is not below 0 or above 100. The step was saved
 * with no temperature or duration. It is refused now, like an empty name.
 * The reasons are shown in the dialog (#685), not in a window.alert.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

const dialog = () => document.body.querySelector<HTMLElement>('[role="dialog"]')

const buttonIn = (root: ParentNode, label: string) => {
  const found = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)
  if (!found) throw new Error(`no "${label}" button`)
  return found as HTMLButtonElement
}

let wrapper: VueWrapper<any> | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

const refusal = () => dialog()?.querySelector('[role="alert"]')?.textContent ?? ''

const type = async (id: string, value: string) => {
  const box = dialog()!.querySelector<HTMLInputElement>(`#${id}`)!
  box.value = value
  box.dispatchEvent(new Event('input'))
  await nextTick()
}

/** Opens the editor, fills it in with `boxes` and presses Save Step. */
const saveNewStep = async (boxes: Record<string, string>) => {
  wrapper = mount(MashStepDesigner, { attachTo: document.body, props: { modelValue: [] } })
  await settle()
  buttonIn(document.body, 'Add First Step').click()
  await settle()
  await type('stepName', 'Mash In')
  for (const [id, value] of Object.entries(boxes)) await type(id, value)
  buttonIn(dialog()!, 'Save Step').click()
  await settle()
}

describe('the mash step editor (#676)', () => {
  it.each([
    ['stepTemp', 'Temperature is required'],
    ['stepTime', 'Duration is required'],
  ])('refuses an empty %s and keeps the editor open', async (id, message) => {
    await saveNewStep({ [id]: '' })
    expect(refusal()).toContain(message)
    expect(wrapper!.emitted('update:modelValue')).toBeUndefined()
    expect(dialog()).not.toBeNull()
  })

  it('names both when both are empty', async () => {
    await saveNewStep({ stepTemp: '', stepTime: '  ' })
    expect(refusal()).toContain('Temperature is required')
    expect(refusal()).toContain('Duration is required')
  })

  it('still takes an empty ramp, and a 0 temperature or duration', async () => {
    await saveNewStep({ stepTemp: '0', stepTime: '0', rampTime: '' })
    expect(refusal()).toBe('')
    const [[steps]] = wrapper!.emitted('update:modelValue') as [[Array<Record<string, unknown>>]]
    expect(steps[0]).toMatchObject({ name: 'Mash In', step_temp: 0, step_time: 0 })
  })
})
