/**
 * The beer-style list's pure helpers (#66), split out of
 * pages/beer-styles/index.vue: colours, glasses, ranges and codes, source
 * lookups, filtering and sorting, CSV out and in, and the refresh summary.
 */
import { NO_COLOUR } from '@/lib/beerColor'
import { describe, expect, it } from 'vitest'

import {
  SRM_COLOURS,
  averageSrmColour,
  formatStyleColourRange,
  fullSrmGradient,
  srmColour,
  styleColourInUnit,
  styleColourRangePosition,
} from '@/composables/beerStyleColour'
import {
  beerGlassType,
  beerStyleCategories,
  beerStyleImportRequests,
  beerStyleRefreshSummary,
  beerStylesCsv,
  displayStyleCode,
  filterBeerStyles,
  formatBeerStyleRefreshTime,
  formatStyleGravityRange,
  formatStyleRange,
  parseBeerStylesCsv,
  styleSourceAbbrFor,
  styleSourceNameFor,
  type BeerStyleFilters,
} from '@/composables/beerStyleList'
import { formatShortDateTime } from '@/lib/dates'

describe('beer-style colour', () => {
  it('maps SRM to a colour, rounded and clamped', () => {
    expect(srmColour(null)).toBe(NO_COLOUR)
    expect(srmColour(0)).toBe(SRM_COLOURS[1])
    expect(srmColour(5.4)).toBe(SRM_COLOURS[5])
    expect(srmColour(80)).toBe(SRM_COLOURS[40])
  })

  it('fills the glass with the middle of the range, from EBC when there is no SRM', () => {
    expect(averageSrmColour({ color_min_srm: 4, color_max_srm: 8 })).toBe(SRM_COLOURS[6])
    expect(averageSrmColour({})).toBe(NO_COLOUR)
    expect(averageSrmColour({ color_min_srm: 30 })).toBe(SRM_COLOURS[35])
    expect(averageSrmColour({ color_min_ebc: 19.7, color_max_ebc: 39.4 })).toBe(SRM_COLOURS[15])
  })

  it('shows the range in the chosen unit, converting where needed', () => {
    expect(styleColourInUnit({ color_min_srm: 5, color_max_srm: 10 }, 'ebc')).toEqual({ min: 9.85, max: 19.7 })
    expect(formatStyleColourRange({ color_min_srm: 5, color_max_srm: 10 }, 'srm')).toBe('5-10 SRM')
    expect(formatStyleColourRange({ color_min_ebc: 20 }, 'ebc')).toBe('20+ EBC')
    expect(formatStyleColourRange({ color_max_srm: 14 }, 'srm')).toBe('0-14 SRM')
    expect(formatStyleColourRange({}, 'srm')).toBe('N/A')
  })

  it('places the range on the full SRM scale', () => {
    expect(styleColourRangePosition({})).toEqual({ start: 0, end: 100 })
    expect(styleColourRangePosition({ color_min_srm: 1, color_max_srm: 40 })).toEqual({ start: 0, end: 100 })
    expect(styleColourRangePosition({ color_min_srm: 20.5 }).start).toBeCloseTo(50)
    expect(fullSrmGradient()).toMatch(/^linear-gradient\(to right, #FFE699 0\.0%, .*#36080A 100\.0%\)$/)
  })
})

describe('beerGlassType', () => {
  it('picks the glass from the name and category', () => {
    expect(beerGlassType('Weissbier')).toBe('weizen')
    expect(beerGlassType('German Pils')).toBe('pilsner')
    expect(beerGlassType('Belgian Tripel')).toBe('goblet')
    expect(beerGlassType('Saison')).toBe('tulip')
    expect(beerGlassType('Hazy IPA')).toBe('ipa')
    expect(beerGlassType('Irish Stout')).toBe('stout')
    expect(beerGlassType('Doppelbock')).toBe('snifter')
    expect(beerGlassType('Kölsch')).toBe('stange')
    expect(beerGlassType('Wee Heavy')).toBe('tulip')
    expect(beerGlassType('Märzen')).toBe('mug')
    expect(beerGlassType('Best Bitter')).toBe('pint')
    expect(beerGlassType('Cream Ale')).toBe('ipa')
    expect(beerGlassType('Lager', 'German Lager')).toBe('mug')
    expect(beerGlassType('Plain')).toBe('pint')
  })
})

describe('ranges, codes and sources', () => {
  it('formats a range', () => {
    expect(formatStyleRange(4.5, 6, '%')).toBe('4.5-6%')
    expect(formatStyleRange(20, null)).toBe('20+')
    expect(formatStyleRange(undefined, 40)).toBe('0-40')
    expect(formatStyleRange(null, undefined)).toBe('N/A')
  })

  it('writes a gravity range with three decimals', () => {
    expect(formatStyleGravityRange(1.05, 1.06)).toBe('1.050-1.060')
    expect(formatStyleGravityRange(1, 1.02)).toBe('1.000-1.020')
    expect(formatStyleGravityRange(1.05, null)).toBe('1.050+')
    expect(formatStyleGravityRange(undefined, 1.02)).toBe('up to 1.020')
    expect(formatStyleGravityRange(null, null)).toBe('N/A')
  })

  it('hides the "None" style code an old import wrote (#438)', () => {
    expect(displayStyleCode({ style_code: ' 21A ' })).toBe('21A')
    expect(displayStyleCode({ style_code: 'None' })).toBe('')
    expect(displayStyleCode({})).toBe('')
  })

  it('looks a source up by id', () => {
    const sources = [{ id: 1, name: 'BJCP 2021', abbreviation: 'BJCP' }, { id: 2, abbreviation: 'BA' }]
    expect(styleSourceNameFor(sources, 1)).toBe('BJCP 2021')
    expect(styleSourceNameFor(sources, 2)).toBe('BA')
    expect(styleSourceNameFor(sources, null)).toBe('Unknown')
    expect(styleSourceNameFor(sources, 9)).toBe('Unknown')
    expect(styleSourceAbbrFor(sources, 1)).toBe('BJCP')
    expect(styleSourceAbbrFor(sources, undefined)).toBe('?')
  })
})

describe('filterBeerStyles', () => {
  const styles = [
    { id: 1, name: 'American IPA', style_code: '21A', subcategory: 'IPA', guideline_source_id: 1, abv_min: 5.5, ibu_min: 40, color_min_srm: 6 },
    { id: 2, name: 'Irish Stout', style_code: '15B', subcategory: 'Irish Beer', guideline_source_id: 1, abv_min: 4, ibu_min: 25, color_min_srm: 25 },
    { id: 3, name: 'Hazy IPA', subcategory: 'IPA', guideline_source_id: 2, abv_min: 6, ibu_min: 25, color_min_ebc: 6 },
  ]
  const f = (patch: Partial<BeerStyleFilters>): number[] =>
    filterBeerStyles(styles, { search: '', source: 'all', category: 'all', sortBy: 'name', sortOrder: 'asc', ...patch }).map((s) => s.id)

  it('sorts by name by default', () => {
    expect(f({})).toEqual([1, 3, 2])
    expect(f({ sortOrder: 'desc' })).toEqual([2, 3, 1])
  })

  it('searches name, code, description and subcategory', () => {
    expect(f({ search: 'ipa' })).toEqual([1, 3])
    expect(f({ search: '15b' })).toEqual([2])
  })

  it('filters by source, given as a number or as text', () => {
    expect(f({ source: 2 })).toEqual([3])
    expect(f({ source: '1' })).toEqual([1, 2])
  })

  it('filters by category and sorts by ABV, IBU or colour', () => {
    expect(f({ category: 'IPA' })).toEqual([1, 3])
    expect(f({ sortBy: 'abv' })).toEqual([2, 1, 3])
    expect(f({ sortBy: 'ibu', sortOrder: 'desc' })).toEqual([1, 2, 3])
    expect(f({ sortBy: 'color' })).toEqual([1, 3, 2])
  })

  it('puts a style without the figure last, whichever way the list is sorted', () => {
    const mixed = [
      ...styles,
      // A cider: no IBU and no colour. Not an IBU of 0.
      { id: 4, name: 'Common Cider', beverage_type: 'cider', abv_min: 4.5 },
      { id: 5, name: 'Table Beer', abv_min: 0, ibu_min: 0, color_min_srm: 2 },
    ]
    const g = (patch: Partial<BeerStyleFilters>): number[] =>
      filterBeerStyles(mixed, { search: '', source: 'all', category: 'all', sortBy: 'name', sortOrder: 'asc', ...patch }).map((s) => s.id)

    expect(g({ sortBy: 'ibu' })).toEqual([5, 2, 3, 1, 4])
    expect(g({ sortBy: 'ibu', sortOrder: 'desc' })).toEqual([1, 2, 3, 5, 4])
    expect(g({ sortBy: 'color' })).toEqual([5, 1, 3, 2, 4])
    expect(g({ sortBy: 'color', sortOrder: 'desc' })).toEqual([2, 1, 3, 5, 4])
    // A figure of 0 is a figure: the 0 % table beer leads, the cider has an ABV.
    expect(g({ sortBy: 'abv' })).toEqual([5, 2, 4, 1, 3])
  })

  it('lists the categories present, sorted', () => {
    expect(beerStyleCategories([...styles, { id: 4 }])).toEqual(['IPA', 'Irish Beer'])
  })
})

describe('CSV', () => {
  it('exports a header and a quoted row per style', () => {
    const csv = beerStylesCsv(
      [{ id: 7, name: 'Say "hi", IPA', style_code: '21A', guideline_source_id: 1, abv_min: 5.5, description: 'Hoppy, "bitter".' }],
      (id) => (id === 1 ? 'BJCP 2021' : 'Unknown')
    )
    expect(csv.split('\n')).toEqual([
      'ID,Name,Style Code,Source,ABV Min,ABV Max,OG Min,OG Max,FG Min,FG Max,IBU Min,IBU Max,EBC Min,EBC Max,SRM Min,SRM Max,Description,Category,Beverage,Source URL',
      '7,"Say ""hi"", IPA",21A,BJCP 2021,5.5,,,,,,,,,,,,"Hoppy, ""bitter"".",,,',
    ])
  })

  it('parses an import, numbers as numbers, rows without a name skipped', () => {
    const styles = parseBeerStylesCsv(
      'Name,"Style Code",ABV Min,abv_max,ibu_min,color_min_srm,description\n"Agent Lager",X1,4.5,5.2,15,2,Crisp\n,X2,5,6,20,3,No name\n'
    )
    expect(styles).toEqual([
      { name: 'Agent Lager', style_code: 'X1', abv_min: 4.5, abv_max: 5.2, ibu_min: 15, srm_min: 2, description: 'Crisp' },
    ])
  })

  it('writes 0 as 0, a missing value or code as nothing, and never "None" (#548)', () => {
    const csv = beerStylesCsv(
      [
        { id: 1, name: 'Zero', style_code: null, ibu_min: 0, ibu_max: 5, color_min_srm: 0 },
        { id: 2, name: 'Old BA import', style_code: 'None', abv_min: 4 },
      ],
      () => 'BA'
    )
    expect(csv.split('\n').slice(1)).toEqual([
      '1,Zero,,BA,,,,,,,0,5,,,0,,,,,',
      '2,Old BA import,,BA,4,,,,,,,,,,,,,,,',
    ])
  })

  it('re-imports its own export: commas, quotes, line breaks, 0 and a missing code (#548)', () => {
    const styles = [
      {
        id: 1,
        name: 'Say "hi", IPA',
        style_code: '21A',
        guideline_source_id: 1,
        abv_min: 5.5,
        abv_max: 7.5,
        og_min: 1.056,
        og_max: 1.07,
        fg_min: 1.008,
        fg_max: 1.014,
        ibu_min: 40,
        ibu_max: 70,
        color_min_ebc: 12,
        color_max_ebc: 28,
        color_min_srm: 6,
        color_max_srm: 14,
        description: 'Hoppy, "bitter".\nSecond line, with a comma.\r\nThird.',
      },
      {
        id: 2,
        name: 'No Code, No Colour',
        style_code: null,
        guideline_source_id: 2,
        abv_min: 0,
        abv_max: 0.5,
        og_min: null,
        og_max: null,
        fg_min: null,
        fg_max: null,
        ibu_min: 0,
        ibu_max: 10,
        color_min_ebc: 0,
        color_max_ebc: null,
        color_min_srm: 0,
        color_max_srm: null,
        description: null,
      },
    ]
    const imported = parseBeerStylesCsv(beerStylesCsv(styles, (id) => (id === 1 ? 'BJCP, 2021' : 'Custom')))
    // The import speaks the bulk-import API's field names.
    expect(imported).toEqual(
      styles.map((s) => ({
        name: s.name,
        source: s.guideline_source_id === 1 ? 'BJCP, 2021' : 'Custom',
        style_code: s.style_code,
        abv_min: s.abv_min,
        abv_max: s.abv_max,
        og_min: s.og_min,
        og_max: s.og_max,
        fg_min: s.fg_min,
        fg_max: s.fg_max,
        ibu_min: s.ibu_min,
        ibu_max: s.ibu_max,
        ebc_min: s.color_min_ebc,
        ebc_max: s.color_max_ebc,
        srm_min: s.color_min_srm,
        srm_max: s.color_max_srm,
        description: s.description,
        // The export's three later columns, empty for these two styles.
        subcategory: null,
        beverage_type: null,
        url: null,
      }))
    )
  })

  it('keeps a cider style a cider style through export and import', () => {
    const perry = {
      id: 31,
      name: 'Common Perry',
      style_code: 'C4A',
      guideline_source_id: 3,
      subcategory: 'Perry',
      beverage_type: 'cider',
      og_min: 1.05,
      og_max: 1.06,
      fg_min: 1,
      fg_max: 1.02,
      abv_min: 5,
      abv_max: 8,
      source_url: 'https://www.bjcp.org/style/2025/C4/C4A/common-perry/',
    }
    const csv = beerStylesCsv([perry], () => 'BJCP Cider 2025')
    expect(csv.split('\n')[1]).toBe(
      '31,Common Perry,C4A,BJCP Cider 2025,5,8,1.05,1.06,1,1.02,,,,,,,,Perry,cider,https://www.bjcp.org/style/2025/C4/C4A/common-perry/'
    )
    const [imported] = parseBeerStylesCsv(csv)
    expect(imported).toMatchObject({
      name: 'Common Perry',
      source: 'BJCP Cider 2025',
      subcategory: 'Perry',
      beverage_type: 'cider',
      url: perry.source_url,
      ibu_min: null,
      srm_min: null,
    })
    expect(beerStyleImportRequests([imported])).toEqual([
      { source_name: 'BJCP Cider 2025', styles: [expect.objectContaining({ beverage_type: 'cider', subcategory: 'Perry' })] },
    ])
  })

  it('reads the drink in any case, and a drink it does not know as none', () => {
    expect(
      parseBeerStylesCsv('Name,Beverage,Category\nA,Cider,Perry\nB,BEER,\nC,sake,Rice\nD,,Cider Styles\n')
    ).toEqual([
      { name: 'A', beverage_type: 'cider', subcategory: 'Perry' },
      { name: 'B', beverage_type: 'beer', subcategory: null },
      // Left to the server, which goes by the category heading.
      { name: 'C', beverage_type: null, subcategory: 'Rice' },
      { name: 'D', beverage_type: null, subcategory: 'Cider Styles' },
    ])
  })

  it('reads a BOM, CRLF line ends and an old export\'s "None" code', () => {
    expect(parseBeerStylesCsv('﻿Name,Style Code,IBU Min\r\n"Lager, pale",None,0\r\n')).toEqual([
      { name: 'Lager, pale', style_code: null, ibu_min: 0 },
    ])
  })

  it('reads a decimal IBU as it is written, not cut to a whole number (#550)', () => {
    expect(parseBeerStylesCsv('Name,IBU Min,IBU Max\nGose,7.5,12\n')).toEqual([
      { name: 'Gose', ibu_min: 7.5, ibu_max: 12 },
    ])
  })

  it('sends each source its own rows, and rows without one to "CSV Import" (#550)', () => {
    const styles = parseBeerStylesCsv(
      'Name,Source,IBU Min\nAmerican IPA,BJCP 2021,40\nGose,Brewers Association,7.5\n' +
        'Mine,Unknown,1\nBerliner Weisse,BJCP 2021,3\nNo source,,2\n'
    )
    expect(beerStyleImportRequests(styles)).toEqual([
      {
        source_name: 'BJCP 2021',
        styles: [
          { name: 'American IPA', ibu_min: 40 },
          { name: 'Berliner Weisse', ibu_min: 3 },
        ],
      },
      { source_name: 'Brewers Association', styles: [{ name: 'Gose', ibu_min: 7.5 }] },
      {
        source_name: 'CSV Import',
        styles: [
          { name: 'Mine', ibu_min: 1 },
          { name: 'No source', ibu_min: 2 },
        ],
      },
    ])
    // A file with no Source column at all: everything to "CSV Import", as before.
    expect(beerStyleImportRequests(parseBeerStylesCsv('name,abv_min\nAgent Lager,4.5\n'))).toEqual([
      { source_name: 'CSV Import', styles: [{ name: 'Agent Lager', abv_min: 4.5 }] },
    ])
  })

  it('refuses a file without data rows or without a named style', () => {
    expect(() => parseBeerStylesCsv('name\n')).toThrow('CSV file must have at least a header and one data row')
    expect(() => parseBeerStylesCsv('name,abv_min\n,5\n')).toThrow('No valid styles found in CSV')
  })
})

describe('the refresh run', () => {
  it('says what changed rather than "0 new" (#438)', () => {
    expect(beerStyleRefreshSummary(null)).toBe('')
    expect(beerStyleRefreshSummary({ id: 1, status: 'success', imported_count: 2, updated_count: 10, total_count: 16 })).toBe(
      '2 added · 10 updated · 16 styles in total'
    )
    expect(beerStyleRefreshSummary({ id: 1, status: 'success', imported_count: 0 })).toBe('nothing changed')
  })

  it('formats its times, and nothing for none', () => {
    expect(formatBeerStyleRefreshTime(null)).toBe('')
    // The app's one format, in the browser's locale (lib/dates, 2.1.1).
    expect(formatBeerStyleRefreshTime('2026-12-10T08:05:00Z')).toBe(formatShortDateTime('2026-12-10T08:05:00Z'))
    expect(formatBeerStyleRefreshTime('2026-12-10T08:05:00Z')).toMatch(/^(10 Dec, \d{2}:05|Dec 10, \d{2}:05 [AP]M)$/)
  })
})
