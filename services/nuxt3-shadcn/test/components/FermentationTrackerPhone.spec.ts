/**
 * The fermentation tracker on a phone (owner, 8 Dec 2026: "this graph is very
 * good on pc, but not so good on mobile").
 *
 * The layout follows the chart's own width (isCompactChart), so these give
 * every element a width: 346 px is the chart on a 412 px Samsung, 958 px the
 * chart on a 1280 px desktop. The chart library is mocked; the options handed to it
 * are what is checked. The clock is the evening of batch 34's pitch.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { COMPACT_LOOKAHEAD_MS } from '@/composables/useFermentationSeries'
import { batch34Plan, NOW_ON_PITCH_EVENING } from './fermentationPlanFixture'
import { axisTitles, fakeChart, plotClick, seriesNames, windowOf } from '../composables/chartOptionReaders'

const { chartSpy } = vi.hoisted(() => ({
  chartSpy: vi.fn((_el: HTMLElement, _options: any) => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/lib/echarts', () => ({ drawChart: chartSpy }))
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const DEVICES = [
  { id: 1, name: 'iSpindel 1 · FermZilla A', device_type: 'ispindel', last_seen_at: null },
  { id: 2, name: 'iSpindel 2 · FermZilla B', device_type: 'ispindel', last_seen_at: null },
]

const CHART = {
  timestamps: ['2026-12-07T17:47:31Z', '2026-12-07T17:47:45Z', '2026-12-07T19:30:00Z', '2026-12-07T19:30:25Z'],
  gravity: [1.061, 1.065, 1.0648, 1.0606],
  temperature: [15.7, 16.5, 16.6, 15.8],
  ph: [null, null, null, null],
  abv: [0, 0, 0, 0],
  attenuation: [0, 0, 0, 0],
  device_id: [2, 1, 1, 2],
  reading_id: [1, 2, 3, 4],
  devices: { '1': DEVICES[0].name, '2': DEVICES[1].name },
}

const PITCH = Date.parse('2026-12-07T17:45:00Z')

let width = 346
const realClientWidth = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')

const mountTracker = async () => {
  ;(globalThis as any).fetch = vi.fn((url: string) => {
    const body = url.includes('/chart-data')
      ? CHART
      : url.includes('/devices')
        ? DEVICES
        : []
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })
  })
  const wrapper = mount(FermentationTracker, {
    props: { batchId: 34, plan: batch34Plan() },
    global: { stubs: { Icon: true } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any

beforeEach(() => {
  chartSpy.mockClear()
  localStorage.clear()
  vi.useFakeTimers({ now: NOW_ON_PITCH_EVENING, toFake: ['Date'] })
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    get: () => width,
  })
})
/** The primary pointer the browser reports: a finger or a mouse. */
const pointer = (kind: 'coarse' | 'fine') => {
  window.matchMedia = vi.fn((query: string) => ({
    matches: query.includes(`pointer: ${kind}`),
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })) as unknown as typeof window.matchMedia
}
const realMatchMedia = window.matchMedia

afterEach(() => {
  if (realMatchMedia) window.matchMedia = realMatchMedia
  else delete (window as { matchMedia?: unknown }).matchMedia
  vi.useRealTimers()
  if (realClientWidth) Object.defineProperty(HTMLElement.prototype, 'clientWidth', realClientWidth)
  document.body.innerHTML = ''
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('on a phone', () => {
  beforeEach(() => {
    width = 346
  })

  it('opens on the readings and a little ahead, not the whole three-week plan', async () => {
    const wrapper = await mountTracker()
    expect(chartSpy).toHaveBeenCalledTimes(1)
    const { legend, yAxis } = lastOptions()
    expect(windowOf(lastOptions())).toEqual({
      min: PITCH - 2 * 3600e3,
      max: NOW_ON_PITCH_EVENING + COMPACT_LOOKAHEAD_MS,
    })
    // One legend: the toolbar's buttons.
    expect(legend.show).toBe(false)
    expect(yAxis.map((a: any) => a.id)).toEqual(['gravity-axis', 'temperature-axis'])
    wrapper.unmount()
  })

  it('shows the whole plan on a tap, and goes back on another', async () => {
    const wrapper = await mountTracker()
    const button = () => wrapper.get('[data-testid="whole-plan"]')
    expect(button().text()).toContain('Show whole plan')
    expect(button().attributes('aria-pressed')).toBe('false')
    // A tap target, not a 36 px chip.
    expect(button().classes()).toContain('min-h-11')

    await button().trigger('click')
    expect(windowOf(lastOptions())).toEqual({ min: null, max: null })
    expect(button().text()).toContain('Back to now')
    expect(button().attributes('aria-pressed')).toBe('true')

    await button().trigger('click')
    expect(windowOf(lastOptions()).max).toBe(NOW_ON_PITCH_EVENING + COMPACT_LOOKAHEAD_MS)
    // A preset ends the whole-plan view too.
    await button().trigger('click')
    await wrapper.get('[data-testid="range-pitch"]').trigger('click')
    expect(windowOf(lastOptions())).toEqual({ min: PITCH, max: NOW_ON_PITCH_EVENING + COMPACT_LOOKAHEAD_MS })
    wrapper.unmount()
  })

  it('offers only the switches this batch has, each with its line style', async () => {
    const wrapper = await mountTracker()
    const toggles = wrapper.findAll('[data-testid^="toggle-"]').map((b) => b.attributes('data-testid'))
    // No pH, no gauge pressure, no notes on this batch.
    expect(toggles).toEqual(['toggle-gravity', 'toggle-temperature', 'toggle-target'])
    expect(wrapper.find('[data-testid="swatch-temperature"] line').attributes('stroke-dasharray')).toBe('3 2')
    expect(wrapper.find('[data-testid="swatch-gravity"] line').attributes('stroke-dasharray')).toBeUndefined()
    // Switching one off still works as on a desktop.
    await wrapper.get('[data-testid="toggle-temperature"]').trigger('click')
    expect(seriesNames(lastOptions()).some((name: string) => name.startsWith('Temperature'))).toBe(false)
    wrapper.unmount()
  })

  it('explains the chart in touch words', async () => {
    pointer('coarse')
    const wrapper = await mountTracker()
    const help = wrapper.get('[data-testid="chart-help"]').text()
    expect(help).toContain('Pinch')
    expect(help).toContain('Tap a point to edit, hide or delete')
    expect(help).not.toContain('Shift')
    wrapper.unmount()
  })

  it('spans the "Add note here" box across the chart instead of off its edge', async () => {
    const wrapper = await mountTracker()
    lastOptions().handlers.click(plotClick({ time: NOW_ON_PITCH_EVENING, chartX: 300, chartY: 120 }), fakeChart())
    await flushPromises()
    const box = wrapper.get('[data-testid="chart-add-note"]')
    expect(box.attributes('style')).toContain('left: 0px')
    expect(box.attributes('style')).toContain('right: 0px')
    expect(box.classes()).toContain('flex-wrap')
    wrapper.unmount()
  })
})

describe('on a desktop', () => {
  beforeEach(() => {
    width = 958
  })

  it('is as before: the whole plan, a legend, axis titles and the desktop help', async () => {
    const wrapper = await mountTracker()
    const { legend } = lastOptions()
    expect(windowOf(lastOptions())).toEqual({ min: null, max: null })
    expect(legend.show).toBe(true)
    expect(axisTitles(lastOptions())).toEqual(['Gravity (SG)', 'Temperature (°C)', 'Pressure (bar / psi)'])
    expect(wrapper.find('[data-testid="whole-plan"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid^="toggle-"]')).toHaveLength(6)
    expect(wrapper.find('[data-testid^="swatch-"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="chart-help"]').text()).toContain('Shift')
    wrapper.unmount()
  })
})

// A phone held sideways (#695): the chart is desktop-wide but only 292 px
// tall (the screen under the app bar and the batch header). Desktop layout,
// but no legend: the toolbar's buttons show the line styles, as on a phone.
describe('on a phone held sideways', () => {
  const realClientHeight = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientHeight')
  let height = 292
  beforeEach(() => {
    width = 796
    Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => height })
  })
  afterEach(() => {
    if (realClientHeight) Object.defineProperty(HTMLElement.prototype, 'clientHeight', realClientHeight)
  })

  it('drops the legend for the toolbar key and keeps the desktop axes', async () => {
    height = 292
    const wrapper = await mountTracker()
    const { legend } = lastOptions()
    expect(legend.show).toBe(false)
    expect(axisTitles(lastOptions())[0]).toBe('Gravity (SG)')
    expect(wrapper.find('[data-testid="swatch-temperature"] line').attributes('stroke-dasharray')).toBe('3 2')
    wrapper.unmount()
  })

  it('is a desktop chart again when there is the height for a legend', async () => {
    height = 540
    const wrapper = await mountTracker()
    expect(lastOptions().legend.show).toBe(true)
    expect(wrapper.find('[data-testid^="swatch-"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

// The help follows the pointer, not the chart's width (#695): sideways, a
// phone's chart is desktop-wide, and a narrow desktop window has a mouse.
describe('the help text follows the pointer', () => {
  it('a phone held sideways (a wide chart, a finger) gets touch words', async () => {
    width = 796
    pointer('coarse')
    const wrapper = await mountTracker()
    const help = wrapper.get('[data-testid="chart-help"]').text()
    expect(help).toContain('Pinch')
    expect(help).toContain('Tap a point')
    expect(help).not.toMatch(/Shift|Click|click/)
    wrapper.unmount()
  })

  it('a narrow desktop window (a phone-width chart, a mouse) gets mouse words', async () => {
    width = 346
    pointer('fine')
    const wrapper = await mountTracker()
    const help = wrapper.get('[data-testid="chart-help"]').text()
    expect(lastOptions().legend.show).toBe(false)
    expect(help).toContain('Shift')
    expect(help).toContain('Click a point')
    expect(help).not.toMatch(/Tap|tap/)
    wrapper.unmount()
  })
})
