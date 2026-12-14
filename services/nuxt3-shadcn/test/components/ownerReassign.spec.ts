/**
 * The admin's "Change owner" control (GitHub #444).
 *
 * Two things worth pinning. The account list is only fetched when the picker
 * is opened, so a recipe page costs no extra request for anybody who never
 * touches it -- and `GET /users/` is admin-only, so a request fired on mount
 * would 403 for every brewer who opened a recipe. And reassigning a batch
 * tells the admin that the recipe snapshot moves too, before they press Save
 * rather than after.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { ref } from 'vue'

import OwnerReassign from '@/components/OwnerReassign.vue'
import { specGlobals } from '../utils/specGlobals'

const USERS = [
  {
    id: 1,
    username: 'admin',
    full_name: 'admin',
    email: 'admin@example.com',
    role: 'admin',
    is_active: true,
    is_verified: false,
    created_at: '2026-07-08T10:00:00Z',
    first_name: null,
    last_name: null,
  },
  {
    id: 2,
    username: 'alice',
    full_name: 'Alice Example',
    email: 'alice@example.com',
    role: 'brewer',
    is_active: true,
    is_verified: false,
    created_at: '2026-10-25T08:00:00Z',
    first_name: 'Alice',
    last_name: 'Example',
  },
]

const STUBS: Record<string, any> = {
  Icon: { name: 'Icon', template: '<i />' },
}

let wrapper: VueWrapper<any> | null = null
let listCalls = 0

beforeEach(() => {
  listCalls = 0
  // `useApi` answers a `{ data, loading, error }` envelope, so the stub has to
  // as well -- a bare array here would let the component pass a test it could
  // not pass against the real composable.
  specGlobals.useUsers = vi.fn(() => ({
    listUsers: vi.fn(async () => {
      listCalls += 1
      return { data: ref(USERS), loading: ref(false), error: ref(null) }
    }),
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

interface ReassignProps {
  kind: 'recipe' | 'batch'
  ownerId?: number | null
  onAssign: (ownerId: number | null) => Promise<void>
}

const mountControl = (props: ReassignProps) => {
  wrapper = mount(OwnerReassign, { props, global: { stubs: STUBS } })
  return wrapper
}

describe('OwnerReassign', () => {
  it('fetches no accounts until the picker is opened', async () => {
    const onAssign = vi.fn(async () => {})
    const control = mountControl({ kind: 'recipe', ownerId: 2, onAssign })
    await flushPromises()

    // Mounted on every recipe page an admin opens; it must cost nothing.
    expect(listCalls).toBe(0)

    await control.find('[data-testid="owner-reassign-open"]').trigger('click')
    await flushPromises()
    expect(listCalls).toBe(1)
  })

  it('assigns the chosen owner', async () => {
    const onAssign = vi.fn(async () => {})
    const control = mountControl({ kind: 'recipe', ownerId: null, onAssign })

    await control.find('[data-testid="owner-reassign-open"]').trigger('click')
    await flushPromises()

    control.vm.selected = '2'
    await control.find('[data-testid="owner-reassign-save"]').trigger('click')
    await flushPromises()

    expect(onAssign).toHaveBeenCalledWith(2)
  })

  it('sends null when "Unassigned" is chosen', async () => {
    const onAssign = vi.fn(async () => {})
    const control = mountControl({ kind: 'recipe', ownerId: 2, onAssign })

    await control.find('[data-testid="owner-reassign-open"]').trigger('click')
    await flushPromises()

    control.vm.selected = 'unassigned'
    await control.find('[data-testid="owner-reassign-save"]').trigger('click')
    await flushPromises()

    expect(onAssign).toHaveBeenCalledWith(null)
  })

  it('warns that a batch takes its recipe snapshot with it', async () => {
    const control = mountControl({
      kind: 'batch',
      ownerId: 2,
      onAssign: vi.fn(async () => {}),
    })
    await control.find('[data-testid="owner-reassign-open"]').trigger('click')
    await flushPromises()

    expect(control.text()).toContain('recipe snapshot')
  })

  it('says the opposite for a recipe: batches keep their own owner', async () => {
    const control = mountControl({
      kind: 'recipe',
      ownerId: 2,
      onAssign: vi.fn(async () => {}),
    })
    await control.find('[data-testid="owner-reassign-open"]').trigger('click')
    await flushPromises()

    expect(control.text()).toContain('keep their own owner')
  })
})
