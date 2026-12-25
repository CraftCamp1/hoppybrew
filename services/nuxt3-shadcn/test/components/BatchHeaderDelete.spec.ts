/**
 * "Delete Batch" in the batch header's menu is for a brewer or an admin
 * (#497). A viewer's delete is refused by the API (`may_write`), so the menu
 * does not offer it; an identity that has not loaded is treated the same.
 *
 * The dropdown's parts are rendered inline (no portal, always open) so the
 * menu's items can be read without driving radix's pointer events.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { flushPromises, mount } from '@vue/test-utils'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import { mayWriteRole } from '@/composables/useCurrentUser'
import { specGlobals } from '../utils/specGlobals'

const passThrough = { template: '<div><slot /></div>' }
const menuItem = {
  emits: ['click'],
  template: '<div role="menuitem" @click="$emit(\'click\')"><slot /></div>',
}

const BATCH = asBatch({
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  batch_size: 20,
  status: 'fermenting',
  owner_id: 1,
  owner: null,
})

function setRole(role: string | null) {
  useState<unknown>('current-user', () => null).value = role
    ? { id: 1, username: 'u', role, full_name: 'U' }
    : null
  // Loaded, so the header's load() is a no-op and sends nothing.
  useState<boolean>('current-user-loaded', () => false).value = true
}

const mountHeader = async () => {
  const wrapper = mount(BatchHeader, {
    props: { batch: BATCH, currentPhase: 'fermenting' },
    global: {
      stubs: {
        DropdownMenu: passThrough,
        DropdownMenuTrigger: passThrough,
        DropdownMenuContent: passThrough,
        DropdownMenuLabel: passThrough,
        DropdownMenuSeparator: { template: '<hr />' },
        DropdownMenuItem: menuItem,
        OwnerBadge: true,
        OwnerReassign: true,
      },
    },
  })
  await flushPromises()
  return wrapper
}

const deleteItem = (wrapper: Awaited<ReturnType<typeof mountHeader>>) =>
  wrapper
    .findAll('[role="menuitem"]')
    .find((item) => item.text().includes('Delete Batch'))

describe('BatchHeader "Delete Batch" (#497)', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it.each(['brewer', 'admin'])('is offered to a %s and emits delete', async (role) => {
    setRole(role)
    const wrapper = await mountHeader()

    const item = deleteItem(wrapper)
    expect(item).toBeDefined()
    await item!.trigger('click')
    expect(wrapper.emitted('delete')).toHaveLength(1)
  })

  it('offers "Stock for this batch" to who may write, and not to a viewer', async () => {
    const stockItem = (wrapper: Awaited<ReturnType<typeof mountHeader>>) =>
      wrapper.findAll('[role="menuitem"]').find((item) => item.text() === 'Stock for this batch')
    setRole('brewer')
    const wrapper = await mountHeader()
    await stockItem(wrapper)!.trigger('click')
    expect(wrapper.emitted('open-stock')).toHaveLength(1)

    setRole('viewer')
    expect(stockItem(await mountHeader())).toBeUndefined()
  })

  it('is not offered to a viewer', async () => {
    setRole('viewer')
    const wrapper = await mountHeader()

    expect(deleteItem(wrapper)).toBeUndefined()
    // The rest of the menu is still there for a viewer.
    expect(wrapper.text()).toContain('Export Data')
  })

  it('is not offered while nobody is known to be signed in', async () => {
    setRole(null)
    const wrapper = await mountHeader()

    expect(deleteItem(wrapper)).toBeUndefined()
  })
})

describe('mayWriteRole', () => {
  it('lets a brewer and an admin write, and nobody else', () => {
    expect(mayWriteRole('admin')).toBe(true)
    expect(mayWriteRole('brewer')).toBe(true)
    expect(mayWriteRole('viewer')).toBe(false)
    expect(mayWriteRole('superuser')).toBe(false)
    expect(mayWriteRole(null)).toBe(false)
    expect(mayWriteRole(undefined)).toBe(false)
  })
})
