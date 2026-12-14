/**
 * "Start from Scratch" then "Continue" in the mash template chooser opens the
 * new-mash-profile form, empty (#498).
 *
 * "Start from Scratch" is the card selected when the chooser opens, and it is
 * represented by no template at all -- which `useTemplate()` took for "nothing
 * selected" and answered with alert('Please select a template'). Only the ✕
 * or Cancel reached the form.
 *
 * The real chooser is mounted inside the real page, over a stubbed `fetch`
 * for its template list. The chooser is the shared dialog (#644), which
 * renders into <body>, so its buttons are looked up there. The step designer is a stand-in that shows how many
 * steps the page holds and can add one, and the tabs render every panel, so
 * "empty" can be read off the screen.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  DOMWrapper,
  enableAutoUnmount,
  flushPromises,
  mount,
} from '@vue/test-utils'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import NewMash from '@/pages/profiles/mash/newMash.vue'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

vi.mock('~/components/mash/MashStepDesigner.vue', () => ({
  default: {
    name: 'MashStepDesigner',
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: `<div>
      <span data-testid="step-count">{{ modelValue.length }}</span>
      <button data-testid="add-step" @click="$emit('update:modelValue', [...modelValue, { name: 'Rest', step_temp: 66, step_time: 60 }])">add</button>
    </div>`,
  },
}))

// Each test's dialog leaves <body> with its wrapper.
enableAutoUnmount(afterEach)

const passThrough = { template: '<div><slot /></div>' }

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
    steps: [{ name: 'Saccharification', type: 'Infusion', step_temp: 66, step_time: 60 }],
  },
]

const mountPage = async () => {
  const wrapper = mount(NewMash, {
    attachTo: document.body,
    global: {
      stubs: {
        Tabs: passThrough,
        TabsList: passThrough,
        TabsTrigger: passThrough,
        TabsContent: passThrough,
      },
    },
  })
  await flushPromises()
  return wrapper
}

type Wrapper = Awaited<ReturnType<typeof mountPage>>

// The page's own buttons and the dialog's, wherever they are rendered.
const button = (_wrapper: Wrapper | unknown, label: string) => {
  const found = [...document.body.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === label
  )
  if (!found) throw new Error(`no "${label}" button`)
  return new DOMWrapper(found)
}

const nameInput = (wrapper: Wrapper) =>
  wrapper.find<HTMLInputElement>('input#name').element

describe('mash template chooser: Start from Scratch (#498)', () => {
  let alertSpy: ReturnType<typeof vi.spyOn>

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
    alertSpy = vi.spyOn(window, 'alert').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    document.body.innerHTML = ''
  })

  it('opens the empty form on Continue, without an alert', async () => {
    const wrapper = await mountPage()
    expect(wrapper.findComponent(MashTemplateSelector).exists()).toBe(true)

    await button(wrapper, 'Continue').trigger('click')
    await flushPromises()

    expect(alertSpy).not.toHaveBeenCalled()
    expect(wrapper.findComponent(MashTemplateSelector).exists()).toBe(false)
    expect(nameInput(wrapper).value).toBe('')
    expect(wrapper.get('[data-testid="step-count"]').text()).toBe('0')
  })

  it('empties a form that was filled in before the chooser was reopened', async () => {
    const wrapper = await mountPage()
    await button(wrapper, 'Cancel').trigger('click')
    await flushPromises()

    await wrapper.find('input#name').setValue('Half-written profile')
    await wrapper.get('[data-testid="add-step"]').trigger('click')
    expect(wrapper.get('[data-testid="step-count"]').text()).toBe('1')

    await button(wrapper, 'Use Template').trigger('click')
    await flushPromises()
    await button(wrapper, 'Continue').trigger('click')
    await flushPromises()

    expect(alertSpy).not.toHaveBeenCalled()
    expect(wrapper.findComponent(MashTemplateSelector).exists()).toBe(false)
    expect(nameInput(wrapper).value).toBe('')
    expect(wrapper.get('[data-testid="step-count"]').text()).toBe('0')
  })
})

describe('MashTemplateSelector', () => {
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
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('emits start-from-scratch for the Start from Scratch card', async () => {
    const wrapper = mount(MashTemplateSelector)
    await flushPromises()

    await button(wrapper, 'Continue').trigger('click')

    expect(wrapper.emitted('start-from-scratch')).toHaveLength(1)
    expect(wrapper.emitted('template-selected')).toBeUndefined()
  })

  it('still emits the chosen template, with its name, for a template card', async () => {
    const wrapper = mount(MashTemplateSelector)
    await flushPromises()

    const card = [...document.body.querySelectorAll('h4')].find(
      (h) => h.textContent === 'Single Infusion - Medium Body'
    )!
    await new DOMWrapper(card).trigger('click')
    await button(wrapper, 'Use Template').trigger('click')

    expect(wrapper.emitted('start-from-scratch')).toBeUndefined()
    const [template, name] = wrapper.emitted('template-selected')![0] as [
      { id: string },
      string,
    ]
    expect(template.id).toBe('single_infusion_medium')
    expect(name).toBe('Single Infusion - Medium Body')
  })
})
