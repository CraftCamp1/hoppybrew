/**
 * The water radar chart in a real browser, light and dark (#716).
 *
 * No chart library: a plain SVG (#135), so the card shows through it and it has
 * no tooltip of its own. What is checked is what the eye reads: each 11 px ion
 * label at 4.5:1 or better on the dialog it is drawn in, in both modes, and no
 * background of its own. On the stubbed API: one source water, compared with
 * a style so every status (in range, under, over, no target) is drawn.
 * Set WATER_RADAR_SHOTS=<dir> to keep a screenshot of each.
 */
import { expect, test, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const PROFILE = {
  id: 1,
  name: 'Test tap water',
  profile_type: 'source',
  calcium: 50,
  magnesium: 10,
  sodium: 20,
  chloride: 60,
  sulfate: 300,
  bicarbonate: 40,
  is_default: false,
}

const STYLES = {
  families: {
    pale: {
      label: 'Pale ale',
      ions: {
        calcium: { min: 50, max: 150 },
        magnesium: { min: 20, max: 30 },
        sodium: { min: 0, max: 50 },
        sulfate: { min: 100, max: 250 },
        bicarbonate: { min: 0, max: 30 },
      },
      so4_cl: { min: 2, max: 4, balance: 'hoppy' },
    },
  },
}

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const VIEWPORTS = [
  { name: 'phone', width: 390, height: 844, touch: true },
  { name: 'phone-sideways', width: 844, height: 390, touch: true },
  { name: 'desktop', width: 1280, height: 900, touch: false },
] as const

for (const vp of VIEWPORTS) {
  for (const dark of [false, true]) {
    const theme = dark ? 'dark' : 'light'
    test.describe(`water radar ${vp.name} ${vp.width}x${vp.height} ${theme}`, () => {
      test.use({
        viewport: { width: vp.width, height: vp.height },
        hasTouch: vp.touch,
        isMobile: vp.touch,
        colorScheme: theme,
        serviceWorkers: 'block',
      })

      test('its labels are readable on the dialog and it has no background', async ({ page, baseURL }) => {
        const context = page.context()
        await context.addInitScript((mode) => localStorage.setItem('vueuse-color-scheme', mode), theme)
        await seedSession(context)
        await stubNetwork(context, baseURL as string)
        await context.route(/\/api\/water-profiles\/style-targets/, (route) => fulfill(route, STYLES))
        await context.route(/\/api\/water-profiles(\?.*)?$/, (route) => fulfill(route, [PROFILE]))
        await page.goto('/profiles/water', { waitUntil: 'domcontentloaded' })
        await page.getByRole('button', { name: 'View' }).first().click()
        const dialog = page.getByRole('dialog')
        await dialog.locator('select').selectOption('pale')
        const radar = dialog.getByRole('img', { name: 'Water ion radar chart' })
        await radar.scrollIntoViewIfNeeded()
        await expect(radar.locator('text')).toHaveCount(6)

        const result = await radar.evaluate((svg) => {
          const parse = (c: string) => (c.match(/[\d.]+/g) || []).slice(0, 3).map(Number)
          const lum = ([r, g, b]: number[]) => {
            const lin = (v: number) => {
              const s = v / 255
              return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
            }
            return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
          }
          let el: Element | null = svg
          let bg = 'rgba(0, 0, 0, 0)'
          while (el) {
            const c = getComputedStyle(el).backgroundColor
            if (c && c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') {
              bg = c
              break
            }
            el = el.parentElement
          }
          const lb = lum(parse(bg))
          const labels = [...svg.querySelectorAll('text')].map((t) => {
            const lf = lum(parse(getComputedStyle(t).fill))
            const [hi, lo] = [lf, lb].sort((a, b) => b - a)
            return { label: t.textContent?.trim(), ratio: (hi + 0.05) / (lo + 0.05) }
          })
          return { bg, own: getComputedStyle(svg).backgroundColor, labels }
        })

        expect.soft(result.own).toBe('rgba(0, 0, 0, 0)')
        for (const { label, ratio } of result.labels) {
          expect.soft(ratio, `${label} on ${result.bg}`).toBeGreaterThanOrEqual(4.5)
        }
        const shots = process.env.WATER_RADAR_SHOTS
        if (shots) await page.screenshot({ path: `${shots}/water-radar-${vp.name}-${theme}.png` })
      })
    })
  }
}
