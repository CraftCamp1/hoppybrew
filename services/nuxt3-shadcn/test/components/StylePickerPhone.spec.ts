/**
 * The beer-style picker is usable on a phone (#303).
 *
 * The picker in batch planning is a list of styles beside a detail pane. The
 * list was a fixed 260px column at every width, so on a 390px phone -- where
 * the dialog is a full-width sheet with 342px inside it -- the detail pane
 * was left 64px: one word per line. Below `sm` the two are now stacked, each
 * the full width of the sheet, sharing its height two to three and scrolling
 * separately, and the sheet takes the whole screen so that both get some
 * height. From `sm` up nothing changes.
 *
 * The picker lived in `BatchPlanningPhase.vue`, far too large to mount here;
 * it is `components/batch/planning/StylePickerDialog.vue` since #66 split
 * that file. jsdom does no layout anyway, so this checks what the layout
 * depends on: the classes on the three elements, that the desktop ones are
 * untouched, and that every phone rule compiles into the below-`sm` media
 * query. It was measured in a
 * browser at 390x844 (list 340x193, detail 340x291, Confirm and Cancel on
 * screen), at 360x640 (list 310x111, detail 310x169) and at 1280x800
 * (identical to before).
 */
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const SOURCE = readFileSync(
  join(frontendRoot, 'components/batch/planning/StylePickerDialog.vue'),
  'utf8'
)

/** The class list of the element carrying a `data-testid`. */
const classesOf = (testId: string): string[] => {
  const tag = new RegExp(`<div\\b[^>]*data-testid="${testId}"[^>]*>`).exec(
    SOURCE
  )
  expect(tag, `the element marked ${testId}`).toBeTruthy()
  const classes = /\bclass="([^"]*)"/.exec(tag![0])
  expect(classes, `${testId} has a class`).toBeTruthy()
  return classes![1].split(/\s+/)
}

const desktop = (classes: string[]) =>
  classes.filter((token) => !token.startsWith('max-sm:'))
const phone = (classes: string[]) =>
  classes.filter((token) => token.startsWith('max-sm:'))

const BODY = classesOf('style-picker-body')
const LIST = classesOf('style-picker-list')
const DETAIL = classesOf('style-picker-detail')

describe('the style picker on a desktop', () => {
  it('is the same two columns as before', () => {
    expect(desktop(BODY)).toEqual(
      'flex gap-4 flex-1 min-h-0 overflow-hidden'.split(' ')
    )
    expect(desktop(LIST)).toEqual(
      'w-[260px] flex-shrink-0 overflow-y-auto space-y-1 pr-1'.split(' ')
    )
    expect(desktop(DETAIL)).toEqual(
      'flex-1 overflow-y-auto border rounded-lg bg-muted/20 min-w-0'.split(' ')
    )
  })
})

describe('the style picker on a phone', () => {
  it('stacks the list and the detail pane', () => {
    expect(phone(BODY)).toContain('max-sm:flex-col')
  })

  it('lets the list use the full width instead of 260px', () => {
    expect(phone(LIST)).toContain('max-sm:w-full')
  })

  it('shares the height between the two, each scrolling by itself', () => {
    // `flex: 2` and `flex: 3` replace `flex-shrink-0` and `flex-1`; without
    // `min-h-0` a flex child refuses to be shorter than its content and the
    // pane would push the footer off the sheet instead of scrolling.
    expect(phone(LIST)).toEqual(
      expect.arrayContaining(['max-sm:flex-[2]', 'max-sm:min-h-0'])
    )
    expect(phone(DETAIL)).toEqual(
      expect.arrayContaining(['max-sm:flex-[3]', 'max-sm:min-h-0'])
    )
    expect(desktop(LIST)).toContain('overflow-y-auto')
    expect(desktop(DETAIL)).toContain('overflow-y-auto')
  })

  it('uses the whole screen, so both panes have some height', () => {
    const tag = /<DialogContent\b[^>]*@keydown="handleStyleKeydown"[^>]*>/.exec(
      SOURCE
    )
    expect(tag, 'the style picker dialog').toBeTruthy()
    const classes = /\bclass="([^"]*)"/.exec(tag![0])![1].split(/\s+/)
    // Important, like the desktop height they replace below `sm`.
    expect(classes).toEqual(
      expect.arrayContaining([
        'max-sm:!h-[100dvh]',
        'max-sm:!max-h-[100dvh]',
      ])
    )
    // The desktop size is what it was.
    expect(classes.filter((token) => !token.startsWith('max-sm:'))).toEqual(
      '!w-[90vw] !max-w-none !max-h-[90vh] !h-[90vh] overflow-hidden flex flex-col'.split(
        ' '
      )
    )
  })

  it('shows the style numbers two across, not four', () => {
    expect(SOURCE).toContain(
      '<div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">'
    )
  })

  it('does not tell a touch screen to hover', () => {
    expect(SOURCE).toContain(
      '<span class="max-sm:hidden">Hover over a style to preview details</span>'
    )
    expect(SOURCE).toContain(
      '<span class="sm:hidden">Tap a style to see its details</span>'
    )
  })
})

describe('the phone rules', () => {
  const require = createRequire(join(frontendRoot, 'package.json'))
  const loadConfig = require('tailwindcss/loadConfig')
  const tailwind = require('tailwindcss')
  const postcss = require('postcss')
  const config = loadConfig(join(frontendRoot, 'tailwind.config.js'))

  it('all sit inside the below-sm media query', async () => {
    const tokens = [...phone(BODY), ...phone(LIST), ...phone(DETAIL)]
    expect(tokens.length).toBeGreaterThanOrEqual(7)

    const result = await postcss([
      tailwind({
        ...config,
        content: [{ raw: `<div class="${tokens.join(' ')}"></div>` }],
      }),
    ]).process('@tailwind utilities;', { from: undefined })

    const outside: string[] = []
    let rules = 0
    result.root.walkRules((rule: any) => {
      // The config's keyframes (`from`, `to`) are emitted too; not ours.
      if (!rule.selector.startsWith('.max-sm')) return
      rules += 1
      const media = rule.parent?.type === 'atrule' ? rule.parent.params : ''
      if (!/not all and \(min-width: 640px\)/.test(media)) {
        outside.push(rule.selector)
      }
    })
    expect(rules).toBeGreaterThanOrEqual(new Set(tokens).size)
    expect(outside).toEqual([])
  })
})
