/**
 * The pils of the primary buttons is readable in both themes (#694).
 *
 *  - The label on the fill reaches 4.5:1 at rest and hovered
 *    (`hover:bg-primary/90` on buttons, `/80` on badges).
 *  - `text-primary` (links, icons) is its own, darker shade in the light
 *    theme: pils yellow as words on cream would be 1.5:1.
 *  - It is the same pils in both themes.
 */
import { describe, expect, it } from 'vitest'
import { contrast, contrastOnTint, hsl, themeVariables } from './themeFile'

const SURFACES = ['background', 'card', 'popover', 'muted', 'secondary', 'accent'] as const
const THEMES = [
  ['light', themeVariables(':root')],
  ['dark', themeVariables('.dark')],
] as const

describe.each(THEMES)('the primary colour in the %s theme', (_name, theme) => {
  it('carries its label at 4.5:1 or more, hovered too', () => {
    expect(contrast(theme['primary-foreground'], theme.primary)).toBeGreaterThanOrEqual(4.5)
    for (const surface of SURFACES) {
      for (const alpha of [0.9, 0.8]) {
        expect(
          contrastOnTint(theme['primary-foreground'], theme.primary, alpha, theme[surface]),
          `label on --primary at ${alpha} over --${surface}`
        ).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it.each(SURFACES)('reads as text at 4.5:1 on --%s', (surface) => {
    expect(contrast(theme['primary-text'], theme[surface])).toBeGreaterThanOrEqual(4.5)
  })

  it('has an edge of 3:1 where it marks what is chosen', () => {
    expect(contrast(theme['primary-line'], theme.card)).toBeGreaterThanOrEqual(3)
  })
})

it('is one pils in both themes', () => {
  const [light, dark] = THEMES.map(([, theme]) => hsl(theme.primary))
  expect(Math.abs(light[0] - dark[0])).toBeLessThan(5)
  expect(Math.abs(light[2] - dark[2])).toBeLessThan(6)
})
