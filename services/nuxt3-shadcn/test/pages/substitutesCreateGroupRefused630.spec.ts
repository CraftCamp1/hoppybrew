/**
 * Creating a substitution group the server refuses (#630).
 *
 * A second group with the same name and ingredient type is now a 409 with a
 * sentence ("A fermentable substitute group named 'Pilsner malt' already
 * exists"). The page used to put ofetch's own message ("[POST] ...: 409
 * Conflict") in the page-wide alert, behind the still-open dialog. It now
 * shows the server's sentence in the dialog, where the brewer is looking, and
 * keeps the dialog and what was typed.
 *
 * The page is mounted shallow: what is checked is the dialog's error state
 * (`createGroupError`, the text the dialog shows), not the dialog itself.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'

import SubstitutesPage from '@/pages/references/substitutes.vue'

// vi.mock is hoisted above the imports; `createGroup` is hoisted with it.
const { createGroup } = vi.hoisted(() => ({ createGroup: vi.fn() }))

vi.mock('@/composables/useSubstitutes', () => ({
  useSubstitutes: () => ({
    listGroups: vi.fn(async () => []),
    listManufacturers: vi.fn(async () => []),
    listEntries: vi.fn(async () => []),
    createGroup,
    addEntry: vi.fn(),
    deleteGroup: vi.fn(),
    deleteEntry: vi.fn(),
  }),
}))

let wrapper: VueWrapper<any> | null = null

async function mountPage() {
  // The page's auto-imported components are not registered here; they do not
  // matter to the create, so quiet their warnings.
  wrapper = shallowMount(SubstitutesPage, { global: { config: { warnHandler: () => {} } } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.stubGlobal('definePageMeta', () => {})
  createGroup.mockReset()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('creating a substitution group', () => {
  it("shows the server's sentence in the dialog when the name is taken", async () => {
    const detail = "A fermentable substitute group named 'Pilsner malt' already exists"
    createGroup.mockRejectedValue(
      Object.assign(new Error('[POST] "/api/substitutes/groups": 409 Conflict'), {
        data: { detail },
      })
    )
    const page = await mountPage()
    page.vm.showAddDialog = true
    page.vm.newGroup.name = 'Pilsner malt'

    await page.vm.createGroup()
    await flushPromises()

    expect(page.vm.createGroupError).toBe(detail)
    expect(page.vm.showAddDialog).toBe(true)
    expect(page.vm.newGroup.name).toBe('Pilsner malt')
    // Not the page-wide alert behind the dialog.
    expect(page.vm.error).toBeNull()
  })

  it('falls back to the error message without a server sentence', async () => {
    createGroup.mockRejectedValue(new Error('Network down'))
    const page = await mountPage()
    page.vm.showAddDialog = true

    await page.vm.createGroup()

    expect(page.vm.createGroupError).toBe('Network down')
  })

  it('clears the refusal when the dialog is opened again and on success', async () => {
    createGroup.mockRejectedValueOnce(new Error('Nope'))
    const page = await mountPage()
    page.vm.showAddDialog = true
    await page.vm.createGroup()
    expect(page.vm.createGroupError).toBe('Nope')

    page.vm.showAddDialog = false
    await flushPromises()
    page.vm.showAddDialog = true
    await flushPromises()
    expect(page.vm.createGroupError).toBeNull()

    createGroup.mockResolvedValueOnce({ id: 1 })
    await page.vm.createGroup()
    await flushPromises()
    expect(page.vm.createGroupError).toBeNull()
    expect(page.vm.showAddDialog).toBe(false)
  })
})
