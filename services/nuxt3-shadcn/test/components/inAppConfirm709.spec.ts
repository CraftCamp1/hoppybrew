/**
 * The app's own "Are you sure?" in the mash and fermentation profile screens
 * (#709), and a step-count badge that stays put on hover.
 *
 *  1. `ConfirmDialog` asks in an AlertDialog and answers once it has closed,
 *     with focus back on the button that opened it: true for Delete, false
 *     for Cancel or Escape.
 *  2. Deleting a mash step, a fermentation profile step, a mash profile or a
 *     fermentation profile asked with the browser's `confirm()`. It asks in
 *     the app now; Cancel sends nothing and keeps the row.
 *  3. A refused fermentation profile delete took the row off the list (the
 *     reply was not looked at). The row stays and the reason is said once,
 *     above the list.
 *  4. The step-count and step-type badges took the Badge default's
 *     `hover:bg-primary/80`, so a hovered pill turned the theme colour. They
 *     have no hover style now.
 *  5. No `confirm(` / `alert(` / `prompt(` is left in the mash components or
 *     the profile pages.
 *
 * The real pages and composables run over a stubbed `fetch`.
 */
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, resolve as resolvePath } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'
import MashTemplateSelector from '@/components/mash/MashTemplateSelector.vue'
import FermentationEditPage from '@/pages/profiles/fermentation/[id].vue'
import FermentationListPage from '@/pages/profiles/fermentation/index.vue'
import MashListPage from '@/pages/profiles/mash/index.vue'
import { useToast } from '@/composables/useToast'

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/', params: { id: '7' }, query: {} }),
}))

/** Radix moves focus and restores it on timers and animation frames. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

const confirmBox = () => document.body.querySelector<HTMLElement>('[role="alertdialog"]')

const buttonIn = (root: ParentNode, label: string) => {
  const found = [...root.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === label || b.getAttribute('aria-label') === label
  )
  if (!found) throw new Error(`no "${label}" button`)
  return found as HTMLButtonElement
}

/** Presses a button of the open "Are you sure?" dialog. */
const answer = async (label: 'Delete' | 'Cancel') => {
  const box = confirmBox()
  if (!box) throw new Error('no confirm dialog is open')
  buttonIn(box, label).click()
  await settle()
}

type Reply = { status: number; body?: unknown }
let replies: Record<string, Reply>
let sent: { method: string; url: string }[]
let nativeConfirm: ReturnType<typeof vi.fn>

beforeEach(() => {
  replies = {}
  sent = []
  useToast().clear()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  nativeConfirm = vi.fn(() => true)
  vi.stubGlobal('confirm', nativeConfirm)
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      sent.push({ method, url })
      const key = Object.keys(replies)
        .sort((a, b) => b.length - a.length)
        .find((k) => {
          const [m, path] = k.includes(' ') ? k.split(' ') : ['GET', k]
          return m === method && url.endsWith(path)
        })
      const reply = key ? replies[key] : { status: 200, body: {} }
      return {
        ok: reply.status < 400,
        status: reply.status,
        statusText: reply.status < 400 ? 'OK' : 'Error',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => reply.body ?? {},
        text: async () => JSON.stringify(reply.body ?? {}),
      } as unknown as Response
    })
  )
})

let wrapper: VueWrapper<any> | null = null
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  useToast().clear()
  document.body.innerHTML = ''
})

const deletes = () => sent.filter((s) => s.method === 'DELETE')
const stubs = {
  Icon: true,
  NuxtLink: { props: ['to', 'href'], template: '<a :href="to || href"><slot /></a>' },
}

describe('1. ConfirmDialog', () => {
  const Host = defineComponent({
    setup(_, { expose }) {
      const dialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
      const answers = ref<boolean[]>([])
      const ask = async () => {
        const ok = await dialog.value!.ask({
          title: 'Delete this step?',
          description: 'Step 2, "Rest", is taken off the schedule.',
        })
        answers.value.push(ok)
      }
      expose({ answers })
      return () =>
        h('div', [
          h('button', { id: 'opener', onClick: ask }, 'Remove'),
          h(ConfirmDialog, { ref: dialog }),
        ])
    },
  })

  const openIt = async () => {
    wrapper = mount(Host, { attachTo: document.body })
    const opener = document.getElementById('opener') as HTMLButtonElement
    opener.focus()
    opener.click()
    await settle()
    return opener
  }

  it('asks in the app, with the question and what happens', async () => {
    await openIt()
    const box = confirmBox()!
    expect(box).not.toBeNull()
    expect(box.textContent).toContain('Delete this step?')
    expect(box.textContent).toContain('Step 2, "Rest", is taken off the schedule.')
    expect(nativeConfirm).not.toHaveBeenCalled()
  })

  it('answers true for Delete, after closing, with focus back on the opener', async () => {
    const opener = await openIt()
    await answer('Delete')
    expect(confirmBox()).toBeNull()
    expect(wrapper!.vm.answers).toEqual([true])
    expect(document.activeElement).toBe(opener)
  })

  it('answers false for Cancel, and for Escape', async () => {
    const opener = await openIt()
    await answer('Cancel')
    expect(wrapper!.vm.answers).toEqual([false])
    expect(document.activeElement).toBe(opener)

    opener.click()
    await settle()
    confirmBox()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await settle()
    expect(confirmBox()).toBeNull()
    expect(wrapper!.vm.answers).toEqual([false, false])
  })

  it('starts on Cancel, so Enter alone does not delete', async () => {
    await openIt()
    expect(document.activeElement?.textContent?.trim()).toBe('Cancel')
  })
})

describe('2a. deleting a mash step', () => {
  const step = (name: string) => ({ name, type: 'Infusion', step_temp: 66, step_time: 60 })

  const mountDesigner = async () => {
    wrapper = mount(MashStepDesigner, {
      attachTo: document.body,
      props: {
        modelValue: [step('Mash In'), step('Rest')],
        'onUpdate:modelValue': (value: unknown) => wrapper!.setProps({ modelValue: value }),
      },
    })
    await settle()
    const del = buttonIn(document.body, 'Delete step 2')
    del.focus()
    del.click()
    await settle()
    return del
  }

  it('asks in the app, naming the step', async () => {
    await mountDesigner()
    expect(nativeConfirm).not.toHaveBeenCalled()
    expect(confirmBox()!.textContent).toContain('Rest')
  })

  it('Cancel keeps the step, and focus on its Delete', async () => {
    const del = await mountDesigner()
    await answer('Cancel')
    expect(wrapper!.props('modelValue')).toHaveLength(2)
    expect(document.activeElement).toBe(del)
  })

  it('Delete takes it off', async () => {
    await mountDesigner()
    await answer('Delete')
    expect(wrapper!.props('modelValue')).toEqual([step('Mash In')])
  })
})

describe('2b. deleting a fermentation profile step', () => {
  const PROFILE = {
    id: 7,
    name: 'Ale',
    description: '',
    is_pressurized: false,
    is_template: false,
    steps: [
      { id: 3, fermentation_profile_id: 7, step_order: 1, name: 'Primary', step_type: 'primary', temperature: '18.00', duration_days: 7, ramp_days: null, pressure_psi: null },
      { id: 4, fermentation_profile_id: 7, step_order: 2, name: 'Cold crash', step_type: 'cold_crash', temperature: '2.00', duration_days: 2, ramp_days: 1, pressure_psi: null },
    ],
  }

  const mountPage = async () => {
    replies['/fermentation-profiles/7'] = { status: 200, body: structuredClone(PROFILE) }
    wrapper = mount(FermentationEditPage, { attachTo: document.body, global: { stubs } })
    await settle()
    wrapper.findAll('button[title="Remove step"]')[1].element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await settle()
  }

  it('asks in the app, naming the step', async () => {
    await mountPage()
    expect(nativeConfirm).not.toHaveBeenCalled()
    expect(confirmBox()!.textContent).toContain('Cold crash')
  })

  it('Cancel sends nothing and keeps the step', async () => {
    await mountPage()
    await answer('Cancel')
    expect(deletes()).toEqual([])
    expect(wrapper!.find('#step-temp-1').exists()).toBe(true)
  })

  it('Delete deletes it', async () => {
    await mountPage()
    await answer('Delete')
    expect(deletes().map((d) => d.url)).toEqual(['/api/fermentation-steps/4'])
    expect(wrapper!.find('#step-temp-1').exists()).toBe(false)
  })
})

describe('2c. deleting a mash profile from the list', () => {
  const MASH = [
    { id: '1', name: 'Single Infusion 66C', grain_temp: 20, sparge_temp: 76, ph: 5.4, notes: '' },
    { id: '2', name: 'Step Mash Lager', grain_temp: 18, sparge_temp: 77, ph: 5.3, notes: '' },
  ]

  const mountPage = async () => {
    replies['/mash'] = { status: 200, body: MASH }
    wrapper = mount(MashListPage, { attachTo: document.body, global: { stubs } })
    await settle()
    buttonIn(wrapper.element, 'Delete').click()
    await settle()
  }

  it('asks in the app, naming the profile', async () => {
    await mountPage()
    expect(nativeConfirm).not.toHaveBeenCalled()
    expect(confirmBox()!.textContent).toContain('Single Infusion 66C')
  })

  it('Cancel sends nothing; Delete deletes and takes the row off', async () => {
    await mountPage()
    await answer('Cancel')
    expect(deletes()).toEqual([])
    expect(wrapper!.findAll('tbody tr')).toHaveLength(2)

    buttonIn(wrapper!.element, 'Delete').click()
    await settle()
    await answer('Delete')
    expect(deletes().map((d) => d.url)).toEqual(['/api/mash/1'])
    expect(wrapper!.findAll('tbody tr')).toHaveLength(1)
  })
})

describe('2d/3. deleting a fermentation profile from the list', () => {
  const PROFILES = [
    { id: 1, name: 'Ale 18C', description: '', is_pressurized: false, is_template: false, steps: [] },
    { id: 2, name: 'Lager Pressure', description: '', is_pressurized: true, is_template: false, steps: [] },
  ]

  const mountPage = async () => {
    replies['/fermentation-profiles'] = { status: 200, body: PROFILES }
    wrapper = mount(FermentationListPage, { attachTo: document.body, global: { stubs } })
    await settle()
    buttonIn(wrapper.element, 'Delete').click()
    await settle()
  }

  it('asks in the app, naming the profile', async () => {
    await mountPage()
    expect(nativeConfirm).not.toHaveBeenCalled()
    expect(confirmBox()!.textContent).toContain('Ale 18C')
  })

  it('Cancel sends nothing; Delete deletes and takes the row off', async () => {
    await mountPage()
    await answer('Cancel')
    expect(deletes()).toEqual([])

    buttonIn(wrapper!.element, 'Delete').click()
    await settle()
    await answer('Delete')
    expect(deletes().map((d) => d.url)).toEqual(['/api/fermentation-profiles/1'])
    expect(wrapper!.findAll('tbody tr')).toHaveLength(1)
  })

  it('a refused delete keeps the row and says why once, above the list', async () => {
    replies['DELETE /fermentation-profiles/1'] = { status: 409, body: { detail: 'Used by a batch' } }
    await mountPage()
    await answer('Delete')
    expect(wrapper!.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper!.get('[role="alert"]').text()).toContain('Used by a batch')
    expect(useToast().toasts.value).toHaveLength(0)
  })
})

describe('4. the step badges do not change colour on hover', () => {
  const hoverClasses = (el: Element) => [...el.classList].filter((c) => c.startsWith('hover:'))

  it('the picker\'s step-count pill', async () => {
    const TEMPLATES = [
      { id: 'one', name: 'One Rest', description: '', grain_temp: 20, tun_temp: 20, sparge_temp: 76, ph: 5.4, notes: '', steps: [{ name: 'Rest', type: 'Infusion', step_temp: 66, step_time: 60 }] },
    ]
    replies['/mash/templates'] = { status: 200, body: TEMPLATES }
    replies['/templates'] = { status: 200, body: TEMPLATES }
    wrapper = mount(MashTemplateSelector, { attachTo: document.body })
    await settle()
    const pill = [...document.body.querySelectorAll('div')].find((d) => d.textContent?.trim() === '1 step')
    expect(pill).toBeTruthy()
    expect(hoverClasses(pill!)).toEqual([])
    expect(pill!.className).toContain('bg-green-100')
    expect(pill!.className).toContain('dark:bg-green-900')
  })

  it('the designer\'s step-type pill', async () => {
    wrapper = mount(MashStepDesigner, {
      attachTo: document.body,
      props: { modelValue: [{ name: 'Rest', type: 'Infusion', step_temp: 66, step_time: 60 }] },
    })
    await settle()
    const pill = [...document.body.querySelectorAll('div')].find((d) => d.textContent?.trim() === 'Infusion')
    expect(pill).toBeTruthy()
    expect(hoverClasses(pill!)).toEqual([])
    expect(pill!.className).toContain('bg-blue-100')
  })
})

describe('5. no browser dialogs left in the mash components and profile pages', () => {
  const root = resolvePath(__dirname, '../..')
  const vueFiles = (dir: string): string[] =>
    readdirSync(dir).flatMap((name) => {
      const path = join(dir, name)
      if (statSync(path).isDirectory()) return vueFiles(path)
      return name.endsWith('.vue') ? [path] : []
    })
  // Comments may still tell the story; code may not call them.
  const code = (source: string) =>
    source
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/(^|[^:])\/\/.*$/gm, '$1')

  const files = [...vueFiles(join(root, 'components/mash')), ...vueFiles(join(root, 'pages/profiles'))]

  it.each(files.map((f) => [f.slice(root.length + 1), f]))('%s', (_name, file) => {
    expect(code(readFileSync(file, 'utf8'))).not.toMatch(/(^|[^.\w])(window\.)?(confirm|alert|prompt)\(/m)
  })
})
