/**
 * The batch timeline's grid lines can be seen in the dark theme (#694).
 *
 * They were `border-border/30`: 1.07:1 on the dark card, i.e. invisible. In
 * the dark theme they now use the muted text colour at 30%, at least 1.5:1
 * and still well under anything that reads as a rule. Light mode keeps its
 * class, so it renders exactly as before.
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { contrast, contrastOnTint, frontendRoot, themeVariables } from './themeFile'

const dark = themeVariables('.dark')
const source = readFileSync(join(frontendRoot, 'components', 'batch', 'BatchGanttTimeline.vue'), 'utf8')

const gridLineClasses = (): string[] => {
  const marker = source.indexOf('<!-- Vertical grid lines')
  expect(marker, 'grid line markup in BatchGanttTimeline.vue').toBeGreaterThan(-1)
  const cls = source.slice(marker).match(/class="([^"]*)"/)
  expect(cls).not.toBeNull()
  return cls![1].split(/\s+/)
}

describe('timeline grid lines', () => {
  it('keep their light-mode colour', () => {
    expect(gridLineClasses()).toContain('border-border/30')
  })

  it('have a dark-mode colour of their own', () => {
    expect(gridLineClasses()).toContain('dark:border-muted-foreground/30')
  })

  it('are at least 1.5:1 on the dark card, and stay subtle', () => {
    // The line is --muted-foreground at 30% over the card, measured against
    // the bare card around it.
    const line = contrastOnTint(dark.card, dark['muted-foreground'], 0.3, dark.card)
    expect(line).toBeGreaterThanOrEqual(1.5)
    expect(line).toBeLessThan(2.5)
  })

  it('were invisible as border-border/30', () => {
    expect(contrastOnTint(dark.card, dark.border, 0.3, dark.card)).toBeLessThan(1.1)
    expect(contrast(dark.border, dark.card)).toBeLessThan(1.5)
  })
})
