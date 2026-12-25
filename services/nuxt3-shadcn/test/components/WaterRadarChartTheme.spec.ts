/**
 * The water radar chart in light and dark mode (#716).
 *
 * It uses no chart library (a plain SVG, #135), so it never had the
 * white tooltip or the grey plot #695 fixed: it has no tooltip and no
 * background, the card shows through. What it did have were status colours
 * written for one background: an ion label with no target was slate-500,
 * 3.5:1 on the dark card, and "over" red-500 was 4.49:1; in light mode the
 * under, in-range and over labels were 3.3-3.8:1. The labels are 11 px, so
 * each needs 4.5:1 on the card and on the page (the profile dialog), in the
 * mode it is drawn in.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import WaterRadarChart from '@/components/WaterRadarChart.vue'
import { WATER_STATUS_COLORS, waterStatusColor, type WaterStatus } from '@/composables/waterRadarChart'
import { contrast, themeVariables } from '../theme/themeFile'

const STATUSES: WaterStatus[] = ['in', 'under', 'over', 'none']

/** `#rrggbb` as `h s% l%`, the theme file's notation, for `contrast`. */
const asHsl = (hex: string): string => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  const d = max - min
  const s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1))
  let h = 0
  if (d !== 0) {
    if (max === r) h = 60 * (((g - b) / d) % 6)
    else if (max === g) h = 60 * ((b - r) / d + 2)
    else h = 60 * ((r - g) / d + 4)
  }
  return `${(h + 360) % 360} ${s * 100}% ${l * 100}%`
}

describe('the radar chart status colours', () => {
  for (const [mode, selector] of [
    ['light', ':root'],
    ['dark', '.dark'],
  ] as const) {
    const theme = themeVariables(selector)
    for (const surface of ['card', 'background'] as const) {
      it.each(STATUSES)(`"%s" is readable on the ${mode} ${surface}`, (status) => {
        const colour = WATER_STATUS_COLORS[mode][status]
        expect(contrast(asHsl(colour), theme[surface])).toBeGreaterThanOrEqual(4.5)
      })
    }
  }

  it('picks the palette of the mode', () => {
    for (const status of STATUSES) {
      expect(waterStatusColor(status, false)).toBe(WATER_STATUS_COLORS.light[status])
      expect(waterStatusColor(status, true)).toBe(WATER_STATUS_COLORS.dark[status])
    }
  })
})

describe('the radar chart', () => {
  afterEach(() => {
    localStorage.clear()
    document.documentElement.className = ''
  })

  const ions = { calcium: 50, magnesium: 10, sodium: 20, chloride: 60, sulfate: 300, bicarbonate: 40 }
  const target = {
    label: 'Pale ale',
    ions: {
      calcium: { min: 50, max: 150 },
      sulfate: { min: 100, max: 250 },
      bicarbonate: { min: 0, max: 30 },
      sodium: { min: 0, max: 50 },
      magnesium: { min: 20, max: 30 },
    },
  }
  const labelFill = (wrapper: ReturnType<typeof mount>, abbr: string) =>
    wrapper.findAll('text').find((t) => t.text() === abbr)?.attributes('fill')

  it('draws its labels in the light palette in light mode', async () => {
    localStorage.setItem('vueuse-color-scheme', 'light')
    const wrapper = mount(WaterRadarChart, { props: { ions, target } })
    await nextTick()
    expect(labelFill(wrapper, 'SO₄²⁻')).toBe(WATER_STATUS_COLORS.light.over)
    expect(labelFill(wrapper, 'Mg²⁺')).toBe(WATER_STATUS_COLORS.light.under)
    expect(labelFill(wrapper, 'Ca²⁺')).toBe(WATER_STATUS_COLORS.light.in)
    expect(labelFill(wrapper, 'Cl⁻')).toBe(WATER_STATUS_COLORS.light.none)
  })

  it('draws its labels, dots and legend in the dark palette in dark mode', async () => {
    localStorage.setItem('vueuse-color-scheme', 'dark')
    const wrapper = mount(WaterRadarChart, { props: { ions, target } })
    await nextTick()
    expect(labelFill(wrapper, 'SO₄²⁻')).toBe(WATER_STATUS_COLORS.dark.over)
    expect(labelFill(wrapper, 'Mg²⁺')).toBe(WATER_STATUS_COLORS.dark.under)
    expect(labelFill(wrapper, 'Ca²⁺')).toBe(WATER_STATUS_COLORS.dark.in)
    expect(labelFill(wrapper, 'Cl⁻')).toBe(WATER_STATUS_COLORS.dark.none)
    const dots = wrapper.findAll('circle').map((c) => c.attributes('fill'))
    expect(dots).toContain(WATER_STATUS_COLORS.dark.over)
    expect(dots).toContain(WATER_STATUS_COLORS.dark.none)
    // The legend under the chart: same colours (the browser serialises them as rgb).
    const legend = wrapper.findAll('div.grid > span').map((s) => s.attributes('style'))
    const over = [1, 3, 5].map((i) => parseInt(WATER_STATUS_COLORS.dark.over.slice(i, i + 2), 16))
    expect(legend.some((s) => s?.includes(`rgb(${over.join(', ')})`))).toBe(true)
  })

  it('has no background of its own: the card shows through', () => {
    const wrapper = mount(WaterRadarChart, { props: { ions } })
    const svg = wrapper.get('svg')
    expect(svg.find('rect').exists()).toBe(false)
    expect(svg.attributes('style') ?? '').not.toContain('background')
  })
})
