import { afterEach, describe, expect, it, vi } from 'vitest'
import { copyText } from '@/lib/handOver'
import { sharedLicence, sharedMashProfile, sharedWaterProfiles, webAddress } from '@/lib/sharedRecipe'

afterEach(() => vi.unstubAllGlobals())

describe('shared recipe helpers', () => {
  it('names a known licence and links to it; an unknown one is only named', () => {
    expect(sharedLicence('CC-BY-4.0')).toEqual({
      label: 'CC BY 4.0', url: 'https://creativecommons.org/licenses/by/4.0/',
    })
    expect(sharedLicence('Other')).toEqual({ label: 'Other', url: null })
    expect(sharedLicence(null)).toBeNull()
  })

  it('only lets an https address become a link', () => {
    expect(webAddress('https://example.org/x')).toBe('https://example.org/x')
    for (const bad of ['javascript:alert(1)', ' https://x', 'http://x', 'data:text/html,x', '', null]) {
      expect(webAddress(bad)).toBeNull()
    }
  })

  it('gives the mash and the water to the recipe page\'s own cards', () => {
    expect(sharedMashProfile({ steps: [{ name: 'Rest', type: null, temperature_c: 66, time_min: 60 }] }))
      .toEqual({ name: undefined, steps: [{ name: 'Rest', type: undefined, step_temp: 66, step_time: 60 }] })
    expect(sharedMashProfile({ steps: [] })).toBeNull()
    expect(sharedWaterProfiles({ calcium_ppm: 80, sulfate_ppm: null })[0]).toMatchObject({ calcium: 80, sulfate: undefined })
    expect(sharedWaterProfiles(null)).toEqual([])
  })
})

describe('copying a text', () => {
  it('uses the clipboard where the browser has one', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    expect(await copyText('abc')).toBe(true)
    expect(writeText).toHaveBeenCalledWith('abc')
  })

  it('falls back to the selected text on plain http, and says when neither works', async () => {
    vi.stubGlobal('navigator', {})
    const field = document.createElement('textarea')
    field.value = 'abc'
    const select = vi.spyOn(field, 'select')
    document.execCommand = vi.fn().mockReturnValue(true)
    expect(await copyText('abc', field)).toBe(true)
    expect(select).toHaveBeenCalled()
    document.execCommand = vi.fn().mockReturnValue(false)
    expect(await copyText('abc', field)).toBe(false)
    expect(await copyText('abc')).toBe(false)
  })
})
