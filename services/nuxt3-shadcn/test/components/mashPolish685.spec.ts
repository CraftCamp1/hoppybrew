/**
 * Mash template picker and step designer polish (#685), and their badges in
 * dark mode (found by the #180 audit).
 *
 *  1. "Use Template" stayed enabled while its request ran: a double press
 *     sent two requests, and the second was refused as a taken name. It is
 *     disabled (and says "Creating...") until the answer is in.
 *  2. An emptied name was answered with alert('Please provide a name...'),
 *     though the server names the profile after its template then. An empty
 *     name is sent as no name now.
 *  3. The step designer's checks were a `window.alert`. They are shown in the
 *     dialog, which stays open.
 *  4. The step-count and step-type badges were light pills in dark mode too.
 *     Each has a dark fill now, with its text at 4.5:1 or more; light mode
 *     keeps its colours.
 *
 * The real page and picker run over a stubbed `fetch`.
 */
import { readFileSync } from 'node:fs'
import { resolve as resolvePath } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import colors from 'tailwindcss/colors'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'
import NewMash from '@/pages/profiles/mash/newMash.vue'

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

const step = (name: string, type = 'Infusion') => ({ name, type, step_temp: 66, step_time: 60 })

const template = (id: string, name: string, steps: ReturnType<typeof step>[]) => ({
  id,
  name,
  description: `${name} schedule`,
  grain_temp: 20,
  tun_temp: 20,
  sparge_temp: 76,
  ph: 5.4,
  notes: '',
  steps,
})

const TEMPLATES = [
  template('single', 'Single Infusion', [step('Saccharification')]),
  template('three', 'Three Rests', [step('Protein'), step('Beta'), step('Alpha')]),
  template('five', 'Five Rests', [step('A'), step('B'), step('C'), step('D'), step('E')]),
]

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

const radios = () => [...dialog()!.querySelectorAll<HTMLInputElement>('input[type="radio"]')]

let wrapper: VueWrapper<any> | null = null
let posts: string[]
/** Answers the POST that is waiting, with this status. */
let answerPost: ((status: number) => void) | null

beforeEach(() => {
  posts = []
  answerPost = null
  router.push.mockReset()
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => p,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn((input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      if ((init.method || 'GET').toUpperCase() === 'POST') {
        posts.push(url)
        return new Promise((resolve) => {
          answerPost = (status) =>
            resolve({
              ok: status < 400,
              status,
              statusText: 'x',
              json: async () => (status < 400 ? { id: '42' } : { detail: 'Taken' }),
            })
        })
      }
      return Promise.resolve({ ok: true, status: 200, statusText: 'OK', json: async () => TEMPLATES })
    })
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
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
}

const chooseThreeRests = async () => {
  radios()[2].click()
  await nextTick()
}

describe('1. "Use Template" while its request runs (#685)', () => {
  it('a double press sends one request', async () => {
    await mountPage()
    await chooseThreeRests()
    const use = buttonIn(dialog()!, 'Use Template')
    use.click()
    await nextTick()
    use.click()
    await settle()
    expect(posts).toHaveLength(1)
  })

  it('is disabled and says so until the answer is in, then usable again', async () => {
    await mountPage()
    await chooseThreeRests()
    buttonIn(dialog()!, 'Use Template').click()
    await settle()
    const pending = buttonIn(dialog()!, 'Creating...')
    expect(pending.disabled).toBe(true)

    answerPost!(409)
    await settle()
    const again = buttonIn(dialog()!, 'Use Template')
    expect(again.disabled).toBe(false)
    expect(dialog()!.querySelector('[role="alert"]')?.textContent).toContain('Taken')
  })

  it('goes to the new profile when it is made', async () => {
    await mountPage()
    await chooseThreeRests()
    buttonIn(dialog()!, 'Use Template').click()
    await settle()
    answerPost!(201)
    await settle()
    expect(router.push).toHaveBeenCalledWith('/profiles/mash/42')
  })
})

describe('2. an empty template name (#685)', () => {
  const emptyName = async () => {
    const name = dialog()!.querySelector<HTMLInputElement>('#customName')!
    name.value = '   '
    name.dispatchEvent(new Event('input'))
    await nextTick()
  }

  it('the picker takes it, with no alert, as no name', async () => {
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {})
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    await chooseThreeRests()
    await emptyName()
    buttonIn(dialog()!, 'Use Template').click()
    await nextTick()
    expect(alert).not.toHaveBeenCalled()
    const [chosen, name] = wrapper.emitted('template-selected')![0] as [{ id: string }, string]
    expect(chosen.id).toBe('three')
    expect(name).toBe('')
  })

  it('the page sends it without custom_name, so the server uses the template name', async () => {
    vi.spyOn(window, 'alert').mockImplementation(() => {})
    await mountPage()
    await chooseThreeRests()
    await emptyName()
    buttonIn(dialog()!, 'Use Template').click()
    await settle()
    expect(posts).toEqual(['/api/mash/from-template/three'])
  })

  it('says what an empty name does, and is not marked required', async () => {
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    await chooseThreeRests()
    const label = dialog()!.querySelector('label[for="customName"]')!
    expect(label.textContent).not.toContain('*')
    expect(dialog()!.textContent).toContain("Leave it empty to use the template's name")
    expect(dialog()!.querySelector<HTMLInputElement>('#customName')!.placeholder).toBe('Three Rests')
  })
})

describe('3. the step designer says its checks in the dialog (#685)', () => {
  const openEditor = async (steps: ReturnType<typeof step>[] = []) => {
    wrapper = mount(MashStepDesigner, { attachTo: document.body, props: { modelValue: steps } })
    await settle()
    buttonIn(document.body, steps.length ? 'Add Step' : 'Add First Step').click()
    await settle()
  }

  const type = async (id: string, value: string) => {
    const box = dialog()!.querySelector<HTMLInputElement>(`#${id}`)!
    box.value = value
    box.dispatchEvent(new Event('input'))
    await nextTick()
  }

  const messages = () => dialog()!.querySelector('[role="alert"]')

  it('no alert: the reasons are in the open dialog', async () => {
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {})
    await openEditor()
    await type('stepTemp', '150')
    buttonIn(dialog()!, 'Save Step').click()
    await settle()
    expect(alert).not.toHaveBeenCalled()
    expect(dialog()).not.toBeNull()
    expect(messages()?.textContent).toContain('Step name is required')
    expect(messages()?.textContent).toContain('Temperature must be between 0°C and 100°C')
    expect(wrapper!.emitted('update:modelValue')).toBeUndefined()
  })

  it('a save that passes closes the dialog; the next open starts without messages', async () => {
    await openEditor()
    buttonIn(dialog()!, 'Save Step').click()
    await settle()
    expect(messages()).not.toBeNull()
    await type('stepName', 'Mash In')
    buttonIn(dialog()!, 'Save Step').click()
    await settle()
    expect(wrapper!.emitted('update:modelValue')).toHaveLength(1)

    await wrapper!.setProps({ modelValue: [step('Mash In')] })
    buttonIn(document.body, 'Add Step').click()
    await settle()
    expect(dialog()).not.toBeNull()
    expect(messages()).toBeNull()
  })

  it('has no unused Select imports', () => {
    const source = readFileSync(resolvePath(__dirname, '../../components/mash/MashStepDesigner.vue'), 'utf8')
    expect(source).not.toMatch(/components\/ui\/select/)
  })
})

// ---------------------------------------------------------------- badges

const palette = colors as unknown as Record<string, Record<string, string>>

const luminance = (hex: string) => {
  const channel = (i: number) => {
    const v = parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(0) + 0.7152 * channel(1) + 0.0722 * channel(2)
}

const hexOf = (cls: string, prefix: string) => {
  const [, hue, shade] = cls.slice(prefix.length).match(/^([a-z]+)-(\d+)$/) ?? []
  const hex = palette[hue]?.[shade]
  if (!hex || !hex.startsWith('#')) throw new Error(`not an opaque Tailwind colour: ${cls}`)
  return hex
}

/** WCAG contrast of the badge's text on its fill, for `dark:` or light. */
const contrast = (classes: string[], dark: boolean) => {
  const pick = (kind: 'bg' | 'text') => {
    const prefix = `${dark ? 'dark:' : ''}${kind}-`
    const found = classes.find((c) => c.startsWith(prefix) && /-\d+$/.test(c))
    if (!found) throw new Error(`no ${prefix} class in "${classes.join(' ')}"`)
    return hexOf(found, prefix)
  }
  const [a, b] = [luminance(pick('bg')), luminance(pick('text'))].sort((x, y) => y - x)
  return (a + 0.05) / (b + 0.05)
}

const lightClasses = (classes: string[]) =>
  classes.filter((c) => /^(bg|text|border)-[a-z]+-\d+$/.test(c)).sort()

describe('4. the step-count badges in dark mode (#685, #180)', () => {
  const badges = async () => {
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    return TEMPLATES.map((t) => {
      const heading = document.getElementById(`mash-template-${t.id}`)!
      return [...heading.parentElement!.querySelector('.rounded-full')!.classList]
    })
  }

  it('keeps the light colours', async () => {
    expect((await badges()).map(lightClasses)).toEqual([
      ['bg-green-100', 'text-green-800'],
      ['bg-blue-100', 'text-blue-800'],
      ['bg-purple-100', 'text-purple-800'],
    ])
  })

  it('has a dark fill with text at 4.5:1 or more', async () => {
    for (const classes of await badges()) {
      expect(contrast(classes, true)).toBeGreaterThanOrEqual(4.5)
    }
  })
})

describe('4. the step-type badges in dark mode (#685, #180)', () => {
  const badges = async () => {
    wrapper = mount(MashStepDesigner, {
      attachTo: document.body,
      props: {
        modelValue: [
          step('One', 'Infusion'),
          step('Two', 'Temperature'),
          step('Three', 'Decoction'),
          step('Four', 'Other'),
        ],
      },
    })
    await settle()
    return [...document.querySelectorAll('[data-step-row] h4 + .rounded-full')].map((b) => [...b.classList])
  }

  it('keeps the light colours', async () => {
    expect((await badges()).map(lightClasses)).toEqual([
      ['bg-blue-100', 'border-blue-300', 'text-blue-800'],
      ['bg-orange-100', 'border-orange-300', 'text-orange-800'],
      ['bg-purple-100', 'border-purple-300', 'text-purple-800'],
      ['bg-gray-100', 'border-gray-300', 'text-gray-800'],
    ])
  })

  it('has a dark fill with text at 4.5:1 or more', async () => {
    const all = await badges()
    expect(all).toHaveLength(4)
    for (const classes of all) {
      expect(contrast(classes, true)).toBeGreaterThanOrEqual(4.5)
      expect(classes.some((c) => c.startsWith('dark:border-'))).toBe(true)
    }
  })
})
