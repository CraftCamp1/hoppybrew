/**
 * The fermentation chart in a real browser, light and dark, on a phone held
 * upright, a phone turned sideways and a desktop (#695).
 *
 * The owner's words for this page: "the chart is the most important part".
 * The audit for #180 found the chart's settings had not followed the
 * rest of the app:
 *
 *   - in dark mode the tooltip stayed white and the plot was a different
 *     grey from the card around it;
 *   - with the phone sideways the chart (440 px) was taller than the 342 px
 *     under the app bar;
 *   - a touch screen got mouse instructions ("Shift+drag", "Click");
 *   - a phone's axis labels were 10 px.
 *
 * A batch in fermentation on the route sweep's stubs, with two iSpindels and
 * a plan. The clock is pinned, so the window and the "now" line are the same
 * on every run. Set FERMENTATION_SHOTS=<dir> to keep a screenshot of each.
 *
 * The charts are ECharts drawn as SVG: the chart's element holds a div with
 * the <svg>, and the tooltip is a div of its own beside it.
 */
import { expect, test, type Locator, type Page, type Route } from '@playwright/test'
import { PALETTE } from '../../lib/palette'
import { seedSession, stubNetwork } from './stubApi'

/** `#rrggbb` as the browser reports a computed colour. */
const asRgb = (hex: string) =>
  `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(', ')})`

const NOW = Date.parse('2026-12-09T20:00:00Z')
const PITCH = Date.parse('2026-12-07T17:45:00Z')
const HOUR = 3_600_000
const DAY = 24 * HOUR
const iso = (t: number) => new Date(t).toISOString()
/** The phone's app bar (`h-12`, components/Sidebar/index.vue), below `lg`. */
const APP_BAR = 48
/** ECharts' HTML tooltip: the div it styles with its own z-index. */
const TOOLTIP = 'div[style*="z-index: 9999999"]'
/** An axis label: a number, a time or a date ("1.050", "18°", "12:00", "8 Dec"). */
const AXIS_LABEL = /^-?\d/

const BATCH = {
  id: 1,
  batch_name: 'Test amber',
  batch_number: 1,
  batch_size: 20,
  status: 'fermenting',
  recipe_id: 1,
  brew_date: iso(PITCH - 6 * HOUR),
  fermentation_started_at: iso(PITCH),
  created_at: iso(PITCH - DAY),
  updated_at: iso(PITCH),
}

/** Two iSpindels every two hours since the pitch: gravity falls, temperature steady. */
const CHART_DATA = (() => {
  const timestamps: string[] = []
  const gravity: number[] = []
  const temperature: number[] = []
  const device: number[] = []
  const ids: number[] = []
  let id = 1
  for (let t = PITCH + 5 * 60_000; t <= NOW; t += 2 * HOUR) {
    const days = (t - PITCH) / DAY
    for (const d of [1, 2]) {
      timestamps.push(iso(t + d * 20_000))
      gravity.push(Math.round((1.062 - 0.02 * Math.min(days, 2.2) - (d - 1) * 0.003) * 10000) / 10000)
      temperature.push(Math.round((17.6 + d * 0.4 + Math.sin(days * 3) * 0.3) * 10) / 10)
      device.push(d)
      ids.push(id++)
    }
  }
  return {
    timestamps,
    gravity,
    temperature,
    ph: timestamps.map(() => null),
    abv: timestamps.map(() => null),
    attenuation: timestamps.map(() => null),
    device_id: device,
    reading_id: ids,
    devices: { '1': 'iSpindel 1', '2': 'iSpindel 2' },
  }
})()

const PLAN = (() => {
  const at = (days: number) => iso(PITCH + days * DAY)
  const raw = [
    { name: 'Primary', temperature_c: 18, ramp_days: 0, hold_days: 4 },
    { name: 'Free rise', temperature_c: 20, ramp_days: 1, hold_days: 2 },
    { name: 'Cold crash', temperature_c: 2, ramp_days: 1, hold_days: 2 },
  ]
  let cursor = 0
  const steps = raw.map((s, index) => {
    const start = cursor
    cursor += s.ramp_days + s.hold_days
    return {
      index,
      step_order: index + 1,
      name: s.name,
      step_type: null,
      temperature_c: s.temperature_c,
      pressure_psi: null,
      pressure_bar: null,
      ramp_days: s.ramp_days,
      hold_days: s.hold_days,
      total_days: s.ramp_days + s.hold_days,
      notes: null,
      start: at(start),
      hold_start: at(start + s.ramp_days),
      end: at(cursor),
    }
  })
  const target = steps.flatMap((s, i) => [
    { time: s.start, temperature_c: i > 0 && s.ramp_days ? steps[i - 1].temperature_c : s.temperature_c, step_index: i },
    { time: s.end, temperature_c: s.temperature_c, step_index: i },
  ])
  return {
    batch_id: 1,
    profile: { id: 1, name: 'Ale, 18 then 20', is_pressurized: false },
    started_at: at(0),
    now: iso(NOW),
    status: 'in_progress',
    ends_at: at(cursor),
    steps,
    current_index: 0,
    current_phase: 'hold',
    day_of_step: 3,
    next_index: 1,
    next_starts_at: at(4),
    target,
  }
})()

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const VIEWPORTS = [
  { name: 'phone', width: 390, height: 844, touch: true },
  { name: 'phone-sideways', width: 844, height: 390, touch: true },
  { name: 'desktop', width: 1280, height: 900, touch: false },
] as const

const openChart = async (page: Page, baseURL: string, dark: boolean) => {
  const context = page.context()
  // Pinned, but running: the chart animates the lines in by the clock.
  await page.clock.install({ time: NOW })
  await context.addInitScript((mode) => {
    localStorage.setItem('vueuse-color-scheme', mode)
  }, dark ? 'dark' : 'light')
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route(/\/api\/batches\/1(\?.*)?$/, (route) => fulfill(route, BATCH))
  await context.route(/\/api\/batches\/1\/fermentation\/chart-data/, (route) => fulfill(route, CHART_DATA))
  await context.route(/\/api\/batches\/1\/fermentation\/plan/, (route) => fulfill(route, PLAN))
  await page.goto('/batches/1', { waitUntil: 'domcontentloaded' })
  const chart = page.getByTestId('fermentation-chart')
  await expect(chart.locator('svg path').first()).toBeAttached({ timeout: 15_000 })
  await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch(() => undefined)
  // The lines' entry animation (0.6 s).
  await page.waitForTimeout(1_500)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  })
  return chart
}

/** The colour the browser paints behind `el`: its own background or the nearest ancestor's. */
const paintedBackground = (page: Page, selector: string) =>
  page.evaluate((sel) => {
    let el = document.querySelector(sel) as Element | null
    while (el) {
      const bg = getComputedStyle(el).backgroundColor
      if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg
      el = el.parentElement
    }
    return null
  }, selector)

/** The fill of a rectangle ECharts lays behind the plot, or null when there is none. */
const svgBackground = (chart: Locator) =>
  chart.locator('svg').first().evaluate((svg) => {
    const first = svg.querySelector(':scope > rect')
    const fill = first?.getAttribute('fill')
    return fill && fill !== 'none' && fill !== 'transparent' ? fill : null
  })

/** The axis labels' font sizes, in px. */
const axisLabelSizes = (chart: Locator) =>
  chart.locator('svg text').evaluateAll(
    (els, pattern) =>
      els
        .filter((el) => new RegExp(pattern).test((el.textContent || '').trim()))
        .map((el) => parseFloat(getComputedStyle(el).fontSize)),
    AXIS_LABEL.source
  )

for (const vp of VIEWPORTS) {
  for (const dark of [false, true]) {
    const theme = dark ? 'dark' : 'light'
    test.describe(`${vp.name} ${vp.width}x${vp.height} ${theme}`, () => {
      test.use({
        viewport: { width: vp.width, height: vp.height },
        hasTouch: vp.touch,
        isMobile: vp.touch,
        colorScheme: dark ? 'dark' : 'light',
        serviceWorkers: 'block',
      })

      test('the chart fits, follows the theme and speaks to the pointer', async ({ page, baseURL }) => {
        const chart = await openChart(page, baseURL as string, dark)
        // Scrolled to the chart: its top just under the sticky bars (the
        // phone's app bar and the batch header, which folds as the page
        // scrolls, hence twice). Sideways the header is not sticky (#716), so
        // the app bar is the only bar left.
        const headerSticky = await page
          .getByTestId('batch-header')
          .evaluate((el) => getComputedStyle(el).position === 'sticky')
        expect.soft(headerSticky).toBe(vp.name !== 'phone-sideways')
        for (let i = 0; i < 2; i++) {
          await page.evaluate(
            ({ sticky, appBar }) => {
              const chartTop = document.querySelector('[data-testid="fermentation-chart"]')!.getBoundingClientRect().top
              const barsBottom = sticky
                ? document.querySelector('[data-testid="batch-header"]')!.getBoundingClientRect().bottom
                : appBar
              window.scrollBy(0, chartTop - barsBottom)
            },
            { sticky: headerSticky, appBar: APP_BAR }
          )
          await page.waitForTimeout(300)
        }
        const shots = process.env.FERMENTATION_SHOTS
        if (shots) await page.screenshot({ path: `${shots}/${vp.name}-${theme}.png` })
        const box = (await chart.boundingBox())!
        const barsBottom = (await page.getByTestId('batch-header').boundingBox())!
        const under = headerSticky ? barsBottom.y + barsBottom.height : APP_BAR

        // Sized to the screen: sideways, the whole chart is on the screen
        // under the app bar, and fills it -- the batch header has scrolled
        // away, so that is all 342 px (#716); upright and on a desktop it
        // keeps its 60% of the screen, as before.
        if (vp.name === 'phone-sideways') {
          expect.soft(under).toBe(APP_BAR)
          expect.soft(box.y).toBeGreaterThanOrEqual(under - 0.5)
          expect.soft(box.y + box.height).toBeLessThanOrEqual(vp.height + 0.5)
          expect.soft(box.height).toBeGreaterThanOrEqual(vp.height - APP_BAR - 2)
        } else {
          expect.soft(box.height).toBeGreaterThanOrEqual(Math.round(vp.height * 0.6) - 1)
          expect.soft(box.y + box.height).toBeLessThanOrEqual(vp.height + 0.5)
        }

        // The plot is drawn on the card, not on a grey of its own.
        const cardBg = await paintedBackground(page, '[data-testid="trend-view"]')
        const chartBg = await paintedBackground(page, '[data-testid="fermentation-chart"] svg')
        expect.soft(chartBg).toBe(cardBg)
        expect.soft(await svgBackground(chart)).toBe(null)

        // Axis labels readable on a phone.
        const sizes = await axisLabelSizes(chart)
        expect.soft(sizes.length).toBeGreaterThan(0)
        expect.soft(Math.min(...sizes)).toBeGreaterThanOrEqual(12)

        // Help text worded for the pointer in hand.
        const help = (await page.getByTestId('chart-help').innerText()).toLowerCase()
        if (vp.touch) {
          expect.soft(help).toContain('tap')
          expect.soft(help).not.toMatch(/shift|click/)
        } else {
          expect.soft(help).toContain('click')
          expect.soft(help).not.toMatch(/\btap\b/)
        }

        // The tooltip, hovered over the readings, is the card's colour. On
        // every layout the readings cross a fifth of the way in.
        const at = { x: box.x + box.width * 0.2, y: box.y + box.height * 0.4 }
        await page.mouse.move(at.x - 6, at.y)
        await page.mouse.move(at.x, at.y)
        const tip = chart.locator(TOOLTIP)
        await expect(tip).toBeVisible()
        await expect(tip).toContainText('Gravity')
        const tipFill = await tip.evaluate((el) => getComputedStyle(el).backgroundColor)
        const tipText = await tip.evaluate((el) => getComputedStyle(el).color)
        if (dark) {
          expect.soft(tipFill).toBe(asRgb(PALETTE.dark.card))
          expect.soft(tipText).toBe(asRgb(PALETTE.dark.foreground))
        } else {
          expect.soft(tipFill).toBe(asRgb(PALETTE.light.card))
        }

        if (shots) await page.screenshot({ path: `${shots}/${vp.name}-${theme}-tooltip.png` })
      })
    })
  }
}

// The profile temperature chart (a fermentation profile's page), sideways in
// dark mode: on the card, a dark tooltip, and on the screen under the app bar.
const PROFILE = {
  id: 1,
  name: 'Ale, 18 then 20',
  is_pressurized: false,
  is_template: false,
  steps: [
    { id: 1, step_order: 1, name: 'Primary', step_type: 'primary', temperature: 18, duration_days: 4, ramp_days: 0 },
    { id: 2, step_order: 2, name: 'Free rise', step_type: 'secondary', temperature: 20, duration_days: 2, ramp_days: 1 },
    { id: 3, step_order: 3, name: 'Cold crash', step_type: 'cold_crash', temperature: 2, duration_days: 2, ramp_days: 1 },
  ],
}

test.describe('profile temperature chart, phone-sideways 844x390 dark', () => {
  test.use({
    viewport: { width: 844, height: 390 },
    hasTouch: true,
    isMobile: true,
    colorScheme: 'dark',
    serviceWorkers: 'block',
  })

  test('is on the card, with a dark tooltip, and fits under the app bar', async ({ page, baseURL }) => {
    const context = page.context()
    await context.addInitScript(() => localStorage.setItem('vueuse-color-scheme', 'dark'))
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    await context.route(/\/api\/fermentation-profiles\/1(\?.*)?$/, (route) => fulfill(route, PROFILE))
    await page.goto('/profiles/fermentation/1', { waitUntil: 'domcontentloaded' })
    const chart = page.locator('div[_echarts_instance_]').first()
    await expect(chart.locator('svg path').first()).toBeAttached({ timeout: 15_000 })
    await page.waitForTimeout(1_500)
    await chart.scrollIntoViewIfNeeded()

    const box = (await chart.boundingBox())!
    expect.soft(box.height).toBeLessThanOrEqual(390 - APP_BAR)
    expect.soft(await svgBackground(chart)).toBe(null)

    // The third step point (the end of "Primary"'s hold): a small symbol.
    const markers = await chart.locator('svg path').evaluateAll((els) =>
      els
        .map((el) => el.getBoundingClientRect())
        .filter((r) => r.width > 3 && r.width < 14 && r.height > 3 && r.height < 14)
        .map((r) => ({ x: r.x + r.width / 2, y: r.y + r.height / 2 }))
    )
    expect(markers.length).toBeGreaterThan(2)
    const marker = markers[2]
    await page.mouse.move(marker.x - 6, marker.y)
    await page.mouse.move(marker.x, marker.y)
    const tip = chart.locator(TOOLTIP)
    await expect(tip).toBeVisible()
    expect.soft(await tip.evaluate((el) => getComputedStyle(el).backgroundColor)).toBe(asRgb(PALETTE.dark.card))
    expect.soft(await tip.evaluate((el) => getComputedStyle(el).color)).toBe(asRgb(PALETTE.dark.foreground))
    const shots = process.env.FERMENTATION_SHOTS
    if (shots) await page.screenshot({ path: `${shots}/profile-sideways-dark-tooltip.png` })
  })
})
