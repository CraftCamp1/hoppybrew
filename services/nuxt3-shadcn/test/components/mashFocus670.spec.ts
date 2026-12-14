/**
 * The new mash profile page from the keyboard, the rest (#670).
 *
 *  1. The template picker opens with the page, so there is no button to give
 *     focus back to: after Continue (or Cancel) focus fell to the page body.
 *     It goes to the Profile Name field.
 *  2. Deleting a step removed the focused Delete button, and focus fell to
 *     the page body. It goes to the step now in that place, else the one
 *     before, else "Add First Step".
 *  3. A template name that is taken was refused with a message in the page's
 *     own error box, behind the dialog. The message is in the dialog now,
 *     and the dialog stays open on the name field.
 *  4. The picker's focus trap wraps to the first tabbable element, which was
 *     the first radio, "Start from Scratch", focused but not chosen. Only the
 *     chosen radio is a Tab stop now, so a wrap lands on the choice.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'
import NewMash from '@/pages/profiles/mash/newMash.vue'
import { useToast } from '@/composables/useToast'

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

const step = (name: string) => ({ name, type: 'Infusion', step_temp: 66, step_time: 60 })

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

const TAKEN = 'A mash profile named "Step Mash" already exists'

/** Radix moves focus and restores it on timers and animation frames. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

const dialog = () => document.body.querySelector<HTMLElement>('[role="dialog"]')

const buttonIn = (root: ParentNode, label: string) => {
  const found = [...root.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === label || b.getAttribute('aria-label') === label
  )
  if (!found) throw new Error(`no "${label}" button`)
  return found as HTMLButtonElement
}

const radios = () => [...dialog()!.querySelectorAll<HTMLInputElement>('input[type="radio"]')]

let wrapper: VueWrapper<any> | null = null
let posts: string[]

beforeEach(() => {
  posts = []
  useToast().clear()
  router.push.mockReset()
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => p,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      if ((init.method || 'GET').toUpperCase() === 'POST') {
        posts.push(url)
        return { ok: false, status: 409, statusText: 'Conflict', json: async () => ({ detail: TAKEN }) }
      }
      return { ok: true, status: 200, statusText: 'OK', json: async () => TEMPLATES }
    })
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  useToast().clear()
  document.body.innerHTML = ''
})

const passThrough = { template: '<div><slot /></div>' }

const mountPage = async () => {
  wrapper = mount(NewMash, {
    attachTo: document.body,
    global: {
      stubs: { Tabs: passThrough, TabsList: passThrough, TabsTrigger: passThrough, TabsContent: passThrough },
    },
  })
  await settle()
  return wrapper
}

describe('1. the picker that opens with the page hands focus to the form (#670)', () => {
  it('Continue on "Start from Scratch" puts focus on Profile Name', async () => {
    await mountPage()
    expect(document.activeElement).toBe(radios()[0])
    buttonIn(dialog()!, 'Continue').click()
    await settle()
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(document.getElementById('name'))
  })

  it('Cancel does the same', async () => {
    await mountPage()
    buttonIn(dialog()!, 'Cancel').click()
    await settle()
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(document.getElementById('name'))
  })

  it('opened again from "Use Template", focus still goes back to that button', async () => {
    await mountPage()
    buttonIn(dialog()!, 'Cancel').click()
    await settle()
    const reopen = buttonIn(document.body, 'Use Template')
    reopen.focus()
    reopen.click()
    await settle()
    buttonIn(dialog()!, 'Cancel').click()
    await settle()
    expect(document.activeElement).toBe(reopen)
  })
})

describe('2. deleting a step keeps focus in the list (#670)', () => {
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

  // The app asks in its own dialog (#709); `answer` is the button pressed.
  const remove = async (n: number, answer: 'Delete' | 'Cancel' = 'Delete') => {
    const del = buttonIn(document.body, `Delete step ${n}`)
    del.focus()
    del.click()
    await settle()
    const asked = document.body.querySelector<HTMLElement>('[role="alertdialog"]')
    if (!asked) throw new Error('the delete was not asked about')
    buttonIn(asked, answer).click()
    await settle()
  }

  it('goes to the step that moves up into its place', async () => {
    await mountDesigner([step('Mash In'), step('Rest'), step('Mash Out')])
    await remove(2)
    const active = document.activeElement as HTMLElement
    expect(active.getAttribute('aria-label')).toBe('Step 2: Mash Out')
  })

  it('goes to the step before when the last one is deleted', async () => {
    await mountDesigner([step('Mash In'), step('Rest')])
    await remove(2)
    const active = document.activeElement as HTMLElement
    expect(active.getAttribute('aria-label')).toBe('Step 1: Mash In')
  })

  it('goes to "Add First Step" when no step is left', async () => {
    await mountDesigner([step('Mash In')])
    await remove(1)
    expect(document.activeElement).toBe(buttonIn(document.body, 'Add First Step'))
  })

  it('stays on Delete when the delete is not confirmed', async () => {
    await mountDesigner([step('Mash In'), step('Rest')])
    const del = buttonIn(document.body, 'Delete step 2')
    await remove(2, 'Cancel')
    expect(document.activeElement).toBe(del)
    expect(wrapper!.props('modelValue')).toHaveLength(2)
  })
})

describe('3. a template name that is taken is refused inside the dialog (#670)', () => {
  const chooseStepMash = async () => {
    await mountPage()
    radios()[2].click()
    await nextTick()
    buttonIn(dialog()!, 'Use Template').click()
    await settle()
  }

  it('shows the reason in the dialog, keeps it open and puts focus on the name', async () => {
    await chooseStepMash()
    expect(posts).toEqual(['/api/mash/from-template/step_mash?custom_name=Step%20Mash'])
    expect(router.push).not.toHaveBeenCalled()

    expect(dialog(), 'the dialog closed').not.toBeNull()
    const alert = dialog()!.querySelector('[role="alert"]')
    expect(alert?.textContent).toContain(TAKEN)

    const name = dialog()!.querySelector<HTMLInputElement>('#customName')!
    expect(document.activeElement).toBe(name)
    // Selected, so a new name can be typed over it.
    expect([name.selectionStart, name.selectionEnd]).toEqual([0, 'Step Mash'.length])
    expect(name.getAttribute('aria-invalid')).toBe('true')
    expect(name.getAttribute('aria-describedby')).toBe(alert!.id)
  })

  it('says it once: no toast, and not in the page behind the dialog', async () => {
    await chooseStepMash()
    expect(useToast().toasts.value).toEqual([])
    const outside = document.body.textContent!.replace(dialog()!.textContent!, '')
    expect(outside).not.toContain(TAKEN)
  })

  it('a new name clears the message', async () => {
    await chooseStepMash()
    const name = dialog()!.querySelector<HTMLInputElement>('#customName')!
    name.value = 'Step Mash 2'
    name.dispatchEvent(new Event('input'))
    await nextTick()
    expect(dialog()!.querySelector('[role="alert"]')).toBeNull()
    expect(name.hasAttribute('aria-invalid')).toBe(false)
  })
})

describe('4. a wrap of the picker focus trap lands on the choice (#670)', () => {
  it('only the chosen radio is a Tab stop', async () => {
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    expect(radios().map((r) => r.tabIndex)).toEqual([0, -1, -1])
    radios()[2].click()
    await nextTick()
    expect(radios().map((r) => r.tabIndex)).toEqual([-1, -1, 0])
  })

  it('Tab from the last element goes to the chosen template', async () => {
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    const stepMash = radios()[2]
    stepMash.focus()
    stepMash.click()
    await nextTick()

    const close = buttonIn(dialog()!, 'Close')
    close.focus()
    close.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true }))
    await settle()

    expect(document.activeElement).toBe(stepMash)
    expect(stepMash.checked).toBe(true)
    expect(radios()[0].checked).toBe(false)
  })
})
