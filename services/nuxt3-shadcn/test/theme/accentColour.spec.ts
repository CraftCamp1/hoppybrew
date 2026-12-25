/**
 * `--accent` is a hover surface, not a second primary (#405).
 *
 * The two variables held the same colour in both themes, so an outline or
 * ghost button (`hover:bg-accent hover:text-accent-foreground`) was
 * pixel-identical to a primary button whenever it was hovered -- and on a
 * touch screen the hover state stays on the last thing tapped, so "Cancel"
 * sat next to "Save" as a second blue call to action.
 *
 * This reads the theme file itself and checks, for light and dark:
 *
 *  - the accent is neither the primary nor the secondary colour;
 *  - text is readable on it: the accent foreground, and the muted foreground
 *    the dialog close button puts on it, both at WCAG AA (4.5:1);
 *  - it is visibly not the primary: a sand beside a pils, so far less
 *    saturated in the light theme and far darker in the dark one.
 */
import { describe, expect, it } from 'vitest'

import { contrast, hsl, rgb, themeVariables } from './themeFile'

describe.each([
  ['light', ':root'],
  ['dark', '.dark'],
])('the %s theme accent', (_name, selector) => {
  const theme = themeVariables(selector)

  it('is not the primary colour, nor the secondary', () => {
    expect(theme.accent).toBeDefined()
    expect(theme.accent).not.toBe(theme.primary)
    expect(theme.accent).not.toBe(theme.secondary)
    const spread = (value: string) => {
      const channels = rgb(hsl(value))
      return Math.max(...channels) - Math.min(...channels)
    }
    expect(spread(theme.accent)).toBeLessThan(spread(theme.primary) / 2)
  })

  it('carries readable text', () => {
    expect(
      contrast(theme.accent, theme['accent-foreground'])
    ).toBeGreaterThanOrEqual(7)
    // DialogContent's close button: text-muted-foreground on bg-accent.
    expect(
      contrast(theme.accent, theme['muted-foreground'])
    ).toBeGreaterThanOrEqual(4.5)
  })

  it('is a quiet surface: closer to the page than to the brand colour', () => {
    expect(contrast(theme.accent, theme.background)).toBeLessThan(
      contrast(theme.accent, theme.primary)
    )
  })
})

describe('the contrast arithmetic', () => {
  it('agrees with the WCAG reference values', () => {
    expect(contrast('0 0% 0%', '0 0% 100%')).toBeCloseTo(21, 5)
    expect(contrast('0 0% 100%', '0 0% 100%')).toBeCloseTo(1, 5)
    // #777 on white is the textbook 4.48:1.
    expect(contrast('0 0% 46.67%', '0 0% 100%')).toBeCloseTo(4.48, 1)
  })
})
