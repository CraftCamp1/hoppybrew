/**
 * The mash dialogs work from the keyboard (#654, items 2 and 3).
 *
 *  - The template picker's cards were clickable `div`s: a keyboard user could
 *    only Continue from scratch or Cancel. They are a radio group now -- one
 *    Tab stop, the arrow keys move the choice, each option named by its
 *    template and described by its description.
 *  - The step editor sent focus back to the button that opened it, but the
 *    "Add First Step" button is gone once there is a step, so focus fell to
 *    the page body. It goes to the new step instead.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'

const step = (name: string) => ({
  name,
  type: 'Infusion',
  step_temp: 66,
  step_time: 60,
})

const TEMPLATES = [
  {
    id: 'single_infusion_medium',
    name: 'Single Infusion - Medium Body',
    description: 'One rest at 66',
    grain_temp: 20,
    tun_temp: 20,
    sparge_temp: 76,
    ph: 5.4,
    notes: '',
    steps: [step('Saccharification')],
  },
  {
    id: 'step_mash',
    name: 'Step Mash',
    description: 'Protein rest, then two sugar rests',
    grain_temp: 20,
    tun_temp: 20,
    sparge_temp: 76,
    ph: 5.3,
    notes: '',
    steps: [step('Protein'), step('Beta'), step('Alpha')],
  },
]

/** Radix moves focus and restores it on timers and animation frames. */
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

const textOf = (ids: string | null) =>
  (ids ?? '')
    .split(' ')
    .map((id) => document.getElementById(id)?.textContent?.trim())
    .join(' ')

let wrapper: VueWrapper | null = null

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({
      ok: true,
      status: 200,
      statusText: 'OK',
      json: () => Promise.resolve(TEMPLATES),
    }))
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('the mash template picker from the keyboard (#654)', () => {
  const openPicker = async () => {
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    return wrapper
  }

  const radios = () => [...dialog()!.querySelectorAll<HTMLInputElement>('input[type="radio"]')]

  it('offers the choices as one radio group: scratch first, then each template', async () => {
    await openPicker()
    const group = dialog()!.querySelector<HTMLElement>('[role="radiogroup"]')
    expect(group, 'no radio group').toBeTruthy()
    expect(textOf(group!.getAttribute('aria-labelledby'))).toBe('Template')

    const options = radios()
    expect(options).toHaveLength(3)
    expect(new Set(options.map((r) => r.name)).size).toBe(1)
    expect(options.map((r) => textOf(r.getAttribute('aria-labelledby')))).toEqual(['Start from Scratch', 'Single Infusion - Medium Body', 'Step Mash'])
    expect(textOf(options[2].getAttribute('aria-describedby'))).toBe('Protein rest, then two sugar rests')
  })

  it('starts on "Start from Scratch", which has focus when the picker opens', async () => {
    await openPicker()
    const [scratch] = radios()
    expect(scratch.checked).toBe(true)
    expect(document.activeElement).toBe(scratch)
  })

  it('a template chosen from the keyboard is the one used', async () => {
    const picker = await openPicker()
    const [, , stepMash] = radios()
    // What an arrow key does to a radio group: the next one is focused and
    // checked, and the browser sends it a click (which fires change).
    stepMash.focus()
    stepMash.click()
    await nextTick()

    expect(stepMash.checked).toBe(true)
    expect(radios()[0].checked).toBe(false)
    const nameBox = dialog()!.querySelector<HTMLInputElement>('#customName')!
    expect(nameBox.value).toBe('Step Mash')

    buttonIn(dialog()!, 'Use Template').click()
    const [template, name] = picker.emitted('template-selected')![0] as [{ id: string }, string]
    expect(template.id).toBe('step_mash')
    expect(name).toBe('Step Mash')
  })

  it('going back to "Start from Scratch" continues with an empty profile', async () => {
    const picker = await openPicker()
    radios()[1].click()
    await nextTick()
    radios()[0].click()
    await nextTick()

    expect(dialog()!.querySelector('#customName')).toBeNull()
    buttonIn(dialog()!, 'Continue').click()
    expect(picker.emitted('start-from-scratch')).toHaveLength(1)
    expect(picker.emitted('template-selected')).toBeUndefined()
  })

  it('tabs in order: the choice, the profile name, Cancel, Use Template', async () => {
    await openPicker()
    radios()[1].click()
    await nextTick()
    const order = [...dialog()!.querySelectorAll<HTMLElement>('input:not([type="radio"]), button, input[type="radio"]:checked')]
      .map((el) => ((el as HTMLInputElement).type === 'radio' ? 'choice' : el.id || el.textContent?.trim() || el.getAttribute('aria-label') || '?'))
      .filter((label) => label !== 'Close' && label !== '?')
    expect(order).toEqual(['choice', 'customName', 'Cancel', 'Use Template'])
  })
})

describe('the mash step editor gives focus somewhere sensible (#654)', () => {
  const mountDesigner = async (steps: ReturnType<typeof step>[]) => {
    wrapper = mount(MashStepDesigner, {
      attachTo: document.body,
      props: {
        modelValue: steps,
        'onUpdate:modelValue': (value: unknown) => wrapper!.setProps({ modelValue: value }),
      },
    })
    await settle()
    return wrapper
  }

  const addStep = async (opener: HTMLButtonElement, name: string) => {
    opener.focus()
    opener.click()
    await settle()
    const nameBox = dialog()!.querySelector<HTMLInputElement>('#stepName')!
    nameBox.value = name
    nameBox.dispatchEvent(new Event('input'))
    await nextTick()
    buttonIn(dialog()!, 'Save Step').click()
    await settle()
  }

  it('after the first step, focus is on that step, not the page body', async () => {
    await mountDesigner([])
    await addStep(buttonIn(document.body, 'Add First Step'), 'Mash In')

    expect(dialog()).toBeNull()
    const active = document.activeElement as HTMLElement
    expect(active).not.toBe(document.body)
    expect(active.getAttribute('aria-label')).toBe('Step 1: Mash In')
    expect(active.textContent).toContain('Mash In')
  })

  it('the step that has focus is the way on to its own buttons', async () => {
    await mountDesigner([])
    await addStep(buttonIn(document.body, 'Add First Step'), 'Mash In')
    const row = document.activeElement as HTMLElement
    expect(row.tabIndex).toBe(-1)
    const labels = [...row.querySelectorAll('button')].map((b) => b.getAttribute('aria-label'))
    expect(labels).toEqual(['Move step 1 up', 'Move step 1 down', 'Edit step 1', 'Delete step 1'])
  })

  it('Add Step in the header still gets focus back after a later step', async () => {
    await mountDesigner([step('Mash In')])
    const add = buttonIn(document.body, 'Add Step')
    await addStep(add, 'Mash Out')
    expect(document.activeElement).toBe(add)
  })

  it('cancelling the first step goes back to Add First Step', async () => {
    await mountDesigner([])
    const first = buttonIn(document.body, 'Add First Step')
    first.focus()
    first.click()
    await settle()
    buttonIn(dialog()!, 'Cancel').click()
    await settle()
    expect(document.activeElement).toBe(first)
  })
})
