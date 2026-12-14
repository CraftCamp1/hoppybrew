/**
 * `composables/chartSurface.ts` keeps hex copies of some `.dark` tokens,
 * because the chart library is given its tooltip and slider colours as
 * plain values in the options, which a CSS variable cannot reach (#695). If the theme in
 * `assets/css/tailwind.css` changes and the copies do not, the dark tooltip
 * stops matching the card under it again (#716). This reads the theme file
 * itself, so the copies cannot drift unnoticed.
 */
import { describe, expect, it } from 'vitest'
import { DARK_SURFACE } from '@/composables/chartSurface'
import { hsl, rgb, themeVariables } from './themeFile'

/** `h s% l%` as `#rrggbb`, each channel rounded as a browser does. */
const hex = (value: string): string =>
  '#' +
  rgb(hsl(value))
    .map((channel) => Math.round(channel * 255).toString(16).padStart(2, '0'))
    .join('')

const dark = themeVariables('.dark')

describe('the hex copies of the dark theme in chartSurface', () => {
  it('converts a token the way a browser does', () => {
    expect(hex('0 0% 100%')).toBe('#ffffff')
    expect(hex('0 0% 0%')).toBe('#000000')
    expect(hex('222 16% 12%')).toBe('#1a1d23')
  })

  it('has the dark card and popover colour', () => {
    // The chart sits on a card and its tooltip is a popover: one colour, so
    // the copy is only right while the two tokens agree.
    expect(dark.card, 'dark --card and --popover differ').toBe(dark.popover)
    expect(DARK_SURFACE.popover).toBe(hex(dark.card))
    expect(DARK_SURFACE.popover).toBe(hex(dark.popover))
  })

  it('has the dark popover text colour', () => {
    expect(DARK_SURFACE.popoverText).toBe(hex(dark['popover-foreground']))
  })

  it('has the dark border colour', () => {
    expect(DARK_SURFACE.border).toBe(hex(dark.border))
  })
})
