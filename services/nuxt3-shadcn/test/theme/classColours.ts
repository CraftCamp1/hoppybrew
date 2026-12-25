/**
 * What a Tailwind class of ours looks like, worked out from the theme file:
 * `text-warn` reads `--warn-text`, `bg-warn/15` is `--warn` at 15 % over what
 * is under it. For the specs that check a label on its own background.
 */
import { hsl, luminanceOfRgb, rgb, themeVariables } from './themeFile'

type Rgb = [number, number, number]
export type ThemeName = 'light' | 'dark'

const THEMES = { light: themeVariables(':root'), dark: themeVariables('.dark') }

const variable = (theme: ThemeName, name: string): Rgb => {
  const value = THEMES[theme][name]
  if (!value) throw new Error(`no --${name} in the ${theme} theme`)
  return rgb(hsl(value))
}

const over = (top: Rgb, alpha: number, under: Rgb): Rgb =>
  top.map((channel, i) => alpha * channel + (1 - alpha) * under[i]) as Rgb

/** The variable a `text-` class reads (tailwind.config.js, `textColor`). */
const textVariable = (theme: ThemeName, name: string) =>
  THEMES[theme][`${name}-text`] ? `${name}-text` : name

const NOT_COLOURS = /^(text-(xs|sm|base|lg|xl|\dxl|ha-.*|left|right|center|\[.*)|bg-(opacity|clip|gradient).*)$/

/** WCAG contrast of the text on the fill of one list of classes. */
export function labelContrast(classes: string | string[], theme: ThemeName, surface = 'card'): number {
  const list = (Array.isArray(classes) ? classes : classes.split(/\s+/)).filter(
    (c) => !c.includes(':') && !NOT_COLOURS.test(c)
  )
  const text = list.find((c) => c.startsWith('text-'))
  if (!text) throw new Error(`no text colour in "${list.join(' ')}"`)
  const under = variable(theme, surface)
  const [fill, alpha] = (list.find((c) => c.startsWith('bg-')) ?? `bg-${surface}`).slice(3).split('/')
  const behind = over(variable(theme, fill), alpha ? Number(alpha) / 100 : 1, under)
  const ink = variable(theme, textVariable(theme, text.slice(5)))
  const [a, b] = [luminanceOfRgb(ink), luminanceOfRgb(behind)].sort((x, y) => y - x)
  return (a + 0.05) / (b + 0.05)
}
