/**
 * Destructive text is readable in both themes.
 *
 * `text-destructive` ("Delete", an error line, a required-field star) used
 * `--destructive`, the red that fills a destructive button. As text that red
 * is wrong in both themes, in opposite directions: in the dark theme it is a
 * dark red (fine under a white label, 1.3-1.8:1 as text on the dark
 * surfaces), and in the light theme it is too pale (2.6-3.8:1 on the light
 * ones). So `text-destructive` reads its own variable, `--destructive-text`:
 *
 *  - dark: a lighter red than the fill;
 *  - light: a darker red than the fill;
 *  - each at WCAG AA (4.5:1) on every surface text sits on, including the
 *    hover surface and the red-tinted alert boxes;
 *  - the button fill, its white label and the borders keep `--destructive`.
 *
 * The theme file and the Tailwind config are read as they are, and the
 * utilities are compiled, so this fails if either half is undone.
 */
import { createRequire } from 'node:module'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

import {
  contrast,
  contrastOnTint,
  frontendRoot,
  hsl,
  luminance,
  themeVariables,
} from './themeFile'

const light = themeVariables(':root')
const dark = themeVariables('.dark')

/** Everything in the dark theme that text is drawn on. */
const DARK_SURFACES = [
  'background',
  'card',
  'popover',
  'muted',
  'secondary',
  'accent',
] as const

describe('destructive text in the dark theme', () => {
  it.each(DARK_SURFACES)('is at least 4.5:1 on --%s', (surface) => {
    expect(
      contrast(dark['destructive-text'], dark[surface])
    ).toBeGreaterThanOrEqual(4.5)
  })

  it('is at least 4.5:1 on the red-tinted boxes and hovered delete buttons', () => {
    // `bg-destructive/10` and `/15` (error alerts), `hover:bg-destructive/10`
    // (ghost delete buttons), over each surface they are laid on.
    for (const surface of DARK_SURFACES) {
      for (const alpha of [0.1, 0.15]) {
        expect(
          contrastOnTint(
            dark['destructive-text'],
            dark.destructive,
            alpha,
            dark[surface]
          ),
          `on --destructive at ${alpha} over --${surface}`
        ).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('was unreadable when it used the button fill', () => {
    // The reason for the change, kept as arithmetic: 1.8:1 at rest, 1.3:1 on
    // a hovered row.
    expect(contrast(dark.destructive, dark.background)).toBeLessThan(2)
    expect(contrast(dark.destructive, dark.accent)).toBeLessThan(1.5)
  })

  it('is still a red', () => {
    const [hue, saturation] = hsl(dark['destructive-text'])
    expect(hue).toBe(0)
    expect(saturation).toBeGreaterThan(60)
  })
})

describe('the destructive button in the dark theme', () => {
  it('keeps its fill, with a readable white label', () => {
    expect(dark.destructive).toBe('0 63% 31%')
    expect(dark['destructive-foreground']).toBe('0 0% 100%')
    expect(
      contrast(dark.destructive, dark['destructive-foreground'])
    ).toBeGreaterThanOrEqual(4.5)
  })

  it('could not share one red with the text', () => {
    // Text at 4.5:1 on --accent needs at least this luminance...
    const textNeeds = 4.5 * (luminance(hsl(dark.accent)) + 0.05) - 0.05
    // ...and a white label at 4.5:1 needs the fill to stay below this one.
    const fillAllows = 1.05 / 4.5 - 0.05
    expect(textNeeds).toBeGreaterThan(fillAllows)
  })
})

/** Everything in the light theme that text is drawn on. */
const LIGHT_SURFACES = [
  'background',
  'card',
  'popover',
  'muted',
  'secondary',
  'accent',
] as const

describe('destructive text in the light theme', () => {
  it.each(LIGHT_SURFACES)('is at least 4.5:1 on --%s', (surface) => {
    expect(
      contrast(light['destructive-text'], light[surface])
    ).toBeGreaterThanOrEqual(4.5)
  })

  it('is at least 4.5:1 on the red-tinted boxes and hovered delete buttons', () => {
    // `bg-destructive/10` and `/15` (error alerts), `hover:bg-destructive/10`
    // (ghost delete buttons), over each surface they are laid on.
    for (const surface of LIGHT_SURFACES) {
      for (const alpha of [0.1, 0.15]) {
        expect(
          contrastOnTint(
            light['destructive-text'],
            light.destructive,
            alpha,
            light[surface]
          ),
          `on --destructive at ${alpha} over --${surface}`
        ).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('was too pale when it used the button fill', () => {
    // The reason for the change, kept as arithmetic: under 4:1 even on a
    // white card, about 3:1 on the hover surface. (The fill was red-500
    // then; it is darker since #719.)
    const oldFill = '0 84% 60%'
    expect(contrast(oldFill, light.card)).toBeLessThan(4)
    expect(contrast(oldFill, light.accent)).toBeLessThan(3.2)
    expect(contrastOnTint(oldFill, oldFill, 0.1, light.card)).toBeLessThan(3.5)
  })

  it('is still a red, of the same hue as the fill', () => {
    const [hue, saturation] = hsl(light['destructive-text'])
    expect(hue).toBe(hsl(light.destructive)[0])
    expect(saturation).toBeGreaterThan(60)
  })
})

describe('the destructive button in the light theme', () => {
  // #719: the fill was red-500 (0 84% 60%), and its white label 3.8:1 --
  // "Delete" buttons, destructive badges. The fill is now a darker red of
  // the same hue, so the label reaches 4.5:1 at rest and in the hover states
  // (`hover:bg-destructive/90` on buttons, `/80` on badges).
  it('keeps a white label', () => {
    expect(light['destructive-foreground']).toBe('0 0% 100%')
  })

  it('carries its white label at 4.5:1 or more', () => {
    expect(
      contrast(light.destructive, light['destructive-foreground'])
    ).toBeGreaterThanOrEqual(4.5)
  })

  it('keeps 4.5:1 when hovered, on every surface it sits on', () => {
    for (const surface of LIGHT_SURFACES) {
      for (const alpha of [0.9, 0.8]) {
        expect(
          contrastOnTint(
            light['destructive-foreground'],
            light.destructive,
            alpha,
            light[surface]
          ),
          `white on --destructive at ${alpha} over --${surface}`
        ).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('was 3.8:1 as the old red-500', () => {
    expect(contrast('0 84% 60%', '0 0% 100%')).toBeLessThan(4)
  })

  it('is still a red, of the same hue as the text', () => {
    const [hue, saturation] = hsl(light.destructive)
    expect(hue).toBe(0)
    expect(saturation).toBeGreaterThan(60)
  })
})

describe('the Tailwind utilities', () => {
  // The config is CommonJS inside an ES-module package; Tailwind's own loader
  // reads it the way the build does.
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

  it('draw destructive text, in every variant, from --destructive-text', async () => {
    const css = await compile(
      'text-destructive hover:text-destructive focus:text-destructive text-destructive/80'
    )

    expect(css).toContain(
      '.text-destructive { color: hsl(var(--destructive-text)) }'
    )
    expect(css).toContain(
      '.hover\\:text-destructive:hover { color: hsl(var(--destructive-text)) }'
    )
    expect(css).toContain(
      '.focus\\:text-destructive:focus { color: hsl(var(--destructive-text)) }'
    )
    expect(css).toContain('hsl(var(--destructive-text) / 0.8)')
    expect(css).not.toContain('var(--destructive)')
  })

  it('leave the fill, the border and the label on a fill alone', async () => {
    const css = await compile(
      'bg-destructive bg-destructive/10 border-destructive text-destructive-foreground'
    )

    expect(css).toContain(
      '.bg-destructive { background-color: hsl(var(--destructive)) }'
    )
    expect(css).toContain('hsl(var(--destructive) / 0.1)')
    expect(css).toContain(
      '.border-destructive { border-color: hsl(var(--destructive)) }'
    )
    expect(css).toContain(
      '.text-destructive-foreground { color: hsl(var(--destructive-foreground)) }'
    )
    expect(css).not.toContain('--destructive-text')
  })
})
