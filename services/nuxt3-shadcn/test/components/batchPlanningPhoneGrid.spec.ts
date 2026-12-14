/**
 * Every grid on the batch planning page says how many columns it has on a
 * phone (#449).
 *
 * `class="grid md:grid-cols-3"` defines columns from the md breakpoint up and
 * none below it. A grid with no column definition gets one implicit track
 * sized by its widest child's min-content, and a planning phase holds text
 * that must not wrap -- so on a 390px phone that track was 476px (later
 * 1600px), every card stretched to fill it, and the page wrapper's
 * `overflow-x-clip` cut the right-hand side off: the Equipment card's pencil,
 * the Style card's ranges and the Water card's inputs were unreachable.
 *
 * `grid-cols-1` is `minmax(0, 1fr)`, which pins the track to the page. jsdom
 * does no layout, so what is checked here is the thing that causes it: a
 * `grid` in these files without an unprefixed `grid-cols-*`. The measured
 * widths are in the pull request that added this file.
 */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

// #66 split BatchPlanningPhase.vue into the cards under
// components/batch/planning/; the ones that carry a grid are listed so the
// grids that moved stay checked.
const FILES = [
  'pages/batches/[id]/index.vue',
  'components/batch/BatchPlanningPhase.vue',
  'components/batch/planning/BatchInfoCard.vue',
  'components/batch/planning/HopOrderDialog.vue',
  'components/batch/planning/MiscCard.vue',
  'components/batch/planning/StylePickerDialog.vue',
  'components/batch/planning/WaterProfileCard.vue',
  'components/batch/planning/YeastCard.vue',
]

/** Static `class="..."` attributes that make their element a grid. */
const gridClassLists = (source: string): string[] =>
  [...source.matchAll(/\sclass="([^"]*)"/g)]
    .map((match) => match[1])
    .filter((classes) => classes.split(/\s+/).includes('grid'))

describe.each(FILES)('%s', (file) => {
  const grids = gridClassLists(readFileSync(join(frontendRoot, file), 'utf8'))

  it('has grids to check (the scan is not empty)', () => {
    expect(grids.length).toBeGreaterThan(0)
  })

  it('gives every grid a column count that applies on a phone', () => {
    const unbounded = grids.filter(
      (classes) =>
        !classes.split(/\s+/).some((token) => /^grid-cols-/.test(token))
    )
    expect(
      unbounded,
      [
        'These grids define no columns below their first breakpoint, so on a',
        'phone their one track grows to the widest content and is clipped.',
        'Add `grid-cols-1`:',
        ...unbounded.map((classes) => `  class="${classes}"`),
      ].join('\n')
    ).toEqual([])
  })
})
