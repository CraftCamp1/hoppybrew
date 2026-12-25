/**
 * The app's colours as a set (docs/colours.md): every meaning reads in both
 * themes, the hex copies match the theme file, and no file goes back to a
 * colour of its own.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'
import { SRM_COLOURS, beerGlowColour, getBeerHexFromColor, maltSwatch } from '@/lib/beerColor'
import { PALETTE, palette } from '@/lib/palette'
import { batchLight, glassLight } from '@/composables/beerLight'
import { contrast, contrastOnTint, frontendRoot, hsl, luminance, luminanceOfRgb, rgb, themeVariables } from './themeFile'

const THEMES = { light: themeVariables(':root'), dark: themeVariables('.dark') }
const NAMES = ['light', 'dark'] as const
const SURFACES = ['background', 'card', 'muted', 'accent']

const MEANINGS = [
  'good', 'warn', 'bad', 'neutral',
  'stage-planning', 'stage-brewing', 'stage-fermenting', 'stage-conditioning', 'stage-packaging', 'stage-complete',
  'malt', 'hop', 'yeast', 'water', 'extra', 'temperature', 'ph',
]

const kebab = (name: string) => name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)
const channels = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))

describe.each(NAMES)('the meanings in the %s theme', (name) => {
  const theme = THEMES[name]

  it.each(MEANINGS)('%s reads as text, on every surface and on its own tint', (meaning) => {
    for (const surface of SURFACES) {
      expect(contrast(theme[`${meaning}-text`], theme[surface]), surface).toBeGreaterThanOrEqual(4.5)
    }
    expect(contrastOnTint(theme[`${meaning}-text`], theme[meaning], 0.15, theme.card)).toBeGreaterThanOrEqual(4.5)
  })

  it.each(MEANINGS)('%s carries its label, and shows on the card', (meaning) => {
    expect(contrast(theme[`${meaning}-foreground`], theme[meaning])).toBeGreaterThanOrEqual(4.5)
    expect(contrast(theme[meaning], theme.card)).toBeGreaterThanOrEqual(3)
  })

  it('gives a field an edge that can be seen', () => {
    expect(contrast(theme.input, theme.card)).toBeGreaterThanOrEqual(3)
  })
})

describe('lib/palette.ts', () => {
  it.each(NAMES)('has the %s colours of tailwind.css', (name) => {
    for (const [key, hex] of Object.entries(palette(name === 'dark'))) {
      const value = THEMES[name][kebab(key)]
      expect(value, `--${kebab(key)}`).toBeDefined()
      rgb(hsl(value)).forEach((channel, i) => {
        // The theme file rounds its HSL to a decimal: one step at the most.
        expect(Math.abs(channel * 255 - channels(hex)[i]), key).toBeLessThanOrEqual(1)
      })
    }
  })

  it('has the same names in both themes', () => {
    expect(Object.keys(PALETTE.light)).toEqual(Object.keys(PALETTE.dark))
  })
})

describe('the colour of beer', () => {
  it('goes from pale to dark without a step back', () => {
    const light = Object.values(SRM_COLOURS).map((hex) => channels(hex).reduce((a, b) => a + b))
    // The published chart wobbles by a hair among the browns.
    light.slice(1).forEach((value, i) => expect(value).toBeLessThanOrEqual(light[i] + 8))
    expect(light).toHaveLength(40)
  })

  it('is one scale for the beer and its malt', () => {
    expect(maltSwatch(4)).toBe(getBeerHexFromColor(2))
    expect(maltSwatch(null)).toBeNull()
  })

  it('lets a stout glow garnet, not black', () => {
    expect(beerGlowColour(40)).toBe(SRM_COLOURS[20])
    expect(beerGlowColour(4)).toBe(SRM_COLOURS[4])
  })
})

describe('the light of the beer', () => {
  it('goes from the beer to its stage, at the theme\'s strength', () => {
    const { backgroundImage } = batchLight(4, 'fermenting')
    expect(backgroundImage).toContain('rgb(255 191 66 / calc(var(--light-beer) * 1))')
    expect(backgroundImage).toContain('hsl(var(--stage-fermenting) / var(--light-stage))')
  })

  // The worst case: the strongest light, right under the text.
  it.each(NAMES)('leaves the quiet text on it readable in the %s theme', (name) => {
    const theme = THEMES[name]
    const over = (hex: string, strength: string, surface: string) => {
      const under = rgb(hsl(theme[surface]))
      return channels(hex).map((c, i) => Number(strength) * (c / 255) + (1 - Number(strength)) * under[i]) as [number, number, number]
    }
    const reads = (light: [number, number, number]) => {
      const [high, low] = [luminanceOfRgb(light), luminance(hsl(theme['light-text']))].sort((a, b) => b - a)
      return (high + 0.05) / (low + 0.05)
    }
    const stages = palette(name === 'dark')
    for (const surface of ['background', 'card']) {
      for (let srm = 1; srm <= 40; srm++) {
        expect(reads(over(beerGlowColour(srm), theme['light-beer'], surface)), `SRM ${srm}`).toBeGreaterThanOrEqual(4.5)
      }
      for (const key of ['stagePlanning', 'stageBrewing', 'stageFermenting', 'stageConditioning', 'stagePackaging', 'stageComplete', 'neutral'] as const) {
        expect(reads(over(stages[key], theme['light-stage'], surface)), key).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('is only the stage without a colour, and nothing on a card', () => {
    expect(batchLight(null, 'archived').backgroundImage).toBe(
      'linear-gradient(100deg, transparent, transparent 52%, hsl(var(--neutral) / var(--light-stage)))'
    )
    expect(glassLight(null)).toBeUndefined()
  })
})

describe('the source', () => {
  /** Where a colour of its own is right, and why. */
  const ALLOWED = new Set([
    'lib/palette.ts', // the copies, checked above
    'lib/beerColor.ts', // the colour of beer
    'lib/flavours/palette.ts', // the ink on the wheel
    'components/BeerGlass.vue', // foam
    'components/LogoName.vue', // the logo
    'components/batch/StyleComparisonCard.vue', // marks on the beer scale, the same in both themes
    'composables/fermentationSeries/conditioning.ts', // shades of one curve
    'lib/journal/photo.ts', // paper behind a photo
    'components/beer-styles/chart/StyleChartTrack.vue', // a mask, not a colour
    'components/ui',
  ])
  const files = ['components', 'composables', 'layouts', 'lib', 'pages', 'plugins']
    .flatMap((folder) =>
      readdirSync(join(frontendRoot, folder), { recursive: true, withFileTypes: true })
        .filter((entry) => entry.isFile() && /\.(vue|ts)$/.test(entry.name))
        .map((entry) => relative(frontendRoot, join(entry.parentPath, entry.name)))
    )
    .map((path) => ({ path, text: readFileSync(join(frontendRoot, path), 'utf8') }))

  it('uses the names, not Tailwind\'s own colours', () => {
    const raw =
      /\b(?:bg|text|border|ring|fill|stroke|from|via|to|divide|outline|decoration|accent|shadow)-(?:[a-z]-)?(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b/
    expect(files.length).toBeGreaterThan(300)
    expect(files.filter(({ text }) => raw.test(text)).map(({ path }) => path)).toEqual([])
  })

  it('names no plain CSS colour in a style', () => {
    const plain = /(?:color|background|border|fill|stroke):\s*(?:red|green|blue|orange|yellow|gr[ae]y|black)\b/
    expect(files.filter(({ text }) => plain.test(text)).map(({ path }) => path)).toEqual([])
  })

  it('has no hex or rgb colour of its own', () => {
    const hex = /['"`[ ]#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?=['"`\],; ])/
    const withoutComments = (text: string) =>
      text.replace(/\/\*[\s\S]*?\*\/|<!--[\s\S]*?-->/g, '').replace(/(^|\s)\/\/.*$/gm, '')
    const found = files
      .filter(({ path }) => ![...ALLOWED].some((allowed) => path === allowed || path.startsWith(`${allowed}/`)))
      .filter(({ text }) => hex.test(withoutComments(text)) || /rgba?\(\d/.test(withoutComments(text)))
      .map(({ path }) => path)
    expect(found).toEqual([])
  })
})
