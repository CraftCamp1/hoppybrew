/**
 * The equipment profile cards, over a fixed list of two (fixtures/mockApi.ts).
 *
 * Only `/api/equipment-profiles` is answered here. Creating and deleting a profile
 * against the real backend is in profile-configuration.spec.ts.
 */
import { expect, test } from '../fixtures/test'
import { mockEquipmentList } from '../fixtures/mockApi'
import { equipmentFixtures } from '../fixtures/testData'

test.describe('Equipment profile cards', () => {
  test.beforeEach(async ({ page }) => {
    await mockEquipmentList(page)
    await page.goto('/profiles/equipment')
    await expect(
      page.getByRole('heading', { name: 'Equipment Profiles', exact: true })
    ).toBeVisible()
  })

  test('a card shows what the vessel holds and what it loses', async ({
    page,
  }) => {
    const [first, second] = equipmentFixtures
    await expect(page.getByRole('heading', { name: first.name })).toBeVisible()
    await expect(page.getByRole('heading', { name: second.name })).toBeVisible()

    // Exact strings: each is unique to the first profile.
    await expect(page.getByTestId('equipment-capacity').first()).toHaveText(
      `${first.max_volume} L`
    )
    await expect(
      page.getByText(`Trub/Chiller: ${first.trub_chiller_loss} L`)
    ).toBeVisible()
    await expect(
      page.getByText(`Deadspace: ${first.lauter_deadspace} L`)
    ).toBeVisible()
    await expect(
      page.getByText(`Evaporation: ${first.evap_rate}%/hr`)
    ).toBeVisible()
  })

  test('the new-profile dialog opens and closes', async ({ page }) => {
    await page.getByRole('button', { name: 'New Profile' }).click()

    const dialog = page.getByRole('dialog', { name: 'Create Equipment Profile' })
    await expect(dialog).toBeVisible()
    // Nothing can be created without a name.
    await expect(
      dialog.getByRole('button', { name: 'Create Profile' })
    ).toBeDisabled()

    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toHaveCount(0)
  })

  test('Duplicate posts a copy with "(Copy)" on its name', async ({ page }) => {
    const [request] = await Promise.all([
      page.waitForRequest(
        (req) =>
          new URL(req.url()).pathname === '/api/equipment-profiles' &&
          req.method() === 'POST'
      ),
      page.getByTitle('Duplicate').first().click(),
    ])

    const posted = request.postDataJSON()
    expect(posted.name).toBe(`${equipmentFixtures[0].name} (Copy)`)
    expect(posted.max_volume).toBe(equipmentFixtures[0].max_volume)
    expect(posted).not.toHaveProperty('id')
  })
})
