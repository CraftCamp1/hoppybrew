/**
 * Removing one entry from a substitution group (#673).
 *
 * `useSubstitutes().deleteEntry` (`DELETE /substitutes/entries/{id}`) had no
 * button: an entry added by mistake could only go by deleting the whole group.
 * The Detailed View now lists each group's entries (from
 * `GET /substitutes/groups/{id}/entries`), each with a Remove button that asks
 * first. A viewer may read the table but the API refuses every change, so a
 * viewer gets no Remove button, nor any other control that writes.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import SubstitutesPage from '@/pages/references/substitutes.vue'

const { listGroups, listEntries, deleteEntry } = vi.hoisted(() => ({
  listGroups: vi.fn(),
  listEntries: vi.fn(),
  deleteEntry: vi.fn(),
}))

vi.mock('@/composables/useSubstitutes', () => ({
  useSubstitutes: () => ({
    listGroups,
    listManufacturers: vi.fn(async () => []),
    listEntries,
    createGroup: vi.fn(),
    addEntry: vi.fn(),
    deleteGroup: vi.fn(),
    deleteEntry,
  }),
}))

const GROUP = {
  id: 3,
  name: 'Pilsner malt',
  ingredient_type: 'fermentable' as const,
  ebc_min: 3,
  ebc_max: 4.5,
  description: null,
  entry_count: 2,
  manufacturer_list: ['Viking Malt', 'Weyermann'],
  is_active: true,
}
const ENTRIES = [
  { id: 11, group_id: 3, manufacturer: 'Weyermann', name: 'Pilsner Malt', ebc_value: '3-4.9', notes: null, is_verified: false },
  { id: 12, group_id: 3, manufacturer: 'Viking Malt', name: 'Pilsner', ebc_value: null, notes: null, is_verified: false },
]

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardDescription: slot,
  CardContent: slot,
  Badge: { template: '<span><slot /></span>' },
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
  Button: { inheritAttrs: true, template: '<button><slot /></button>' },
  Input: true,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: slot,
  Table: slot,
  TableHeader: slot,
  TableBody: slot,
  TableRow: slot,
  TableHead: slot,
  TableCell: slot,
  // The dialogs are closed; their buttons are not what is checked here.
  Dialog: true,
}

let wrapper: VueWrapper<any> | null = null
let confirmSpy: ReturnType<typeof vi.fn>

function setRole(role: string) {
  useState('current-user', () => null).value = { id: 1, username: 'u', role, full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
}

async function mountPage() {
  wrapper = mount(SubstitutesPage, { global: { stubs: STUBS } })
  // The filters are debounced; nothing here changes them.
  await flushPromises()
  return wrapper
}

const removeButtons = (w: VueWrapper) => w.findAll('[data-testid^="substitute-entry-remove-"]')

beforeEach(() => {
  vi.stubGlobal('definePageMeta', () => {})
  confirmSpy = vi.fn(() => true)
  vi.stubGlobal('confirm', confirmSpy)
  listGroups.mockReset().mockResolvedValue([GROUP])
  listEntries.mockReset().mockResolvedValue(ENTRIES)
  // The delete answers 204 with no body since #233, so `$fetch` resolves undefined.
  deleteEntry.mockReset().mockResolvedValue(undefined)
  setRole('brewer')
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the Detailed View lists the entries of each group', () => {
  it('asks for each group’s entries and shows them', async () => {
    const page = await mountPage()

    expect(listEntries).toHaveBeenCalledWith(3)
    const text = page.text()
    expect(text).toContain('Weyermann')
    expect(text).toContain('Pilsner Malt')
    expect(text).toContain('3-4.9')
    expect(text).toContain('Viking Malt')
  })

  it('falls back to the manufacturer names when the entries cannot be read', async () => {
    listEntries.mockRejectedValue(new Error('Network down'))
    const page = await mountPage()

    expect(page.text()).toContain('Viking Malt')
    expect(page.text()).toContain('Weyermann')
    expect(removeButtons(page)).toHaveLength(0)
  })
})

describe('removing an entry', () => {
  it('offers a Remove button per entry, named for the entry', async () => {
    const page = await mountPage()

    const buttons = removeButtons(page)
    expect(buttons.map((b) => b.attributes('data-testid'))).toEqual([
      'substitute-entry-remove-11',
      'substitute-entry-remove-12',
    ])
    expect(buttons[0].attributes('aria-label')).toBe('Remove Weyermann Pilsner Malt from Pilsner malt')
  })

  it('asks first, deletes the entry and reloads the table', async () => {
    const page = await mountPage()
    listGroups.mockResolvedValue([{ ...GROUP, entry_count: 1, manufacturer_list: ['Viking Malt'] }])
    listEntries.mockResolvedValue([ENTRIES[1]])

    await removeButtons(page)[0].trigger('click')
    await flushPromises()

    expect(confirmSpy).toHaveBeenCalledTimes(1)
    expect(confirmSpy.mock.calls[0][0]).toContain('Weyermann Pilsner Malt')
    expect(confirmSpy.mock.calls[0][0]).toContain('Pilsner malt')
    expect(deleteEntry).toHaveBeenCalledWith(11)
    expect(listGroups).toHaveBeenCalledTimes(2)
    expect(removeButtons(page).map((b) => b.attributes('data-testid'))).toEqual([
      'substitute-entry-remove-12',
    ])
  })

  it('does nothing when the brewer says no', async () => {
    confirmSpy.mockReturnValue(false)
    const page = await mountPage()

    await removeButtons(page)[0].trigger('click')
    await flushPromises()

    expect(deleteEntry).not.toHaveBeenCalled()
    expect(listGroups).toHaveBeenCalledTimes(1)
  })

  it('shows why a refused removal failed and keeps the entry', async () => {
    deleteEntry.mockRejectedValue(
      Object.assign(new Error('[DELETE] "/api/substitutes/entries/11": 404 Not Found'), {
        data: { detail: 'Substitute entry not found' },
      })
    )
    const page = await mountPage()

    await removeButtons(page)[0].trigger('click')
    await flushPromises()

    expect(page.vm.error).toBe('Substitute entry not found')
    expect(removeButtons(page)).toHaveLength(2)
  })
})

describe('a viewer', () => {
  it('sees the entries but no Remove button and no other write control', async () => {
    setRole('viewer')
    const page = await mountPage()

    expect(page.text()).toContain('Pilsner Malt')
    expect(removeButtons(page)).toHaveLength(0)
    expect(page.text()).not.toContain('Add Group')
    expect(page.text()).not.toContain('Add Entry')
    expect(page.find('[data-testid="substitute-group-delete-3"]').exists()).toBe(false)
    expect(page.find('[data-testid="substitute-group-add-entry-3"]').exists()).toBe(false)
  })

  it('a brewer has the group controls', async () => {
    const page = await mountPage()

    expect(page.text()).toContain('Add Group')
    expect(page.text()).toContain('Add Entry')
    expect(page.find('[data-testid="substitute-group-delete-3"]').exists()).toBe(true)
    expect(page.find('[data-testid="substitute-group-add-entry-3"]').exists()).toBe(true)
  })
})
