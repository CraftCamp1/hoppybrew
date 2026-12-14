/**
 * How lib/echarts.ts turns the chart's events into the option builders'
 * terms: a click into a time and the reading under the pointer, a mouse drag
 * into a window, a pan into the new window; and the wheel left to the page.
 *
 * ECharts is mocked: a stand-in instance records what is set and lets the
 * spec fire its events. One pixel is one second on the time axis, and a
 * value is drawn at its own number of pixels.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Handler = (event: any) => void

const { fake } = vi.hoisted(() => {
  const fake = {
    option: {} as Record<string, any>,
    events: {} as Record<string, Handler[]>,
    zrEvents: {} as Record<string, Handler[]>,
    setOption: vi.fn(),
    dispatchAction: vi.fn(),
    dispose: vi.fn(),
    disposed: false,
    selected: {} as Record<string, boolean>,
    zoom: { startValue: 0, endValue: 0, start: 0, end: 100 },
  }
  return { fake }
})

vi.mock('echarts/core', () => ({
  use: vi.fn(),
  init: vi.fn(() => ({
    setOption: (o: Record<string, any>) => {
      fake.option = o
      fake.setOption(o)
    },
    dispatchAction: fake.dispatchAction,
    on: (name: string, handler: Handler) => {
      ;(fake.events[name] ??= []).push(handler)
    },
    getZr: () => ({
      on: (name: string, handler: Handler) => {
        ;(fake.zrEvents[name] ??= []).push(handler)
      },
    }),
    containPixel: (_finder: unknown, [x, y]: number[]) => x >= 0 && x <= 600 && y >= 0 && y <= 300,
    convertFromPixel: (_finder: unknown, [x, y]: number[]) => [x * 1000, y],
    convertToPixel: (_finder: unknown, [t, v]: number[]) => [t / 1000, v],
    getOption: () => ({
      ...fake.option,
      legend: [{ selected: fake.selected }],
      dataZoom: [fake.zoom],
    }),
    isDisposed: () => fake.disposed,
    dispose: () => {
      fake.disposed = true
      fake.dispose()
    },
    resize: vi.fn(),
  })),
}))
vi.mock('echarts/charts', () => ({ LineChart: {}, ScatterChart: {} }))
vi.mock('echarts/components', () => ({
  DataZoomInsideComponent: {},
  DataZoomSliderComponent: {},
  GridComponent: {},
  LegendComponent: {},
  LegendScrollComponent: {},
  MarkAreaComponent: {},
  MarkLineComponent: {},
  TooltipComponent: {},
}))
vi.mock('echarts/renderers', () => ({ SVGRenderer: {} }))

const { drawChart, POINT_HIT_PX } = await import('@/lib/echarts')

const fire = (name: string, event: any) => (fake.events[name] ?? []).forEach((h) => h(event))
const fireZr = (name: string, event: any) => (fake.zrEvents[name] ?? []).forEach((h) => h(event))
const mouse = (x: number, y: number, extra: Record<string, unknown> = {}) => ({
  offsetX: x,
  offsetY: y,
  event: { button: 0, shiftKey: false, pointerType: 'mouse', ...extra },
})

const SERIES = [
  { id: 'gravity:device-1', name: 'Gravity · A', data: [[100_000, 150, 11], [200_000, 160, 12]] },
  { id: 'gravity:device-2', name: 'Gravity · B', data: [[100_000, 250, 21]] },
  { id: 'marks', name: 'marks', data: [] },
]

let el: HTMLElement
beforeEach(() => {
  fake.option = {}
  fake.events = {}
  fake.zrEvents = {}
  fake.selected = {}
  fake.disposed = false
  fake.setOption.mockClear()
  fake.dispatchAction.mockClear()
  fake.dispose.mockClear()
  el = document.createElement('div')
  el.style.fontFamily = 'Inter, sans-serif'
  document.body.appendChild(el)
})
afterEach(() => {
  document.body.innerHTML = ''
})

describe('drawChart', () => {
  it('hands ECharts the option without the handlers, in the page font', () => {
    drawChart(el, { textStyle: { fontFamily: 'inherit' }, series: SERIES, handlers: { click: vi.fn() } })
    expect(fake.setOption).toHaveBeenCalledTimes(1)
    expect(fake.option.handlers).toBeUndefined()
    expect(fake.option.textStyle.fontFamily).toBe('Inter, sans-serif')
  })

  it('reports a click on a marker as that point', () => {
    const click = vi.fn()
    drawChart(el, { series: SERIES, handlers: { click } })
    fire('click', { seriesId: 'gravity:device-2', data: SERIES[1].data[0] })
    fireZr('click', mouse(100, 250))
    expect(click).toHaveBeenCalledTimes(1)
    expect(click.mock.calls[0][0]).toMatchObject({
      time: 100_000,
      chartX: 100,
      chartY: 250,
      item: { seriesId: 'gravity:device-2', data: [100_000, 250, 21] },
    })
  })

  it("takes a click close to a line's point for that point, and a click elsewhere for the plot", () => {
    const click = vi.fn()
    drawChart(el, { series: SERIES, handlers: { click } })
    // 6 px from reading 12.
    fireZr('click', mouse(200, 154))
    expect(click.mock.calls[0][0].item).toEqual({ seriesId: 'gravity:device-1', data: [200_000, 160, 12] })
    // Far from every point: the plot, with the nearest fermenter's series.
    fireZr('click', mouse(200 + POINT_HIT_PX + 20, 100))
    expect(click.mock.calls[1][0]).toMatchObject({ item: null, nearestSeriesId: 'gravity:device-1', time: 230_000 })
    // Outside the plot: nothing.
    fireZr('click', mouse(700, 100))
    expect(click).toHaveBeenCalledTimes(2)
  })

  it('leaves out series switched off in the legend', () => {
    const click = vi.fn()
    drawChart(el, { series: SERIES, handlers: { click } })
    fake.selected = { 'Gravity · A': false }
    fireZr('click', mouse(100, 152))
    expect(click.mock.calls[0][0]).toMatchObject({ item: null, nearestSeriesId: 'gravity:device-2' })
  })

  it('turns a mouse drag across the plot into a window, drawing it as it goes', () => {
    const select = vi.fn()
    const click = vi.fn()
    drawChart(el, { series: SERIES, handlers: { select, click } })
    fireZr('mousedown', mouse(300, 100))
    fireZr('mousemove', mouse(120, 100))
    const box = el.querySelector<HTMLElement>('[data-testid="chart-selection"]')!
    expect(box.style.display).toBe('block')
    expect(box.style.left).toBe('120px')
    expect(box.style.width).toBe('180px')
    fireZr('mouseup', mouse(120, 100))
    expect(select).toHaveBeenCalledWith({ min: 120_000, max: 300_000 }, expect.anything())
    expect(box.style.display).toBe('none')
    // The click that ends a drag is not a click.
    fireZr('click', mouse(120, 100))
    expect(click).not.toHaveBeenCalled()
  })

  it('leaves a short drag a click, Shift+drag to the pan and a finger to the page', () => {
    const select = vi.fn()
    drawChart(el, { series: SERIES, handlers: { select } })
    fireZr('mousedown', mouse(300, 100))
    fireZr('mouseup', mouse(304, 100))
    fireZr('mousedown', mouse(300, 100, { shiftKey: true }))
    fireZr('mouseup', mouse(100, 100))
    fireZr('mousedown', mouse(300, 100, { pointerType: 'touch' }))
    fireZr('mouseup', mouse(100, 100))
    expect(select).not.toHaveBeenCalled()
  })

  it('reports a moved window, read off the chart', () => {
    const datazoom = vi.fn()
    drawChart(el, { series: SERIES, handlers: { datazoom } })
    fake.zoom = { startValue: 1000, endValue: 5000, start: 10, end: 50 }
    fire('datazoom', {})
    expect(datazoom).toHaveBeenCalledWith({ min: 1000, max: 5000, start: 10, end: 50 }, expect.anything())
  })

  it('passes legend switches and hovers on', () => {
    const legendselectchanged = vi.fn()
    const hover = vi.fn()
    drawChart(el, { series: SERIES, handlers: { legendselectchanged, hover } })
    fire('legendselectchanged', { selected: { 'Gravity · A': false } })
    expect(legendselectchanged).toHaveBeenCalledWith({ 'Gravity · A': false }, expect.anything())
    fire('mouseover', { seriesId: 'notes', data: { noteId: 3 }, event: { offsetX: 5, offsetY: 6 } })
    fire('mouseout', { seriesId: 'notes' })
    expect(hover.mock.calls.map((c) => c[0])).toEqual([{ seriesId: 'notes', data: { noteId: 3 }, x: 5, y: 6 }, null])
  })

  it('leaves the plain wheel to the page and lets Ctrl+wheel (a pinch) through', () => {
    drawChart(el, { series: SERIES })
    const inner = document.createElement('div')
    el.appendChild(inner)
    const reached = vi.fn()
    inner.addEventListener('wheel', reached)
    const plain = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 40 })
    inner.dispatchEvent(plain)
    expect(reached).not.toHaveBeenCalled()
    expect(plain.defaultPrevented).toBe(false)
    inner.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 40, ctrlKey: true }))
    expect(reached).toHaveBeenCalledTimes(1)
  })

  it('lets go of the chart and its selection box', () => {
    const chart = drawChart(el, { series: SERIES, handlers: { select: vi.fn() } })
    // An update in part goes straight to the chart (the profile's "now").
    chart.setOption({ series: [{ id: 'planned' }] })
    expect(fake.setOption).toHaveBeenCalledTimes(2)
    expect(el.querySelector('[data-testid="chart-selection"]')).not.toBeNull()
    chart.destroy()
    expect(fake.dispose).toHaveBeenCalledTimes(1)
    expect(el.querySelector('[data-testid="chart-selection"]')).toBeNull()
  })
})
