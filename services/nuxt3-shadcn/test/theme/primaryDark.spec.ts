/**
 * The theme blue is readable in the dark theme (#694).
 *
 * White on `--primary` was 2.9:1 in the dark theme: every primary button, the
 * active menu entry, default badges and "Sign in". A white label needs a fill
 * darker than the theme blue can be while still looking like it, so the dark
 * theme keeps the blue and puts a dark label on it instead, the way a light
 * accent on a dark page usually works.
 *
 * Pinned here, on the theme file as it is:
 *  - the label on the fill reaches 4.5:1 at rest and in the hover states
 *    (`hover:bg-primary/90` on buttons, `/80` on badges);
 *  - the fill is still the theme blue: same hue and saturation as light mode;
 *  - blue text (`text-primary`, links and icons) still reads on every dark
 *    surface, the hovered row included;
 *  - light mode is untouched.
 */
import { describe, expect, it } from 'vitest'
import { contrast, contrastOnTint, hsl, themeVariables } from './themeFile'

const light = themeVariables(':root')
const dark = themeVariables('.dark')

const DARK_SURFACES = ['background', 'card', 'popover', 'muted', 'secondary', 'accent'] as const

describe('the primary fill in the dark theme', () => {
  it('carries its label at 4.5:1 or more', () => {
    expect(contrast(dark['primary-foreground'], dark.primary)).toBeGreaterThanOrEqual(4.5)
  })

  it('keeps 4.5:1 when hovered, on every surface it sits on', () => {
    for (const surface of DARK_SURFACES) {
      for (const alpha of [0.9, 0.8]) {
        expect(
          contrastOnTint(dark['primary-foreground'], dark.primary, alpha, dark[surface]),
          `label on --primary at ${alpha} over --${surface}`
        ).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('is still the theme blue', () => {
    const [hue, saturation, lightness] = hsl(dark.primary)
    const [lightHue, lightSaturation, lightLightness] = hsl(light.primary)
    expect(hue).toBe(lightHue)
    expect(saturation).toBe(lightSaturation)
    expect(Math.abs(lightness - lightLightness)).toBeLessThanOrEqual(6)
  })

  it('was unreadable with a white label', () => {
    // The reason for the change, kept as arithmetic.
    expect(contrast('0 0% 100%', dark.primary)).toBeLessThan(3)
  })
})

describe('blue text in the dark theme', () => {
  it.each(DARK_SURFACES)('is at least 4.5:1 on --%s', (surface) => {
    expect(contrast(dark.primary, dark[surface])).toBeGreaterThanOrEqual(4.5)
  })
})

describe('the light theme', () => {
  it('keeps its blue and its white label', () => {
    expect(light.primary).toBe('199 89% 48%')
    expect(light['primary-foreground']).toBe('0 0% 100%')
  })
})
