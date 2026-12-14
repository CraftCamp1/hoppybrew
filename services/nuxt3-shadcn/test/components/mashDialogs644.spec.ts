/**
 * The mash template picker and the mash step editor are real dialogs (#644).
 *
 * Both were hand-made overlays: a `div` over the page with no `role=dialog`,
 * no focus trap and no Escape, so a keyboard user tabbed straight out of them
 * into the page underneath and a screen reader was never told a dialog had
 * opened. They are on the shared shadcn `Dialog` now. What is checked here:
 *
 *  - the dialog is announced (`role=dialog`, named by its title);
 *  - focus moves into it on open and Tab cannot leave it;
 *  - Escape closes it, and focus goes back to the button that opened it;
 *  - a click on the dimmed page outside does NOT close it -- the overlays
 *    never did, and the step editor would lose what was typed;
 *  - the #641 sizing: never taller than 90% of the visible screen;
 *  - what the buttons did is unchanged (Cancel, Save Step, Continue).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'

const TEMPLATES = [
  {
    id: 'single_infusion_medium',
    name: 'Single Infusion - Medium Body',
    description: 'One rest',
    grain_temp: 20,
    tun_temp: 20,
    sparge_temp: 76,
    ph: 5.4,
    notes: '',
    steps: [
      { name: 'Saccharification', type: 'Infusion', step_temp: 66, step_time: 60 },
    ],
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
  const found = [...root.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === label
  )
  if (!found) throw new Error(`no "${label}" button`)
  return found as HTMLButtonElement
}

const press = (target: EventTarget, key: string, init: KeyboardEventInit = {}) =>
  target.dispatchEvent(
    new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...init })
  )

/** The dialog's accessible name: the text of the element it is labelled by. */
const nameOf = (element: HTMLElement) => {
  const id = element.getAttribute('aria-labelledby')
  return id ? document.getElementById(id)?.textContent?.trim() : undefined
}

/** Tab from the last focusable element: a trap sends focus back to the first. */
const tabsOutOf = (container: HTMLElement) => {
  const focusable = [
    ...container.querySelectorAll<HTMLElement>(
      'button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])'
    ),
  ]
  const last = focusable.at(-1)!
  last.focus()
  press(last, 'Tab')
  return !container.contains(document.activeElement)
}

/** A page with a button that opens the picker, the way newMash.vue does. */
const PickerPage = defineComponent({
  components: { MashTemplateSelector },
  setup() {
    const open = ref(false)
    const closed = ref(0)
    return { open, closed }
  },
  template: `<div>
    <button id="opener" @click="open = true">Use Template</button>
    <MashTemplateSelector v-if="open" @close="open = false; closed++" />
  </div>`,
})

let wrapper: VueWrapper<any> | null = null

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

describe('the mash template picker (#644)', () => {
  const openPicker = async () => {
    wrapper = mount(PickerPage, { attachTo: document.body })
    const opener = document.getElementById('opener') as HTMLButtonElement
    opener.focus()
    opener.click()
    await settle()
    return opener
  }

  it('is a dialog named by its title', async () => {
    await openPicker()
    const box = dialog()
    expect(box, 'no role=dialog').toBeTruthy()
    expect(nameOf(box!)).toBe('Choose Mash Profile Template')
  })

  it('takes focus and keeps it inside', async () => {
    await openPicker()
    const box = dialog()!
    expect(box.contains(document.activeElement)).toBe(true)
    expect(tabsOutOf(box)).toBe(false)
  })

  it('closes on Escape and gives focus back to the button that opened it', async () => {
    const opener = await openPicker()
    press(document.activeElement!, 'Escape')
    await settle()

    expect(wrapper!.vm.closed).toBe(1)
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(opener)
  })

  it('closes on Cancel, also returning focus', async () => {
    const opener = await openPicker()
    buttonIn(dialog()!, 'Cancel').click()
    await settle()

    expect(wrapper!.vm.closed).toBe(1)
    expect(document.activeElement).toBe(opener)
  })

  it('stays open on a click outside it, as the overlay did', async () => {
    await openPicker()
    document.body.dispatchEvent(
      new PointerEvent('pointerdown', { bubbles: true, cancelable: true })
    )
    await settle()
    expect(wrapper!.vm.closed).toBe(0)
    expect(dialog()).toBeTruthy()
  })

  it('is never taller than 90% of the visible screen (#641)', async () => {
    await openPicker()
    const classes = [...dialog()!.classList]
    expect(classes).toContain('max-h-[90dvh]')
    // The shared sheet allows 100dvh on a phone; this one keeps its 90dvh.
    expect(classes).toContain('max-sm:!max-h-[90dvh]')
    expect(classes).toContain('overflow-y-auto')
  })

  it('still lists the templates and emits the chosen one', async () => {
    const picker = mount(MashTemplateSelector, { attachTo: document.body })
    wrapper = picker
    await settle()
    const box = dialog()!
    const card = [...box.querySelectorAll('h4')].find(
      (h) => h.textContent === 'Single Infusion - Medium Body'
    )!
    card.click()
    await nextTick()
    buttonIn(box, 'Use Template').click()

    const [template, name] = picker.emitted('template-selected')![0] as [
      { id: string },
      string,
    ]
    expect(template.id).toBe('single_infusion_medium')
    expect(name).toBe('Single Infusion - Medium Body')
  })
})

describe('the mash step editor (#644)', () => {
  const STEPS = [
    { name: 'Mash In', type: 'Infusion', step_temp: 65, step_time: 60 },
  ]

  const mountDesigner = async () => {
    wrapper = mount(MashStepDesigner, {
      attachTo: document.body,
      props: {
        modelValue: STEPS,
        'onUpdate:modelValue': (value: unknown) =>
          wrapper!.setProps({ modelValue: value }),
      },
    })
    await settle()
    return wrapper
  }

  const openAdd = async () => {
    const add = buttonIn(document.body, 'Add Step')
    add.focus()
    add.click()
    await settle()
    return add
  }

  it('is a dialog named by its title', async () => {
    await mountDesigner()
    expect(dialog()).toBeNull()
    await openAdd()
    const box = dialog()
    expect(box, 'no role=dialog').toBeTruthy()
    expect(nameOf(box!)).toBe('Add Mash Step')
  })

  it('takes focus and keeps it inside', async () => {
    await mountDesigner()
    await openAdd()
    const box = dialog()!
    expect(box.contains(document.activeElement)).toBe(true)
    expect(tabsOutOf(box)).toBe(false)
  })

  it('closes on Escape without adding a step, and focus goes back to Add Step', async () => {
    const designer = await mountDesigner()
    const add = await openAdd()
    press(document.activeElement!, 'Escape')
    await settle()

    expect(dialog()).toBeNull()
    expect(designer.emitted('update:modelValue')).toBeUndefined()
    expect(document.activeElement).toBe(add)
  })

  it('stays open on a click outside it, keeping what was typed', async () => {
    await mountDesigner()
    await openAdd()
    const nameBox = dialog()!.querySelector<HTMLInputElement>('#stepName')!
    nameBox.value = 'Protein Rest'
    nameBox.dispatchEvent(new Event('input'))
    document.body.dispatchEvent(
      new PointerEvent('pointerdown', { bubbles: true, cancelable: true })
    )
    await settle()
    expect(dialog()).toBeTruthy()
    expect(dialog()!.querySelector<HTMLInputElement>('#stepName')!.value).toBe(
      'Protein Rest'
    )
  })

  it('still adds the step on Save Step, and returns focus', async () => {
    const designer = await mountDesigner()
    const add = await openAdd()
    const nameBox = dialog()!.querySelector<HTMLInputElement>('#stepName')!
    nameBox.value = 'Mash Out'
    nameBox.dispatchEvent(new Event('input'))
    await nextTick()
    buttonIn(dialog()!, 'Save Step').click()
    await settle()

    expect(dialog()).toBeNull()
    expect(designer.emitted('update:modelValue')![0][0]).toEqual([
      ...STEPS,
      {
        name: 'Mash Out',
        type: 'Infusion',
        step_temp: 66,
        step_time: 60,
        ramp_time: 2,
        description: '',
      },
    ])
    expect(document.activeElement).toBe(add)
  })

  it('edits a step in place', async () => {
    const designer = await mountDesigner()
    const edit = buttonIn(document.body, '✏️')
    edit.focus()
    edit.click()
    await settle()
    expect(nameOf(dialog()!)).toBe('Edit Mash Step')
    const temp = dialog()!.querySelector<HTMLInputElement>('#stepTemp')!
    temp.value = '67'
    temp.dispatchEvent(new Event('input'))
    await nextTick()
    buttonIn(dialog()!, 'Save Step').click()
    await settle()

    expect(designer.emitted('update:modelValue')![0][0]).toEqual([
      { ...STEPS[0], step_temp: 67 },
    ])
    expect(document.activeElement).toBe(edit)
  })

  it('is never taller than 90% of the visible screen (#641)', async () => {
    await mountDesigner()
    await openAdd()
    const classes = [...dialog()!.classList]
    expect(classes).toContain('max-h-[90dvh]')
    expect(classes).toContain('max-sm:!max-h-[90dvh]')
    expect(classes).toContain('overflow-y-auto')
  })
})
