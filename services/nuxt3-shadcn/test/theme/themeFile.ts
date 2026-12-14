/**
 * Reads the theme out of `assets/css/tailwind.css` and does the WCAG contrast
 * arithmetic on it. Shared by the specs in this folder, which check the file
 * itself rather than a copy of its numbers.
 */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect } from 'vitest'

export const frontendRoot = join(
  dirname(fileURLToPath(import.meta.url)),
  '..',
  '..'
)

const css = readFileSync(
  join(frontendRoot, 'assets', 'css', 'tailwind.css'),
  'utf8'
)

export type Hsl = [number, number, number]

/** The custom properties of one rule block, e.g. `:root` or `.dark`. */
export const themeVariables = (selector: string): Record<string, string> => {
  const start = css.indexOf(`${selector} {`)
  expect(start, `${selector} block in tailwind.css`).toBeGreaterThan(-1)
  const block = css.slice(start, css.indexOf('}', start))
  const variables: Record<string, string> = {}
  for (const match of block.matchAll(/--([\w-]+):\s*([^;]+);/g)) {
    variables[match[1]] = match[2].trim()
  }
  return variables
}

export const hsl = (value: string): Hsl => {
  const parts = value.split(/\s+/).map((part) => parseFloat(part))
  expect(parts, `"${value}" as h s% l%`).toHaveLength(3)
  return parts as Hsl
}

/** h s% l% -> red, green, blue, each 0..1. */
export const rgb = ([h, s, l]: Hsl): [number, number, number] => {
  const sat = s / 100
  const light = l / 100
  const a = sat * Math.min(light, 1 - light)
  const channel = (n: number) => {
    const k = (n + h / 30) % 12
    return light - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))
  }
  return [channel(0), channel(8), channel(4)]
}

/** WCAG relative luminance of an sRGB colour given as 0..1 channels. */
export const luminanceOfRgb = ([r, g, b]: [number, number, number]): number => {
  const linear = (value: number) =>
    value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
}

export const luminance = (colour: Hsl): number => luminanceOfRgb(rgb(colour))

const ratio = (a: number, b: number): number => {
  const [high, low] = [a, b].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

/** WCAG contrast ratio of two `h s% l%` values. */
export const contrast = (a: string, b: string): number =>
  ratio(luminance(hsl(a)), luminance(hsl(b)))

/**
 * Contrast of `text` on `tint` laid over `surface` at `alpha` -- what
 * `bg-destructive/10` on a card comes to.
 */
export const contrastOnTint = (
  text: string,
  tint: string,
  alpha: number,
  surface: string
): number => {
  const over = rgb(hsl(tint))
  const under = rgb(hsl(surface))
  const mixed = over.map(
    (channel, i) => alpha * channel + (1 - alpha) * under[i]
  ) as [number, number, number]
  return ratio(luminance(hsl(text)), luminanceOfRgb(mixed))
}
