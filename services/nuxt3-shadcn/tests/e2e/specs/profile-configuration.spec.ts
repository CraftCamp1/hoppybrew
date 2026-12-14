/**
 * Water, mash and equipment profiles against the real backend.
 */
import type { Page } from '@playwright/test'
import { createEquipment, expect, test, unique } from '../fixtures/test'

const waterRow = (page: Page, name: string) =>
  page.getByRole('row').filter({ hasText: name })

/** Create a water profile through the dialog and wait for its row. */
const addWaterProfile = async (page: Page, name: string, calcium: string) => {
  await page.getByRole('button', { name: 'New Profile' }).click()
  const dialog = page.getByRole('dialog', { name: 'Create Water Profile' })
  await dialog.getByLabel('Profile Name*').fill(name)
  await dialog.getByLabel('Calcium (Ca²⁺)').fill(calcium)
  await dialog.getByLabel('Sulfate (SO₄²⁻)').fill('250')
  await dialog.getByRole('button', { name: 'Create', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  await expect(waterRow(page, name)).toBeVisible()
}

test.describe('Profile configuration', () => {
  // The /profiles overview only repeated the sidebar's Profiles group and is
  // gone (#122): its address opens the first list, and the group opens each.
  test('the old overview address opens the equipment profiles', async ({ page }) => {
    await page.goto('/profiles')
    await expect(page).toHaveURL(/\/profiles\/equipment$/)
  })

  test('the sidebar opens each kind of profile', async ({ page }) => {
    const kinds: Array<[link: string, url: RegExp, heading: string]> = [
      ['Equipment', /\/profiles\/equipment$/, 'Equipment Profiles'],
      ['Mash Profiles', /\/profiles\/mash$/, 'Mash Profiles'],
      ['Fermentation', /\/profiles\/fermentation$/, 'Fermentation Profiles'],
      ['Water Profiles', /\/profiles\/water$/, 'Water Profiles'],
    ]

    for (const [link, url, heading] of kinds) {
      await page.goto('/dashboard')
      const sidebar = page.getByRole('navigation')
      await sidebar.getByRole('button', { name: 'Profiles' }).click()
      await sidebar.getByRole('link', { name: link, exact: true }).click()
      await expect(page).toHaveURL(url)
      await expect(
        page.getByRole('heading', { name: heading, level: 1 })
      ).toBeVisible()
    }
  })

  test('a water profile is created with its minerals', async ({ page }) => {
    const name = unique('E2E Burton Water')

    await page.goto('/profiles/water')
    await addWaterProfile(page, name, '295')

    const row = waterRow(page, name)
    await expect(row.getByRole('cell', { name: '295.00' })).toBeVisible()
    await expect(row.getByRole('cell', { name: '250.00' })).toBeVisible()

    // From the server, not from the dialog's memory.
    await page.reload()
    await expect(
      waterRow(page, name).getByRole('cell', { name: '295.00' })
    ).toBeVisible()
  })

  test('a water profile is edited', async ({ page }) => {
    const name = unique('E2E Editable Water')

    await page.goto('/profiles/water')
    await addWaterProfile(page, name, '40')

    await waterRow(page, name).getByRole('button', { name: 'Edit' }).click()
    const dialog = page.getByRole('dialog', { name: 'Edit Water Profile' })
    await expect(dialog.getByLabel('Profile Name*')).toHaveValue(name)
    await dialog.getByLabel('Calcium (Ca²⁺)').fill('110')
    await dialog.getByRole('button', { name: 'Update' }).click()
    await expect(dialog).toHaveCount(0)

    await expect(
      waterRow(page, name).getByRole('cell', { name: '110.00' })
    ).toBeVisible()
    await page.reload()
    await expect(
      waterRow(page, name).getByRole('cell', { name: '110.00' })
    ).toBeVisible()
  })

  test('a water profile is deleted after a confirmation', async ({ page }) => {
    const name = unique('E2E Doomed Water')

    await page.goto('/profiles/water')
    await addWaterProfile(page, name, '10')

    page.once('dialog', (dialog) => {
      expect(dialog.message()).toContain(name)
      return dialog.accept()
    })
    await waterRow(page, name).getByRole('button', { name: 'Delete' }).click()

    await expect(waterRow(page, name)).toHaveCount(0)
    await page.reload()
    await expect(
      page.getByRole('heading', { name: 'Water Chemistry Profiles', exact: true })
    ).toBeVisible()
    await expect(waterRow(page, name)).toHaveCount(0)
  })

  test('a built-in water profile can be neither edited nor deleted', async ({
    page,
  }) => {
    await page.goto('/profiles/water')

    // Migration 0042 seeds it and marks it as a default.
    const builtIn = waterRow(page, 'Balanced (Generic)')
    await expect(builtIn).toContainText('Default')
    await expect(builtIn.getByRole('button', { name: 'Edit' })).toBeDisabled()
    await expect(builtIn.getByRole('button', { name: 'Delete' })).toBeDisabled()
    await expect(builtIn.getByRole('button', { name: 'View' })).toBeEnabled()
  })

  test('a mash profile made from a template gets the template steps', async ({
    page,
  }) => {
    const name = unique('E2E Single Infusion')

    await page.goto('/profiles/mash/newMash')
    // The template chooser is a dialog over the form (#644).
    const chooser = page.getByRole('dialog', {
      name: 'Choose Mash Profile Template',
    })
    await chooser
      .getByRole('heading', { name: 'Single Infusion - Medium Body' })
      .click()
    // The name box's placeholder is the template's own name (#685).
    await chooser.getByLabel('Profile Name').fill(name)
    // The page has its own "Use Template" button underneath the dialog.
    await chooser.getByRole('button', { name: 'Use Template' }).click()

    // It opens the new profile, with the template's two steps in it.
    await expect(page).toHaveURL(/\/profiles\/mash\/\d+$/)
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
    await expect(page.getByText('Saccharification Rest').first()).toBeVisible()
    await expect(page.getByText('Mash Out').first()).toBeVisible()

    await page.goto('/profiles/mash')
    const row = page.getByRole('row').filter({ hasText: name })
    await expect(row.getByRole('link', { name })).toBeVisible()
    await expect(row).toContainText(
      'Created from template: Single Infusion - Medium Body'
    )
  })

  test('a mash profile written from scratch is saved and listed', async ({
    page,
  }) => {
    const name = unique('E2E Scratch Mash')

    await page.goto('/profiles/mash/newMash')
    // The template chooser opens as a dialog on top of the form (#644);
    // close it with its corner cross to write one by hand.
    const chooser = page.getByRole('dialog', {
      name: 'Choose Mash Profile Template',
    })
    await chooser.getByRole('button', { name: 'Close' }).click()
    await expect(chooser).toHaveCount(0)

    await page.getByLabel('Profile Name *').fill(name)
    await page.getByLabel('Sparge Temperature (°C)').fill('77')
    await page.getByRole('button', { name: 'Save Profile' }).click()

    await expect(page).toHaveURL(/\/profiles\/mash$/)
    const row = page.getByRole('row').filter({ hasText: name })
    await expect(row.getByRole('link', { name })).toBeVisible()
    await expect(row.getByRole('cell', { name: '77°C' })).toBeVisible()
  })

test('Continue with "Start from Scratch" opens the empty form', async ({
    page,
  }) => {
    await page.goto('/profiles/mash/newMash')
    const chooser = page.getByRole('dialog', {
      name: 'Choose Mash Profile Template',
    })
    await chooser.getByRole('button', { name: 'Continue' }).click()

    await expect(chooser).toHaveCount(0)
    await expect(page.getByLabel('Profile Name *')).toBeEditable()
  })

  test('an equipment profile is created in the dialog', async ({ page }) => {
    const name = unique('E2E Brew Kettle')

    await page.goto('/profiles/equipment')
    await page.getByRole('button', { name: 'New Profile' }).click()
    const dialog = page.getByRole('dialog', { name: 'Create Equipment Profile' })
    await dialog.getByLabel('Equipment Name').fill(name)
    await dialog.getByLabel('Holds up to (L)').fill('50')
    await dialog.getByLabel('Trub/Chiller Loss (L)').fill('2.5')
    await dialog.getByRole('button', { name: 'Create Profile' }).click()
    await expect(dialog).toHaveCount(0)

    const card = page
      .locator('div.rounded-lg')
      .filter({ has: page.getByRole('heading', { name }) })
    await expect(card.getByTestId('equipment-capacity')).toHaveText('50 L')
    await expect(card.getByText('Trub/Chiller: 2.5 L')).toBeVisible()

    await page.reload()
    await expect(page.getByRole('heading', { name })).toBeVisible()
  })

  test('an equipment profile is deleted from its card', async ({
    page,
    api,
  }) => {
    const equipment = await createEquipment(api)

    await page.goto('/profiles/equipment')
    const card = page
      .locator('div.rounded-lg')
      .filter({ has: page.getByRole('heading', { name: equipment.name }) })
    await card.getByTitle('Delete').click()

    const dialog = page.getByRole('dialog', { name: 'Delete Equipment Profile' })
    await expect(dialog).toContainText(equipment.name)
    // Wait for the DELETE itself. While the dialog is open the page behind it
    // is aria-hidden, so "no heading with that name" was already true before
    // the click was sent, and the API check below sometimes ran first and got
    // a 200 (seen on #506's run, 9 Dec 2026).
    const deleted = page.waitForResponse(
      (response) =>
        response.request().method() === 'DELETE' &&
        new URL(response.url()).pathname === `/api/equipment-profiles/${equipment.id}`
    )
    await dialog.getByRole('button', { name: 'Delete Profile' }).click()
    expect((await deleted).ok()).toBe(true)

    await expect(dialog).toBeHidden()
    await expect(
      page.getByRole('heading', { name: equipment.name })
    ).toHaveCount(0)
    const gone = await api.get(`/api/equipment-profiles/${equipment.id}`)
    expect(gone.status()).toBe(404)
  })
})
