/**
 * The References page's Import and Export dialogs (#642, #634).
 *
 * Each dialog put a bare `<button>` inside `<AlertDialogTrigger>` (itself a
 * button), and the page wrapped the whole dialog in `<Button as-child>`. The
 * result was a button inside a button: the page's button classes landed
 * nowhere, so both controls showed as plain text, and only the 24px inner
 * button opened its dialog. The dialog's `open` was also one-way (`:open`
 * without the update), so Escape and the overlay could not close it.
 *
 * These mount the real radix dialogs (no stubs) and check what the brewer
 * meets: one full-size outline button per dialog, a dialog that opens from it
 * and closes again, a failed import or export that stays on screen with its
 * reason, and no nested trigger pattern anywhere in the app.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ExportReferenceDialog from '@/components/XML/ExportReferenceDialog.vue'
import ImportReferenceDialog from '@/components/XML/ImportReferenceDialog.vue'
import { resetUploadLimits } from '@/composables/useUploadLimits'
import { useViewMode } from '@/composables/useViewMode'
import References from '@/pages/references/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

const LIMITS = { xml_import: 10 * 1024 * 1024 }

/** `/upload-limits` answers LIMITS, `/references` an empty list, the rest `status`/`body`. */
const answerWith = (status: number, body: unknown = {}) => {
  const fetch = vi.fn(async (url: string) => {
    const u = String(url)
    if (u.endsWith('/upload-limits')) {
      return { ok: true, status: 200, statusText: '', json: async () => LIMITS }
    }
    if (u.endsWith('/references')) {
      return { ok: true, status: 200, statusText: '', json: async (): Promise<unknown> => [] }
    }
    return {
      ok: status >= 200 && status < 300,
      status,
      statusText: '',
      json: async () => body,
      blob: async () => new Blob(['<references/>'], { type: 'application/xml' }),
    }
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

let wrapper: VueWrapper | null = null

beforeEach(() => {
  resetUploadLimits()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), back: vi.fn() }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => p,
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  answerWith(200)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const STUBS = {
  Icon: { props: ['name'], template: '<span class="icon" :data-icon="name" />' },
  NuxtLink: { template: '<a><slot /></a>' },
}

const mountDialog = (component: any) => {
  wrapper = mount(component, { attachTo: document.body, global: { stubs: STUBS } })
  return wrapper
}

const dialogEl = () => document.querySelector('[role="alertdialog"]') as HTMLElement | null

const buttonNamed = (root: ParentNode, name: string) =>
  [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === name) as
    | HTMLButtonElement
    | undefined

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 0))
  await flushPromises()
}

describe.each([
  ['Import References', ImportReferenceDialog],
  ['Export References', ExportReferenceDialog],
] as const)('the %s dialog', (label, component) => {
  it('is one full-size outline button, not a button inside a button', () => {
    mountDialog(component)
    const buttons = document.querySelectorAll('button')
    expect(buttons).toHaveLength(1)
    expect(document.querySelectorAll('button button')).toHaveLength(0)
    const trigger = buttons[0]
    expect(trigger.textContent?.trim()).toBe(label)
    // The shared Button's outline variant and default height.
    expect(trigger.className).toContain('border-input')
    expect(trigger.className).toContain('h-10')
    expect(trigger.getAttribute('aria-haspopup')).toBe('dialog')
  })

  it('opens from the button and closes again on Escape', async () => {
    mountDialog(component)
    document.querySelector('button')!.click()
    await settle()
    expect(dialogEl()).not.toBeNull()

    dialogEl()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await settle()
    expect(dialogEl()).toBeNull()
  })

  it('closes on Cancel', async () => {
    mountDialog(component)
    document.querySelector('button')!.click()
    await settle()
    buttonNamed(dialogEl()!, 'Cancel')!.click()
    await settle()
    expect(dialogEl()).toBeNull()
  })
})

async function openImportWith(content: string) {
  mountDialog(ImportReferenceDialog)
  document.querySelector('button')!.click()
  await settle()
  const input = dialogEl()!.querySelector('input[type="file"]') as HTMLInputElement
  Object.defineProperty(input, 'files', {
    value: [new File([content], 'refs.xml', { type: 'application/xml' })],
    configurable: true,
  })
  input.dispatchEvent(new Event('change'))
  await settle()
  buttonNamed(dialogEl()!, 'Import')!.click()
  await settle()
}

const XML = '<references><reference><name>A</name><url>https://example.org/a</url></reference></references>'

describe('importing', () => {
  it('closes and asks the list to reload after a successful import', async () => {
    answerWith(200, { message: 'ok', imported_records: 1, skipped_records: 0 })
    await openImportWith(XML)
    await vi.waitFor(() => expect(wrapper!.emitted('imported')).toHaveLength(1))
    await settle()
    expect(dialogEl()).toBeNull()
  })

  it('stays open with the reason when the server refuses the file', async () => {
    answerWith(400, { detail: 'Provided file is not valid XML: no element found' })
    await openImportWith('<references>')
    await vi.waitFor(() =>
      expect(dialogEl()?.querySelector('[role="status"]')?.textContent).toContain(
        'Provided file is not valid XML'
      )
    )
    expect(wrapper!.emitted('imported')).toBeUndefined()
  })

  it('starts clean when reopened: no old message, no old file', async () => {
    answerWith(400, { detail: 'Provided file is not valid XML' })
    await openImportWith('<references>')
    await vi.waitFor(() => expect(dialogEl()?.querySelector('[role="status"]')).not.toBeNull())
    buttonNamed(dialogEl()!, 'Cancel')!.click()
    await settle()

    const fetch = answerWith(200, {})
    buttonNamed(document, 'Import References')!.click()
    await settle()
    expect(dialogEl()!.querySelector('[role="status"]')).toBeNull()
    buttonNamed(dialogEl()!, 'Import')!.click()
    await settle()
    // Nothing was picked this time, so nothing is sent.
    expect(dialogEl()!.querySelector('[role="status"]')?.textContent).toContain('No file selected')
    expect(fetch.mock.calls.filter(([u]) => String(u).endsWith('/references/import'))).toHaveLength(0)
  })
})

describe('exporting', () => {
  it('downloads the XML and closes', async () => {
    const createObjectURL = vi.fn(() => 'blob:refs')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    answerWith(200)
    mountDialog(ExportReferenceDialog)
    document.querySelector('button')!.click()
    await settle()
    buttonNamed(dialogEl()!, 'Export')!.click()
    await vi.waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    await settle()
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    expect(dialogEl()).toBeNull()
  })

  it('frees the download URL a second later without looking up window again', async () => {
    // The late revokeObjectURL used to read `window.URL` when the timer fired;
    // after a test's page was torn down that threw "window is not defined" and
    // failed the whole run although every test had passed.
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:late'), revokeObjectURL }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    answerWith(200)
    mountDialog(ExportReferenceDialog)
    document.querySelector('button')!.click()
    await settle()
    buttonNamed(dialogEl()!, 'Export')!.click()
    await vi.waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    const wait = globalThis.setTimeout
    vi.stubGlobal('window', undefined)
    try {
      await new Promise((resolve) => wait(resolve, 1100))
    } finally {
      vi.unstubAllGlobals()
    }
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:late')
  })

  it('stays open with the reason when the export fails', async () => {
    answerWith(500, { detail: 'Database unavailable' })
    mountDialog(ExportReferenceDialog)
    document.querySelector('button')!.click()
    await settle()
    buttonNamed(dialogEl()!, 'Export')!.click()
    await vi.waitFor(() =>
      expect(dialogEl()?.querySelector('[role="status"]')?.textContent).toBeTruthy()
    )
    expect(dialogEl()).not.toBeNull()
  })
})

describe('the References page', () => {
  it('shows Import and Export as real buttons with nothing nested', async () => {
    wrapper = mount(References, { attachTo: document.body, global: { stubs: STUBS } })
    await settle()
    expect(document.querySelectorAll('button button, a button, button a')).toHaveLength(0)
    for (const name of ['Import References', 'Export References']) {
      const button = buttonNamed(document, name)
      expect(button, name).toBeDefined()
      expect(button!.className).toContain('border-input')
    }
  })
})

// --------------------------------------------------------------------------
// The same pattern anywhere else in the app
// --------------------------------------------------------------------------

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

const vueFiles = (dir: string): string[] =>
  readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return vueFiles(full)
    return name.endsWith('.vue') ? [full] : []
  })

/** App files only: the shadcn primitives in components/ui define the triggers. */
const APP_FILES = ['pages', 'components', 'layouts']
  .flatMap((d) => vueFiles(join(frontendRoot, d)))
  .filter((f) => !relative(frontendRoot, f).startsWith('components/ui/'))
  .concat([join(frontendRoot, 'app.vue')])

const AS_CHILD = /\bas-?[cC]hild\b/

describe('no trigger wraps another control anywhere in the app', () => {
  it('every *Trigger holding a button, link or component uses as-child', () => {
    const offenders: string[] = []
    const open = /<([A-Z][A-Za-z]*Trigger)\b([^>]*?)(\/?)>/gs
    for (const file of APP_FILES) {
      const source = readFileSync(file, 'utf8')
      for (const m of source.matchAll(open)) {
        const [, tag, attrs, selfClosing] = m
        if (selfClosing || AS_CHILD.test(attrs)) continue
        const end = source.indexOf(`</${tag}`, m.index! + m[0].length)
        const inner = source.slice(m.index! + m[0].length, end)
        if (/<(?!Icon\b|SelectValue\b)([A-Z]\w*|button|a|input|select)\b/.test(inner)) {
          offenders.push(`${relative(frontendRoot, file)}: <${tag}>`)
        }
      }
    }
    expect(offenders).toEqual([])
  })

  it('no <Button as-child> wraps a dialog component', () => {
    const offenders: string[] = []
    const wrap = /<Button\b([^>]*?)>\s*<([A-Z][\w.-]*Dialog)\b/gs
    for (const file of APP_FILES) {
      const source = readFileSync(file, 'utf8')
      for (const m of source.matchAll(wrap)) {
        if (AS_CHILD.test(m[1])) offenders.push(`${relative(frontendRoot, file)}: <${m[2]}>`)
      }
    }
    expect(offenders).toEqual([])
  })
})
