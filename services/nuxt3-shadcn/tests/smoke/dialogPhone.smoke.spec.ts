/**
 * Dialogs fit a phone and their buttons can be reached (#303).
 *
 * The shared dialog was one centred box at every width, with no height limit
 * and no scrolling of its own. On a phone a tall form ran off the top and the
 * bottom of the screen and Save could not be reached. It is now a bottom sheet
 * below the `sm` breakpoint: as wide as the screen, never taller than it,
 * scrolling inside itself, with the footer and the close button kept on screen.
 *
 * This is the measured half of `test/components/DialogPhoneSheet.spec.ts`:
 * jsdom does no layout, so only a browser can say whether a button is really
 * on screen. It rides on the route sweep's stubs -- no backend, empty data --
 * and opens two dialogs that need none:
 *
 *   - Water profiles -> New Profile: a long form, and one whose page already
 *     gave it `max-h-[80vh] overflow-y-auto`;
 *   - Suppliers -> Add Supplier: nothing but the shared dialog's own classes,
 *     on a screen shorter than the form (a phone held sideways).
 *
 * The desktop tests open the first again at a desktop size, where the dialog
 * must still be the centred box it always was, and then a dialog that asks
 * for more than the default 512px:
 *
 *   - Equipment -> New Profile: a form with three- and four-column rows. Its
 *     `max-w-4xl` lost to the shared dialog's `max-w-lg`, so the columns were
 *     about 100px wide and their labels wrapped. It is 896px wide now, and
 *     keeps a margin on a window narrower than that.
 *     (`test/components/DialogDesktopWidth.spec.ts` has the why.)
 */
import { expect, test, type Page } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

interface Box {
  top: number
  bottom: number
  left: number
  right: number
}

interface Measured {
  viewport: { width: number; height: number }
  dialog: Box
  scrollRange: number
  footerButtons: Array<{ label: string; onScreen: boolean }>
  closeOnScreen: boolean
}

/** Where the open dialog and its fixed parts are, at the current scroll. */
const measure = (page: Page): Promise<Measured> =>
  page.evaluate(() => {
    const dialog = [...document.querySelectorAll('[role="dialog"]')].at(-1)!
    const width = window.innerWidth
    const height = window.innerHeight
    // On screen: inside the viewport, and the thing a tap there would hit.
    // A disabled button lets the tap through to its own parent
    // (`pointer-events: none`), which is why a hit on an ancestor counts: an
    // ancestor is never painted over its child, a sticky footer would be.
    const onScreen = (element: Element | null | undefined): boolean => {
      if (!element) return false
      const box = element.getBoundingClientRect()
      if (box.width === 0 || box.height === 0) return false
      if (
        box.top < -0.5 ||
        box.left < -0.5 ||
        box.bottom > height + 0.5 ||
        box.right > width + 0.5
      ) {
        return false
      }
      const hit = document.elementFromPoint(
        box.left + box.width / 2,
        box.top + box.height / 2
      )
      return (
        !!hit &&
        (element === hit || element.contains(hit) || hit.contains(element))
      )
    }
    const buttons = [...dialog.querySelectorAll('button')]
    const close = buttons.find(
      (button) => button.querySelector('.sr-only')?.textContent === 'Close'
    )
    const footer = [...dialog.querySelectorAll('.flex-col-reverse')].at(-1)
    const box = dialog.getBoundingClientRect()
    return {
      viewport: { width, height },
      dialog: {
        top: box.top,
        bottom: box.bottom,
        left: box.left,
        right: box.right,
      },
      scrollRange: dialog.scrollHeight - dialog.clientHeight,
      footerButtons: [...(footer?.querySelectorAll('button') ?? [])].map(
        (button) => ({
          label: button.textContent!.trim(),
          onScreen: onScreen(button),
        })
      ),
      closeOnScreen: onScreen(close),
    }
  })

/** Scroll the dialog to a fraction of its range (0 = top, 1 = end). */
const scrollDialogTo = async (page: Page, fraction: number): Promise<void> => {
  await page.evaluate((f) => {
    const dialog = [...document.querySelectorAll('[role="dialog"]')].at(-1)!
    dialog.scrollTop = Math.round(
      (dialog.scrollHeight - dialog.clientHeight) * f
    )
  }, fraction)
  // Two frames: sticky positions are settled in the frame after the scroll.
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
      )
  )
}

/**
 * Scroll each control of the dialog into view in turn, and list the ones that
 * still cannot be tapped: off the screen, or underneath something else.
 */
const unreachableControls = (page: Page): Promise<string[]> =>
  page.evaluate(async () => {
    const dialog = [...document.querySelectorAll('[role="dialog"]')].at(-1)!
    const width = window.innerWidth
    const height = window.innerHeight
    const controls = [
      ...dialog.querySelectorAll<HTMLElement>(
        'input, select, textarea, button, [role="combobox"]'
      ),
    ].filter((element) => element.getBoundingClientRect().width > 0)
    const unreachable: string[] = []
    for (const element of controls) {
      element.scrollIntoView({ block: 'center', inline: 'nearest' })
      await new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
      )
      const box = element.getBoundingClientRect()
      const inside =
        box.top >= -0.5 &&
        box.left >= -0.5 &&
        box.bottom <= height + 0.5 &&
        box.right <= width + 0.5
      const hit = document.elementFromPoint(
        box.left + box.width / 2,
        box.top + box.height / 2
      )
      const clear =
        !!hit &&
        (element === hit || element.contains(hit) || hit.contains(element))
      if (!inside || !clear) {
        const label =
          element.textContent?.trim() ||
          element.getAttribute('placeholder') ||
          element.id ||
          element.tagName
        unreachable.push(`${label} (${inside ? 'covered' : 'off screen'})`)
      }
    }
    dialog.scrollTop = 0
    return unreachable
  })

const openDialog = async (
  page: Page,
  route: string,
  button: string
): Promise<void> => {
  await page.goto(route, { waitUntil: 'domcontentloaded' })
  await page.getByRole('button', { name: button }).first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  // The open animation moves the dialog; measure it once it has stopped.
  await page.evaluate(() =>
    Promise.all(
      [...document.querySelectorAll('[role="dialog"]')]
        .at(-1)!
        .getAnimations()
        .map((animation) => animation.finished.catch((): undefined => undefined))
    )
  )
}

/** The whole dialog is on the screen, edge to edge, sitting on the bottom. */
const expectBottomSheet = (measured: Measured): void => {
  const { dialog, viewport } = measured
  expect(dialog.top, 'the sheet starts above the screen').toBeGreaterThanOrEqual(
    -0.5
  )
  expect(dialog.bottom, 'the sheet does not sit on the bottom edge').toBeCloseTo(
    viewport.height,
    0
  )
  expect(dialog.left, 'the sheet does not start at the left edge').toBeCloseTo(
    0,
    0
  )
  expect(dialog.right, 'the sheet is not as wide as the screen').toBeCloseTo(
    viewport.width,
    0
  )
}

test.beforeEach(async ({ context, baseURL }) => {
  await seedSession(context)
  await stubNetwork(context, baseURL as string)
})

test.describe('on a phone', () => {
  // The issue's own yardstick: a 375px-wide screen.
  test.use({ viewport: { width: 375, height: 667 }, hasTouch: true })

  test('a long form is a sheet that scrolls with its buttons on screen', async ({
    page,
  }) => {
    await openDialog(page, '/profiles/water', 'New Profile')

    const atTop = await measure(page)
    expectBottomSheet(atTop)
    expect(
      atTop.scrollRange,
      'the form is taller than the screen, so the sheet must scroll'
    ).toBeGreaterThan(50)

    for (const fraction of [0, 0.5, 1]) {
      await scrollDialogTo(page, fraction)
      const measured = await measure(page)
      expectBottomSheet(measured)
      expect(
        measured.footerButtons.length,
        'the dialog has footer buttons'
      ).toBeGreaterThan(1)
      expect(
        measured.footerButtons.filter((button) => !button.onScreen),
        `footer buttons off screen when scrolled to ${fraction * 100}%`
      ).toEqual([])
      expect(
        measured.closeOnScreen,
        `close button on screen when scrolled to ${fraction * 100}%`
      ).toBe(true)
    }

    expect(await unreachableControls(page)).toEqual([])
  })

  test.describe('held sideways', () => {
    test.use({ viewport: { width: 560, height: 375 }, hasTouch: true })

    test('a form taller than the screen stays on it', async ({ page }) => {
      await openDialog(page, '/suppliers', 'Add Supplier')

      const atTop = await measure(page)
      expectBottomSheet(atTop)
      expect(atTop.scrollRange).toBeGreaterThan(50)

      await scrollDialogTo(page, 0.5)
      const scrolled = await measure(page)
      expect(scrolled.footerButtons.every((button) => button.onScreen)).toBe(
        true
      )
      expect(scrolled.closeOnScreen).toBe(true)

      expect(await unreachableControls(page)).toEqual([])
    })
  })

  test.describe('in landscape, wider than sm', () => {
    // An iPhone 12-14 on its side (#180): 844px is past `sm`, so this is the
    // centred box, not the sheet. It had no height limit: Add Supplier ran
    // off the top (the close button) and the bottom (Cancel and Add).
    test.use({ viewport: { width: 844, height: 390 }, hasTouch: true, isMobile: true })

    test('the centred box fits the screen and scrolls', async ({ page }) => {
      await openDialog(page, '/suppliers', 'Add Supplier')

      const { dialog, viewport, scrollRange } = await measure(page)
      expect(dialog.top, 'the dialog starts above the screen').toBeGreaterThanOrEqual(-0.5)
      expect(dialog.bottom, 'the dialog ends below the screen').toBeLessThanOrEqual(
        viewport.height + 0.5
      )
      expect(scrollRange, 'the form is taller than the screen, so it scrolls').toBeGreaterThan(50)

      expect(await unreachableControls(page)).toEqual([])
    })
  })
})

test.describe('on a desktop', () => {
  test.use({ viewport: { width: 1280, height: 800 } })

  test('the dialog is still a centred box', async ({ page }) => {
    await openDialog(page, '/profiles/water', 'New Profile')

    const { dialog, viewport } = await measure(page)
    // A box in the middle, clear of every edge -- not a sheet.
    expect(dialog.right - dialog.left).toBeLessThan(viewport.width * 0.6)
    expect((dialog.left + dialog.right) / 2).toBeCloseTo(viewport.width / 2, 0)
    expect((dialog.top + dialog.bottom) / 2).toBeCloseTo(viewport.height / 2, 0)
    expect(dialog.top).toBeGreaterThan(20)
    expect(dialog.bottom).toBeLessThan(viewport.height - 20)
    // `max-h-[80vh]`, the page's own limit, still applies up here.
    expect(dialog.bottom - dialog.top).toBeLessThanOrEqual(
      viewport.height * 0.8 + 0.5
    )
    // And it is the default width: this one fits it and was not widened.
    expect(dialog.right - dialog.left).toBeCloseTo(512, 0)
  })

  /** Column widths of every grid row of the open dialog, widest grid first. */
  const gridColumns = (page: Page): Promise<number[][]> =>
    page.evaluate(() =>
      [...[...document.querySelectorAll('[role="dialog"]')].at(-1)!.querySelectorAll('.grid')]
        .map((grid) =>
          getComputedStyle(grid)
            .gridTemplateColumns.split(' ')
            .map((track) => parseFloat(track))
        )
        .sort((a, b) => b.length - a.length)
    )

  test('a dialog that asks for more width gets it', async ({ page }) => {
    await openDialog(page, '/profiles/equipment', 'New Profile')

    const { dialog, viewport } = await measure(page)
    // max-w-4xl: 56rem. It used to be 512px, whatever its class said.
    expect(dialog.right - dialog.left).toBeCloseTo(896, 0)
    expect((dialog.left + dialog.right) / 2).toBeCloseTo(viewport.width / 2, 0)

    // The point of the width: the four-column rows have room for a label.
    const [widest] = await gridColumns(page)
    expect(widest.length).toBe(4)
    expect(Math.min(...widest)).toBeGreaterThan(180)

    // Nothing in it scrolls sideways or pokes out of the box.
    const overflow = await page.evaluate(() => {
      const box = [...document.querySelectorAll('[role="dialog"]')].at(-1)!
      const edge = box.getBoundingClientRect()
      return {
        scrolls: box.scrollWidth - box.clientWidth,
        outside: [...box.querySelectorAll('input, textarea, label, button')]
          .filter((element) => {
            const r = element.getBoundingClientRect()
            return r.width > 0 && (r.left < edge.left || r.right > edge.right)
          })
          .map((element) => element.textContent?.trim() || element.id),
      }
    })
    expect(overflow.scrolls).toBeLessThanOrEqual(1)
    expect(overflow.outside).toEqual([])
  })

  test.describe('in a window narrower than the dialog would like', () => {
    test.use({ viewport: { width: 800, height: 800 } })

    test('the wide dialog keeps a margin instead of touching the edges', async ({
      page,
    }) => {
      await openDialog(page, '/profiles/equipment', 'New Profile')

      const { dialog, viewport } = await measure(page)
      // 100vw - 2rem: one rem clear on each side.
      expect(dialog.left).toBeCloseTo(16, 0)
      expect(dialog.right).toBeCloseTo(viewport.width - 16, 0)
    })
  })
})
