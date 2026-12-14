/**
 * A dialog that asks to be wider than 512px is wider than 512px.
 *
 * The shared dialog (`components/ui/dialog/DialogContent.vue`) carries
 * `max-w-lg`, and a caller's own `class` is added next to it, not merged with
 * it. Two classes that set the same property are settled by their order in
 * the stylesheet, and Tailwind happens to emit `max-w-lg` after `max-w-2xl`,
 * `max-w-3xl` and `max-w-4xl`. So `<DialogContent class="max-w-4xl">` had no
 * effect at all: the dialog stayed 512px wide on a desktop, with a four-column
 * form or a table squeezed inside it. (`max-w-md`, `max-w-sm` and `max-w-xl`
 * happen to come later and do work, which is why nobody noticed.)
 *
 * A breakpoint variant is emitted after every plain utility, so
 * `sm:max-w-...` does win, and nothing below `sm` is affected -- there the
 * dialog is a full-width sheet anyway (see DialogPhoneSheet.spec.ts). The
 * dialogs whose content did not fit 512px use that form now. This file pins
 * both halves: the stylesheet order that explains the bug, and the dialogs.
 *
 * jsdom does no layout; the measured half is in
 * `tests/smoke/dialogPhone.smoke.spec.ts` (the desktop test at the end).
 */
import { createRequire } from 'node:module'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const read = (file: string) => readFileSync(join(frontendRoot, file), 'utf8')

const require = createRequire(join(frontendRoot, 'package.json'))
const loadConfig = require('tailwindcss/loadConfig')
const tailwind = require('tailwindcss')
const postcss = require('postcss')
const config = loadConfig(join(frontendRoot, 'tailwind.config.js'))

const compile = async (classes: string): Promise<string> => {
  const result = await postcss([
    tailwind({
      ...config,
      content: [{ raw: `<div class="${classes}"></div>` }],
    }),
  ]).process('@tailwind utilities;', { from: undefined })
  return result.css.replace(/\s+/g, ' ')
}

/** The widths that lose to the dialog's own `max-w-lg` when written bare. */
const INEFFECTIVE = ['max-w-2xl', 'max-w-3xl', 'max-w-4xl', 'max-w-5xl']

/** Every `<DialogContent ...>` opening tag in a file, with its class. */
const dialogContents = (source: string): string[] =>
  [...source.matchAll(/<DialogContent\b[^>]*>/g)].map((match) => match[0])

const classOf = (tag: string): string =>
  /\bclass="([^"]*)"/.exec(tag)?.[1] ?? ''

describe('the stylesheet order behind it', () => {
  it('puts max-w-lg after the wider plain utilities, so those lose', async () => {
    const css = await compile(`max-w-lg ${INEFFECTIVE.join(' ')}`)
    const base = css.indexOf('.max-w-lg {')
    expect(base).toBeGreaterThan(-1)
    for (const utility of INEFFECTIVE) {
      const at = css.indexOf(`.${utility} {`)
      expect(at, utility).toBeGreaterThan(-1)
      expect(at, `${utility} is emitted before max-w-lg`).toBeLessThan(base)
    }
  })

  it('puts a breakpoint variant after max-w-lg, so that wins', async () => {
    const css = await compile(
      'max-w-lg sm:max-w-3xl sm:max-w-[min(56rem,calc(100vw-2rem))]'
    )
    const base = css.indexOf('.max-w-lg {')
    expect(css.indexOf('.sm\\:max-w-3xl {')).toBeGreaterThan(base)
    const arbitrary = css.search(
      /max-width: min\(56rem,\s*calc\(100vw\s*-\s*2rem\)\)/
    )
    expect(arbitrary).toBeGreaterThan(base)
    // And only from `sm` up: the phone sheet is not touched.
    expect(css.slice(base)).toMatch(/@media \(min-width: 640px\)/)
  })
})

describe('the dialogs that did not fit 512px', () => {
  // file -> the title that identifies the dialog, and the width it now gets
  // on a desktop. Each was measured at 1280px before and after.
  const WIDENED: Array<[file: string, marker: string, width: string]> = [
    [
      'components/profiles/equipment/EquipmentNewProfileDialog.vue',
      'Create Equipment Profile',
      'sm:max-w-[min(56rem,calc(100vw-2rem))]',
    ],
    [
      'components/batch/BatchTaskEditDialog.vue',
      "task ? 'Edit Task' : 'New Task'",
      'sm:max-w-[min(48rem,calc(100vw-2rem))]',
    ],
    [
      'pages/inventory/manage.vue',
      'Transaction History',
      'sm:max-w-[min(42rem,calc(100vw-2rem))]',
    ],
    // A five-column products table; opened from a supplier's menu since #591.
    [
      'components/suppliers/SupplierProductsDialog.vue',
      '- Products',
      'sm:max-w-[min(56rem,calc(100vw-2rem))]',
    ],
    // Hand-made overlays until #644, which were max-w-4xl and max-w-2xl wide:
    // the same widths on the shared dialog.
    [
      'components/mash/MashTemplateSelector.vue',
      'Choose Mash Profile Template',
      'sm:max-w-[min(56rem,calc(100vw-2rem))]',
    ],
    [
      'components/mash/MashStepDesigner.vue',
      'Mash Step</DialogTitle',
      'sm:max-w-[min(42rem,calc(100vw-2rem))]',
    ],
  ]

  it.each(WIDENED)('%s: "%s" is wider from sm up', (file, marker, width) => {
    const source = read(file)
    const tag = dialogContents(source).find((candidate) =>
      source
        .slice(source.indexOf(candidate), source.indexOf(candidate) + 600)
        .includes(marker)
    )
    expect(tag, `the dialog titled ${marker}`).toBeTruthy()
    const classes = classOf(tag!).split(/\s+/)
    expect(classes).toContain(width)
    // No bare width left beside it to mislead the next reader.
    expect(classes.filter((token) => /^max-w-/.test(token))).toEqual([])
  })

  it('never ask for more than the screen less a margin', () => {
    for (const [, , width] of WIDENED) {
      expect(width).toMatch(/^sm:max-w-\[min\(\d+rem,calc\(100vw-2rem\)\)\]$/)
    }
  })
})

describe('new dialogs', () => {
  const vueFiles = (directory: string): string[] =>
    readdirSync(join(frontendRoot, directory), { withFileTypes: true }).flatMap(
      (entry) => {
        const path = join(directory, entry.name)
        if (entry.isDirectory()) return vueFiles(path)
        return entry.name.endsWith('.vue') ? [path] : []
      }
    )

  /**
   * Dialogs that still carry a bare, ineffective width, left exactly as they
   * are rather than restyled. The list may only shrink: a new dialog that
   * needs room has to say `sm:max-w-...`.
   */
  const KNOWN_BARE = [
    // Looked at on a 1280px screen: these fit the 512px they really get
    // (two-column forms, or lists that wrap).
    // The water page's create/edit form and its viewer, split out of
    // pages/profiles/water.vue (#66): the same two dialogs, one file each.
    'components/profiles/water/WaterProfileFormDialog.vue: max-w-2xl',
    'components/profiles/water/WaterProfileViewDialog.vue: max-w-2xl',
    'components/profiles/equipment/EquipmentEditDialog.vue: max-w-2xl', // Edit Equipment Profile
    'components/suppliers/SupplierScraperConfigDialog.vue: max-w-2xl', // Configure Scraper
    'components/tools/HopScheduleOptimizer.vue: max-w-2xl', // substitutions
  ]

  it('do not rely on a bare width the shared dialog overrides', () => {
    const offenders: string[] = []
    for (const file of [...vueFiles('components'), ...vueFiles('pages')]) {
      if (file.startsWith('components/ui/')) continue
      for (const tag of dialogContents(read(file))) {
        const bare = classOf(tag)
          .split(/\s+/)
          .filter((token) => INEFFECTIVE.includes(token))
        if (bare.length) offenders.push(`${file}: ${bare.join(' ')}`)
      }
    }
    expect([...new Set(offenders)].sort()).toEqual([...KNOWN_BARE].sort())
  })
})
