/**
 * The admin Users page's list and dialog components (#66 split of
 * pages/users.vue). The page-level behaviour, requests included, is in
 * test/pages/usersPage.spec.ts; these check each component on its own: what it
 * shows for its props, and which event a control sends up.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import UsersAdminsOnlyCard from '@/components/users/UsersAdminsOnlyCard.vue'
import UserCardList from '@/components/users/UserCardList.vue'
import UsersTable from '@/components/users/UsersTable.vue'
import UserFormDialog from '@/components/users/UserFormDialog.vue'
import UserAdoptDialog from '@/components/users/UserAdoptDialog.vue'
import UserDeleteDialog from '@/components/users/UserDeleteDialog.vue'
import UserResetPasswordDialog from '@/components/users/UserResetPasswordDialog.vue'
import { emptyUserForm } from '@/composables/userAdmin'
import { LAST_ADMIN_REASON, type ManagedUser } from '@/composables/useUsers'

const ADMIN = {
  id: 1,
  username: 'admin',
  email: 'admin@example.com',
  first_name: null,
  last_name: null,
  full_name: 'admin',
  role: 'admin',
  is_active: true,
  is_verified: false,
  created_at: '2026-07-08T10:00:00Z',
} as ManagedUser

const BREWER = {
  ...ADMIN,
  id: 2,
  username: 'sambrew',
  email: 'sambrew@example.com',
  full_name: 'Sam Brewer',
  role: 'brewer',
} as ManagedUser

const STUBS = { Icon: { name: 'Icon', template: '<div />' } }

let wrapper: VueWrapper | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
})

const buttonsLabelled = (w: VueWrapper, label: string) =>
  w.findAll('button').filter((b) => b.text().trim() === label)

describe('UsersTable', () => {
  const mountTable = (users: ManagedUser[]) =>
    (wrapper = mount(UsersTable, {
      props: { users, currentUserId: 1 },
      global: { stubs: STUBS },
    }))

  it('counts the accounts and administrators, and marks your own row', () => {
    const table = mountTable([ADMIN, BREWER])
    expect(table.text()).toContain('2 accounts')
    expect(table.text()).toContain('1 administrator')
    expect(table.find('[data-testid="user-row-1"]').text()).toContain('(you)')
    expect(table.find('[data-testid="user-row-2"]').text()).not.toContain('(you)')
  })

  it('greys out the last administrator and says why', () => {
    const table = mountTable([ADMIN, BREWER])
    const adminRow = table.find('[data-testid="user-row-1"]')
    const deactivate = adminRow.findAll('button').find((b) => b.text().trim() === 'Deactivate')!
    expect(deactivate.attributes('disabled')).toBeDefined()
    expect(deactivate.attributes('title')).toBe(LAST_ADMIN_REASON)
    expect(table.text()).toContain('There is one administrator')
  })

  it('says nothing about a single administrator when there are two', () => {
    const table = mountTable([ADMIN, { ...BREWER, role: 'admin' } as ManagedUser])
    expect(table.text()).toContain('2 administrators')
    expect(table.text()).not.toContain('There is one administrator')
  })

  it('sends each row button up with its row', async () => {
    const table = mountTable([ADMIN, BREWER])
    const row = table.find('[data-testid="user-row-2"]')
    for (const label of [
      'Edit',
      'Reset password',
      'Deactivate',
      'Assign unowned data',
      'Delete',
    ]) {
      await row.findAll('button').find((b) => b.text().trim() === label)!.trigger('click')
    }
    for (const event of ['edit', 'reset', 'toggle', 'adopt', 'delete']) {
      expect(table.emitted(event)).toEqual([[BREWER]])
    }
  })
})

describe('UserCardList', () => {
  it('shows one card per account, with its role and the guard note', () => {
    wrapper = mount(UserCardList, {
      props: { users: [ADMIN, { ...BREWER, is_active: false } as ManagedUser], currentUserId: 1 },
      global: { stubs: STUBS },
    })
    const adminCard = wrapper.find('[data-testid="user-card-1"]')
    expect(adminCard.text()).toContain('Administrator')
    expect(adminCard.text()).toContain(LAST_ADMIN_REASON)
    const brewerCard = wrapper.find('[data-testid="user-card-2"]')
    expect(brewerCard.text()).toContain('Deactivated')
    expect(brewerCard.text()).toContain('Reactivate')
  })

  it('sends the card buttons up with their row', async () => {
    wrapper = mount(UserCardList, {
      props: { users: [ADMIN, BREWER], currentUserId: 1 },
      global: { stubs: STUBS },
    })
    await buttonsLabelled(wrapper, 'Edit')[1].trigger('click')
    await buttonsLabelled(wrapper, 'Delete')[1].trigger('click')
    expect(wrapper.emitted('edit')).toEqual([[BREWER]])
    expect(wrapper.emitted('delete')).toEqual([[BREWER]])
  })
})

describe('UsersAdminsOnlyCard', () => {
  it('names who is signed in and points at My account', async () => {
    wrapper = mount(UsersAdminsOnlyCard, {
      props: { user: BREWER },
      global: { stubs: STUBS },
    })
    expect(wrapper.text()).toContain('Admins only')
    expect(wrapper.text()).toContain('sambrew')
    expect(wrapper.text()).toContain('(Brewer)')
    await buttonsLabelled(wrapper, 'Go to My account')[0].trigger('click')
    expect(wrapper.emitted('account')).toHaveLength(1)
  })
})

describe('UserFormDialog', () => {
  const props = (overrides: Record<string, unknown> = {}) => ({
    formOpen: true,
    editing: null as ManagedUser | null,
    form: emptyUserForm(),
    roleLocked: false,
    roleDescription: 'Recipes, batches, inventory - the whole brewing app.',
    formError: null as string | null,
    saving: false,
    ...overrides,
  })

  it('asks for an initial password on a new account only', async () => {
    wrapper = mount(UserFormDialog, { props: props(), global: { stubs: STUBS }, attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).toContain('Initial password')
    expect(document.body.textContent).toContain('Create user')
    wrapper.unmount()
    document.body.innerHTML = ''

    wrapper = mount(UserFormDialog, {
      props: props({ editing: BREWER }),
      global: { stubs: STUBS },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('Edit sambrew')
    expect(document.body.textContent).not.toContain('Initial password')
    expect(document.body.textContent).toContain('Renaming an account signs that person out')
  })

  it('suggests a neutral username, not anybody\'s real one', async () => {
    wrapper = mount(UserFormDialog, { props: props(), global: { stubs: STUBS }, attachTo: document.body })
    await flushPromises()
    const input = document.querySelector('#user-username') as HTMLInputElement
    expect(input.placeholder).toBe('e.g. brewer')
  })

  it('explains a locked role and shows the refusal', async () => {
    wrapper = mount(UserFormDialog, {
      props: props({ editing: ADMIN, roleLocked: true, formError: 'Username already registered' }),
      global: { stubs: STUBS },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain(LAST_ADMIN_REASON)
    expect(document.body.textContent).toContain('Username already registered')
  })

  it('sends Save and Cancel up', async () => {
    wrapper = mount(UserFormDialog, { props: props(), global: { stubs: STUBS }, attachTo: document.body })
    await flushPromises()
    const buttons = [...document.querySelectorAll('button')]
    buttons.find((b) => b.textContent?.trim() === 'Create user')!.click()
    buttons.find((b) => b.textContent?.trim() === 'Cancel')!.click()
    expect(wrapper.emitted('save')).toHaveLength(1)
    expect(wrapper.emitted('close')?.[0]).toEqual([false])
  })
})

describe('the row dialogs', () => {
  it('reset: names the account and sends Set password up', async () => {
    wrapper = mount(UserResetPasswordDialog, {
      props: { resetting: BREWER, resetForm: { password: '', confirm: '' }, resetError: 'The two passwords differ.', saving: false },
      global: { stubs: STUBS },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('Reset the password for sambrew')
    expect(document.body.textContent).toContain('The two passwords differ.')
    ;[...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Set password')!.click()
    expect(wrapper.emitted('submit')).toHaveLength(1)
  })

  it('delete: says Deleting... while saving', async () => {
    wrapper = mount(UserDeleteDialog, {
      props: { deleting: BREWER, deleteError: null, saving: true },
      global: { stubs: STUBS },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('Delete sambrew?')
    expect(document.body.textContent).toContain('Deleting...')
  })

  it('adopt: shows the counts and swaps Cancel for Close once done', async () => {
    wrapper = mount(UserAdoptDialog, {
      props: { adopting: BREWER, adoptResult: { recipes: 1, batches: 2 }, adoptError: null, saving: false },
      global: { stubs: STUBS },
      attachTo: document.body,
    })
    await flushPromises()
    const text = document.body.textContent || ''
    expect(text).toContain('1 recipe and')
    expect(text).toContain('2 batches assigned')
    expect(text).toContain('Close')
    expect(document.querySelector('[data-testid="adopt-confirm"]')).toBeNull()
  })
})
