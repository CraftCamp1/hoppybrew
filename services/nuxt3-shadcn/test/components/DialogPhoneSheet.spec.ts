/**
 * Dialogs are a scrolling bottom sheet on a phone (#303).
 *
 * The shared dialog was one centred `max-w-lg` box at every width, with no
 * height limit and no scrolling: a form taller than a phone screen ran off
 * both ends of it and its Save button could not be reached. Below `sm` it is
 * now a sheet on the bottom edge, as wide as the screen, no taller than it,
 * that scrolls inside itself with the footer and the close button kept on
 * screen. From `sm` up it is what it was.
 *
 * jsdom does no layout, so the measured half of this -- that the sheet really
 * fits a 390x844 screen and its buttons really stay visible while it scrolls
 * -- is `tests/smoke/dialogPhone.smoke.spec.ts`, which drives the built app
 * in a browser. What is checked here is what that depends on:
 *
 *  - the desktop classes are untouched, to the letter;
 *  - every phone rule is inside the below-`sm` media query, so none of it can
 *    reach a desktop;
 *  - the pieces are in the DOM where the CSS expects them;
 *  - no dialog in the app overrides the padding or row gap the sheet's sticky
 *    close button is positioned by.
 */
import { createRequire } from 'node:module'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, nextTick } from 'vue'

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const read = (file: string) => readFileSync(join(frontendRoot, file), 'utf8')

const CONTENT_SOURCE = read('components/ui/dialog/DialogContent.vue')
const FOOTER_SOURCE = read('components/ui/dialog/DialogFooter.vue')

/** The dialog's classes as they were before the sheet, copied from main. */
const DESKTOP_CONTENT =
  'fixed left-[50%] top-[50%] z-50 grid w-full max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%] sm:rounded-lg'
const DESKTOP_CLOSE =
  'absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:pointer-events-none data-[state=open]:bg-accent data-[state=open]:text-muted-foreground'
const DESKTOP_FOOTER =
  'flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2'

const Harness = defineComponent({
  components: {
    UiDialog: Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
  },
  template: `
    <UiDialog :open="true">
      <DialogContent class="max-w-md">
        <DialogHeader>
          <DialogTitle>Edit</DialogTitle>
          <DialogDescription>Change it</DialogDescription>
        </DialogHeader>
        <input id="first-field" />
        <DialogFooter><button id="save">Save</button></DialogFooter>
      </DialogContent>
    </UiDialog>`,
})

let wrapper: VueWrapper | null = null
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
})

const openDialog = async (): Promise<HTMLElement> => {
  wrapper = mount(Harness, { attachTo: document.body })
  await nextTick()
  await nextTick()
  const dialog = document.body.querySelector<HTMLElement>('[role="dialog"]')
  expect(dialog, 'the dialog was not rendered').toBeTruthy()
  return dialog!
}

const phoneClasses = (classes: Iterable<string>) =>
  [...classes].filter((token) => token.startsWith('max-sm:'))

/** The variant for a phone held sideways: wider than `sm`, short (#180). */
const SHORT_SCREEN = '[@media(max-height:500px)]:'

describe('the dialog on a short screen', () => {
  it('is capped at the visible height and scrolls inside itself', async () => {
    const dialog = await openDialog()
    const short = [...dialog.classList].filter((token) => token.startsWith(SHORT_SCREEN))
    expect(short).toEqual([
      `${SHORT_SCREEN}max-h-[100dvh]`,
      `${SHORT_SCREEN}overflow-y-auto`,
      `${SHORT_SCREEN}overscroll-contain`,
    ])
  })
})

describe('the dialog on a desktop', () => {
  it('keeps the classes it had', async () => {
    const dialog = await openDialog()
    // The phone sheet (`max-sm:`) and the short-screen cap (a screen at most
    // 500px tall, a phone on its side) never apply to a desktop window.
    const rest = [...dialog.classList].filter(
      (token) =>
        !token.startsWith('max-sm:') &&
        !token.startsWith(SHORT_SCREEN) &&
        token !== 'max-w-md'
    )
    expect(rest).toEqual(DESKTOP_CONTENT.split(' '))
  })

  it('keeps the close button and the footer as they were', async () => {
    const dialog = await openDialog()
    const close = dialog.querySelector('button:has(.sr-only)')!
    const footer = dialog.querySelector('#save')!.parentElement!

    // A desktop with a mouse: neither the phone classes nor the finger ones
    // (`pointer-coarse:`, in any position) apply to it.
    const desktopOnly = (element: Element) =>
      [...element.classList].filter(
        (token) =>
          !token.startsWith('max-sm:') && !token.includes('pointer-coarse:')
      )
    expect(desktopOnly(close)).toEqual(DESKTOP_CLOSE.split(' '))
    expect(desktopOnly(footer)).toEqual(DESKTOP_FOOTER.split(' '))
  })

  it('gives the close button a 40px hit area for a finger, icon centred (#644)', async () => {
    // The route smoke's tap-target sweep found it 32x32 on a phone and 16x16
    // on a touch tablet. `pointer-coarse:` only: a mouse keeps the 16px cross.
    const dialog = await openDialog()
    const close = [...dialog.querySelector('button:has(.sr-only)')!.classList]
    for (const token of [
      'pointer-coarse:min-h-10',
      'pointer-coarse:min-w-10',
      'pointer-coarse:flex',
      'pointer-coarse:items-center',
      'pointer-coarse:justify-center',
      // From sm up the cross stays where it was: the 40px box grows 12px
      // past it to the right and the top instead of moving it.
      'sm:pointer-coarse:-mr-3',
      'sm:pointer-coarse:-mt-3',
    ]) {
      expect(close, token).toContain(token)
    }
  })

  it('takes the close button rail out of the layout', async () => {
    const dialog = await openDialog()
    const rail = dialog.querySelector('[data-dialog-close-rail]')!
    // `display: contents` from `sm` up: the button is positioned against the
    // dialog itself, exactly as when it was a direct child.
    expect([...rail.classList]).toContain('sm:contents')
    expect(
      [...rail.classList].filter((token) => token !== 'sm:contents')
    ).toEqual(phoneClasses(rail.classList))
  })
})

describe('the dialog on a phone', () => {
  it('is a bottom sheet as wide as the screen', async () => {
    const dialog = await openDialog()
    expect(phoneClasses(dialog.classList)).toEqual(
      expect.arrayContaining([
        'max-sm:bottom-0',
        'max-sm:top-auto',
        'max-sm:translate-y-0',
        'max-sm:!w-full',
        'max-sm:!max-w-none',
      ])
    )
  })

  it('is never taller than the visible screen, and scrolls', async () => {
    const dialog = await openDialog()
    expect(phoneClasses(dialog.classList)).toEqual(
      expect.arrayContaining([
        'max-sm:max-h-[100dvh]',
        'max-sm:overflow-y-auto',
      ])
    )
  })

  it('keeps the footer on screen while the sheet scrolls', async () => {
    const dialog = await openDialog()
    const footer = dialog.querySelector('#save')!.parentElement!
    expect(phoneClasses(footer.classList)).toEqual(
      expect.arrayContaining([
        'max-sm:sticky',
        'max-sm:-bottom-6',
        'max-sm:bg-background',
        // Important, so a `space-y-*` form around the footer cannot reset it.
        'max-sm:!-mb-6',
        'max-sm:pb-6',
      ])
    )
  })

  it('keeps the close button on screen while the sheet scrolls', async () => {
    const dialog = await openDialog()
    const rail = dialog.querySelector('[data-dialog-close-rail]')!
    expect(phoneClasses(rail.classList)).toEqual(
      expect.arrayContaining([
        'max-sm:sticky',
        'max-sm:top-0',
        'max-sm:order-first',
        'max-sm:h-0',
      ])
    )
    expect(rail.querySelector('button .sr-only')?.textContent).toBe('Close')
  })

  it('still focuses the form first: the close button stays last in the DOM', async () => {
    const dialog = await openDialog()
    const focusable = [...dialog.querySelectorAll('input, button')]
    expect(focusable[0].id).toBe('first-field')
    expect(focusable.at(-1)!.querySelector('.sr-only')?.textContent).toBe(
      'Close'
    )
    // The rail is moved to the top with CSS `order`, not by moving it.
    expect(dialog.lastElementChild).toBe(
      dialog.querySelector('[data-dialog-close-rail]')
    )
  })
})

describe('the phone rules', () => {
  const require = createRequire(join(frontendRoot, 'package.json'))
  const loadConfig = require('tailwindcss/loadConfig')
  const tailwind = require('tailwindcss')
  const postcss = require('postcss')
  const config = loadConfig(join(frontendRoot, 'tailwind.config.js'))

  const tokens = [
    ...new Set(
      [...`${CONTENT_SOURCE}\n${FOOTER_SOURCE}`.matchAll(/max-sm:[^\s'"]+/g)]
        .map((match) => match[0])
        // The prose in the comments names the prefix on its own.
        .filter((token) => token !== 'max-sm:' && !token.endsWith('`'))
    ),
  ]

  it('are all there to compile', () => {
    expect(tokens.length).toBeGreaterThan(20)
  })

  it('all sit inside the below-sm media query, so none reaches a desktop', async () => {
    const result = await postcss([
      tailwind({
        ...config,
        content: [{ raw: `<div class="${tokens.join(' ')}"></div>` }],
      }),
    ]).process('@tailwind utilities;', { from: undefined })

    const outside: string[] = []
    let inside = 0
    result.root.walkRules((rule: any) => {
      const parent = rule.parent
      if (parent?.type === 'atrule' && parent.name === 'keyframes') return
      if (
        parent?.type === 'atrule' &&
        parent.name === 'media' &&
        parent.params === 'not all and (min-width: 640px)'
      ) {
        inside += 1
        return
      }
      outside.push(rule.selector)
    })

    expect(outside).toEqual([])
    // One rule per class: none was dropped as unknown by Tailwind.
    expect(inside).toBe(tokens.length)
  })
})

describe('every dialog in the app', () => {
  const vueFiles = (directory: string): string[] =>
    readdirSync(join(frontendRoot, directory), { withFileTypes: true }).flatMap(
      (entry) => {
        const path = join(directory, entry.name)
        if (entry.isDirectory()) return vueFiles(path)
        return entry.name.endsWith('.vue') ? [path] : []
      }
    )

  const uses = ['components', 'pages', 'layouts']
    .flatMap(vueFiles)
    .filter((file) => !file.startsWith(join('components', 'ui')))
    .flatMap((file) =>
      [...read(file).matchAll(/<DialogContent\b([^>]*)>/g)].map((match) => ({
        file,
        classes: (match[1].match(/\bclass="([^"]*)"/)?.[1] ?? '').split(/\s+/),
      }))
    )

  it('is found by the scan', () => {
    expect(uses.length).toBeGreaterThan(40)
  })

  it('leaves the padding and row gap of the shared dialog alone', () => {
    // The sticky close button sits in a zero-height first row and relies on
    // the sheet's own top padding and 1rem gap to leave the content where it
    // was. A dialog that sets its own would shift its content on a phone.
    const offenders = uses
      .filter(({ classes }) =>
        classes.some((token) =>
          /^(!?)(p|px|py|pt|pb|gap|gap-y|space-y)-/.test(
            token.replace(/^([a-z-]+:)+/, '')
          )
        )
      )
      .map(({ file, classes }) => `${file}: ${classes.join(' ')}`)
    expect(offenders).toEqual([])
  })
})
