/**
 * How much of the screen the sticky bars over a batch take, for the charts
 * that size themselves to the rest (#695, #716).
 *
 * On a phone that is the app bar (48 px) and the folded batch header (49 px):
 * 6.125rem. On a short screen (at most 500 px tall, a phone held sideways)
 * the batch header is not sticky, so only the app bar stays: 3rem, and the
 * fermentation chart gets the header's 49 px back. The value is one custom
 * property in tailwind.css, read by every chart that is capped by it.
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { profileChartBoxHeight } from '@/composables/profileTemperatureChart'
import { frontendRoot } from './themeFile'

const css = readFileSync(join(frontendRoot, 'assets', 'css', 'tailwind.css'), 'utf8')
const tracker = readFileSync(
  join(frontendRoot, 'components', 'batch', 'FermentationTracker.vue'),
  'utf8'
)
const header = readFileSync(join(frontendRoot, 'components', 'batch', 'BatchHeader.vue'), 'utf8')
const batchPage = readFileSync(join(frontendRoot, 'pages', 'batches', '[id]', 'index.vue'), 'utf8')

const VAR = '--batch-sticky-bars'

/** The custom property's value in the first `:root` rule after `from`. */
const rootValue = (from: number): string | undefined => {
  const start = css.indexOf(':root {', from)
  if (start === -1) return undefined
  const block = css.slice(start, css.indexOf('}', start))
  return new RegExp(`${VAR}:\\s*([^;]+);`).exec(block)?.[1].trim()
}

describe('the sticky bars over a batch', () => {
  it('are the app bar and the folded header on a phone', () => {
    const start = css.indexOf(`${VAR}:`)
    expect(start, `${VAR} in tailwind.css`).toBeGreaterThan(-1)
    expect(rootValue(css.lastIndexOf(':root {', start))).toBe('6.125rem')
  })

  it('are the app bar alone on a screen at most 500 px tall', () => {
    const media = css.indexOf('@media (max-height: 500px)')
    expect(media, 'a max-height: 500px block in tailwind.css').toBeGreaterThan(-1)
    expect(rootValue(media)).toBe('3rem')
  })

  it('match the header, which stops being sticky at that same height', () => {
    expect(header).toContain('[@media(max-height:500px)]:static')
  })
})

describe('the charts capped by them', () => {
  it('the fermentation chart reads the property, not a number of its own', () => {
    const chart = /class="([^"]*)"\s+data-testid="fermentation-chart"/.exec(tracker)?.[1] ?? ''
    expect(chart).toContain(`min-h-[min(360px,calc(100svh_-_var(${VAR},6.125rem)))]`)
    expect(chart).toContain(`sm:min-h-[min(440px,calc(100svh_-_var(${VAR},6.125rem)))]`)
    expect(chart).not.toMatch(/100svh_-_6\.125rem/)
  })

  it('the profile temperature chart reads it too', () => {
    expect(profileChartBoxHeight(220)).toBe(`min(220px, calc(100svh - var(${VAR}, 6.125rem)))`)
  })
})

describe('what is scrolled to under them', () => {
  it('the Brew Schedule card ("Schedule" in the header menu) stops below the bars', () => {
    const card = /<BatchBrewScheduleCard[^>]*?class="([^"]*)"/s.exec(batchPage)?.[1] ?? ''
    expect(card).toContain(`scroll-mt-[calc(var(${VAR},6.125rem)_+_1rem)]`)
    expect(card).not.toContain('scroll-mt-4')
  })
})
