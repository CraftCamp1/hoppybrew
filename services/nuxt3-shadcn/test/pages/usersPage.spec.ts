/**
 * The Users page, driven as an admin and as a brewer (GitHub #436).
 *
 * The page is mounted for real against a stubbed network boundary, so what is
 * asserted is the request that would go out and the text that would be on the
 * screen. Two things are worth stating about why each test exists:
 *
 * - **A brewer must not even ask.** The API answers 403 either way, but a page
 *   that fires the request and renders the failure teaches the brewer that
 *   HoppyBrew is broken rather than that the page is not theirs.
 * - **The lockout guard has to be visible before it fires.** With live's one
 *   admin, Deactivate and Delete on that row must be refused by the screen,
 *   not only by the 409.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'

import UsersPage from '@/pages/users.vue'
import { specGlobals } from '../utils/specGlobals'

const ADMIN = {
  id: 1,
  username: 'admin',
  email: 'admin@example.com',
  first_name: null as string | null,
  last_name: null as string | null,
  full_name: 'admin',
  role: 'admin',
  is_active: true,
  is_verified: false,
  created_at: '2026-07-08T10:00:00Z',
}

const BREWER = {
  id: 2,
  username: 'alice',
  email: 'alice@example.com',
  first_name: 'Alice',
  last_name: 'Example',
  full_name: 'Alice Example',
  role: 'brewer',
  is_active: true,
  is_verified: false,
  created_at: '2026-10-25T08:00:00Z',
}

interface Call {
  url: string
  method: string
  body: any
}

/**
 * Stub the network.
 *
 * `me` is who the browser is signed in as, `users` is what `GET /users`
 * answers, and `failures` lets one path answer an error (keyed by
 * "METHOD /path") so a refused delete can be driven end to end.
 */
function installFetch(options: {
  me: unknown
  users?: unknown[]
  failures?: Record<string, { status: number; detail: string }>
  /** What `POST /users/{id}/adopt-unowned` answers (#444). */
  adopt?: { recipes: number; batches: number }
}) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      calls.push({
        url,
        method,
        body: init.body ? JSON.parse(String(init.body)) : null,
      })

      const key = `${method} ${url.replace('/api', '')}`
      const failure = options.failures?.[key]
      if (failure) {
        return {
          ok: false,
          status: failure.status,
          statusText: 'Error',
          json: async () => ({ detail: failure.detail }),
        } as unknown as Response
      }

      // adopt-unowned is checked before the generic /users branch, which
      // would otherwise answer it with the account list.
      const body = url.includes('/auth/me')
        ? options.me
        : url.includes('/adopt-unowned')
          ? (options.adopt ?? { recipes: 0, batches: 0 })
          : url.includes('/users')
            ? (options.users ?? [])
            : {}
      return {
        ok: true,
        status: method === 'DELETE' ? 204 : 200,
        statusText: 'OK',
        json: async () => body,
      } as unknown as Response
    })
  )
  return calls
}

const STUBS: Record<string, any> = {
  Icon: { name: 'Icon', template: '<div />' },
}

let wrapper: VueWrapper<any> | null = null

async function mountPage() {
  wrapper = mount(UsersPage, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => `/api${p}`,
  }))
  specGlobals.navigateTo = vi.fn()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('a brewer opening /users', () => {
  it('reads "Admins only" and is pointed at its own account', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    expect(page.text()).toContain('Admins only')
    expect(page.text()).toContain('managed by an administrator')
    // Its own username and role, so it is clear who the app thinks it is.
    expect(page.text()).toContain('alice')
    expect(page.text()).toContain('Brewer')
  })

  it('does not ask the API for the list at all', async () => {
    const calls = installFetch({ me: BREWER })
    await mountPage()

    expect(calls.map((c) => c.url)).toEqual(['/api/auth/me'])
  })

  it('renders no account table', async () => {
    installFetch({ me: BREWER, users: [ADMIN, BREWER] })
    const page = await mountPage()

    expect(page.text()).not.toContain('admin@example.com')
  })
})

describe('an admin opening /users', () => {
  it('lists every account with its role and status', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    const text = page.text()
    expect(text).toContain('admin')
    expect(text).toContain('Alice Example')
    expect(text).toContain('alice@example.com')
    expect(text).toContain('Administrator')
    expect(text).toContain('Brewer')
  })

  it('fetches the list once', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    await mountPage()

    expect(calls.filter((c) => c.url === '/api/users')).toHaveLength(1)
  })

  it('explains that the single administrator is protected', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    expect(page.text()).toContain('There is one administrator')
  })

  it('refuses to deactivate or delete that administrator', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    expect(page.vm.canToggle(ADMIN)).toBe(false)
    expect(page.vm.canRemove(ADMIN)).toBe(false)
    expect(page.vm.guardNote(ADMIN)).toContain('only active administrator')
  })

  it('allows deactivating the brewer, but not deleting itself', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    expect(page.vm.canToggle(BREWER)).toBe(true)
    expect(page.vm.canRemove(BREWER)).toBe(true)
  })

  it('opens up once a second account is made an administrator', async () => {
    const secondAdmin = { ...BREWER, role: 'admin' }
    installFetch({ me: ADMIN, users: [ADMIN, secondAdmin] })
    const page = await mountPage()

    expect(page.vm.canToggle(ADMIN)).toBe(true)
    // Still not deletable: it is the account this browser is signed in with.
    expect(page.vm.canRemove(ADMIN)).toBe(false)
    expect(page.vm.guardNote(ADMIN)).toContain('signed in with')
    expect(page.text()).not.toContain('There is one administrator')
  })
})

describe('creating an account', () => {
  it('posts the new user and reloads the list', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN] })
    const page = await mountPage()

    page.vm.openCreate()
    page.vm.form.username = 'newbrewer'
    page.vm.form.email = 'new@example.com'
    page.vm.form.first_name = 'New'
    page.vm.form.role = 'brewer'
    page.vm.form.password = 'initial-password'
    await page.vm.save()
    await flushPromises()

    const post = calls.find((c) => c.method === 'POST')
    expect(post?.url).toBe('/api/auth/register')
    expect(post?.body).toMatchObject({
      username: 'newbrewer',
      email: 'new@example.com',
      role: 'brewer',
      password: 'initial-password',
    })
    // The table is re-read rather than patched in the browser.
    expect(calls.filter((c) => c.url === '/api/users')).toHaveLength(2)
  })

  it('says what is missing without sending anything', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN] })
    const page = await mountPage()

    page.vm.openCreate()
    page.vm.form.username = 'newbrewer'
    page.vm.form.email = 'new@example.com'
    page.vm.form.password = 'short'
    await page.vm.save()
    await flushPromises()

    expect(page.vm.formError).toContain('8 characters')
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
  })

  it('shows the API sentence when the username is taken', async () => {
    installFetch({
      me: ADMIN,
      users: [ADMIN],
      failures: {
        'POST /auth/register': {
          status: 400,
          detail: 'Username already registered',
        },
      },
    })
    const page = await mountPage()

    page.vm.openCreate()
    page.vm.form.username = 'admin'
    page.vm.form.email = 'another@example.com'
    page.vm.form.password = 'initial-password'
    await page.vm.save()
    await flushPromises()

    expect(page.vm.formError).toBe('Username already registered')
    // The form stays open on the value that was refused.
    expect(page.vm.formOpen).toBe(true)
  })
})

describe('editing an account', () => {
  it('sends only the fields that changed', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openEdit(BREWER)
    page.vm.form.role = 'admin'
    await page.vm.save()
    await flushPromises()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toBe('/api/users/2')
    // Not the username, not the email: an unchanged username would be refused
    // as a duplicate of itself by a less careful backend, and an unchanged
    // role would drag this request into the last-admin guard.
    expect(put?.body).toEqual({ role: 'admin' })
  })

  it('sends nothing at all when nothing was changed', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openEdit(BREWER)
    await page.vm.save()
    await flushPromises()

    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
    expect(page.vm.formOpen).toBe(false)
  })

  it('locks the role selector on the last administrator', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openEdit(ADMIN)
    await flushPromises()
    expect(page.vm.roleLocked).toBe(true)

    page.vm.openEdit(BREWER)
    await flushPromises()
    expect(page.vm.roleLocked).toBe(false)
  })

  it('resets a password without asking for the old one', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openReset(BREWER)
    page.vm.resetForm.password = 'set-by-admin'
    page.vm.resetForm.confirm = 'set-by-admin'
    await page.vm.submitReset()
    await flushPromises()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.body).toEqual({ password: 'set-by-admin' })
  })

  it('refuses a mistyped reset before sending it', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openReset(BREWER)
    page.vm.resetForm.password = 'set-by-admin'
    page.vm.resetForm.confirm = 'set-by-admi'
    await page.vm.submitReset()
    await flushPromises()

    expect(page.vm.resetError).toBe('The two passwords differ.')
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
  })

  it('deactivates by sending the flag alone', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    await page.vm.toggleActive(BREWER)
    await flushPromises()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toBe('/api/users/2')
    expect(put?.body).toEqual({ is_active: false })
  })

  it('keeps the list on screen when a Deactivate is refused (#568)', async () => {
    const SECOND_ADMIN = { ...BREWER, id: 3, username: 'ops', role: 'admin' }
    const calls = installFetch({
      me: ADMIN,
      users: [ADMIN, BREWER, SECOND_ADMIN],
      failures: {
        'PUT /users/2': { status: 409, detail: 'You cannot deactivate this account' },
      },
    })
    const page = await mountPage()

    await page.vm.toggleActive(BREWER)
    await flushPromises()

    expect(calls.some((c) => c.method === 'PUT' && c.url === '/api/users/2')).toBe(true)
    expect(page.text()).not.toContain('Could not load the accounts')
    expect(page.vm.error).toBeNull()
    // Still listed...
    expect(page.text()).toContain('Alice Example')
    expect(page.text()).toContain('ops')
    // ...with the reason above it.
    const alert = page.find('[data-testid="user-action-error"]')
    expect(alert.exists()).toBe(true)
    expect(alert.text()).toContain(
      'alice was not deactivated: You cannot deactivate this account'
    )
  })

  it('drops the refusal once something else goes through', async () => {
    installFetch({
      me: ADMIN,
      users: [ADMIN, BREWER],
      failures: { 'PUT /users/2': { status: 409, detail: 'No' } },
    })
    const page = await mountPage()
    await page.vm.toggleActive(BREWER)
    await flushPromises()
    expect(page.vm.actionError).toContain('No')

    await page.vm.fetchUsers()
    await flushPromises()
    expect(page.vm.actionError).toBeNull()
    expect(page.find('[data-testid="user-action-error"]').exists()).toBe(false)
  })

  it('reactivates a deactivated account', async () => {
    const disabled = { ...BREWER, is_active: false }
    const calls = installFetch({ me: ADMIN, users: [ADMIN, disabled] })
    const page = await mountPage()

    expect(page.text()).toContain('Reactivate')
    await page.vm.toggleActive(disabled)
    await flushPromises()

    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
      is_active: true,
    })
  })
})

/**
 * The buttons, clicked.
 *
 * The tests above drive the page's own functions, which proves the logic and
 * the requests. These click the real controls instead, because the other half
 * of "the page works" is that each button is wired to the function it is
 * labelled for -- a `@click` pointing at the wrong handler is invisible to
 * every assertion that calls the handler directly.
 */
describe('the controls on the page', () => {
  /** The rendered buttons carrying `label`, in document order. */
  const buttonsLabelled = (page: VueWrapper<any>, label: string) =>
    page.findAll('button').filter((b) => b.text().trim() === label)

  it('opens the New user form from the header button', async () => {
    installFetch({ me: ADMIN, users: [ADMIN] })
    const page = await mountPage()

    await buttonsLabelled(page, 'New user')[0].trigger('click')
    await flushPromises()

    expect(page.vm.formOpen).toBe(true)
    expect(page.vm.editing).toBeNull()
  })

  it('opens the edit form on the row that was clicked', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    // The phone cards come first in the DOM, then the desktop table; both show
    // admin before alice, so the second Edit is admin's row in the table and
    // the last one is alice's.
    const edits = buttonsLabelled(page, 'Edit')
    await edits[edits.length - 1].trigger('click')
    await flushPromises()

    expect(page.vm.editing?.username).toBe('alice')
    expect(page.vm.form.email).toBe('alice@example.com')
  })

  it('deactivates from the row button', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    const deactivate = buttonsLabelled(page, 'Deactivate')
    await deactivate[deactivate.length - 1].trigger('click')
    await flushPromises()

    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
      is_active: false,
    })
  })

  it('does nothing when Deactivate is clicked on the last administrator', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    // admin's own row: disabled, and the handler refuses as well, so a stale
    // render or a keyboard activation cannot get past it either.
    await buttonsLabelled(page, 'Deactivate')[0].trigger('click')
    await flushPromises()

    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
  })

  it('opens the reset-password form from the row button', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    const resets = buttonsLabelled(page, 'Reset password')
    await resets[resets.length - 1].trigger('click')
    await flushPromises()

    expect(page.vm.resetting?.username).toBe('alice')
  })

  it('asks before deleting, and not at all for a protected row', async () => {
    installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    const deletes = buttonsLabelled(page, 'Delete')
    await deletes[deletes.length - 1].trigger('click')
    await flushPromises()
    expect(page.vm.deleting?.username).toBe('alice')

    page.vm.closeDelete(false)
    await deletes[0].trigger('click')
    await flushPromises()
    expect(page.vm.deleting).toBeNull()
  })

  it('sends a brewer to its own account from the admins-only card', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    await buttonsLabelled(page, 'Go to My account')[0].trigger('click')
    await flushPromises()

    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/account')
  })
})

describe('deleting an account', () => {
  it('asks first, then deletes and reloads', async () => {
    const calls = installFetch({ me: ADMIN, users: [ADMIN, BREWER] })
    const page = await mountPage()

    page.vm.openDelete(BREWER)
    await flushPromises()
    // The dialog is teleported out of the page's own tree, so read the
    // document rather than the wrapper.
    const dialog = document.body.textContent || ''
    expect(dialog).toContain('Delete alice?')
    // And it says what delete does *not* take with it. The sentence changed
    // with #444: it used to promise that recipes and batches survive the
    // delete, which is no longer the whole truth -- owning any of them now
    // makes the delete fail outright, so the dialog says that instead.
    expect(dialog).toContain('Its Tasting Journal is deleted with it, photos included.')
    expect(dialog).toContain('the delete is refused')
    // Deactivate is offered as the reversible alternative, in the same breath.
    expect(dialog).toContain('use Deactivate')

    await page.vm.confirmDelete()
    await flushPromises()

    expect(calls.some((c) => c.method === 'DELETE' && c.url === '/api/users/2')).toBe(
      true
    )
    expect(calls.filter((c) => c.url === '/api/users').length).toBe(2)
  })

  it('shows the backend reason when the delete is refused', async () => {
    installFetch({
      me: ADMIN,
      users: [ADMIN, BREWER],
      failures: {
        'DELETE /users/2': {
          status: 409,
          detail: 'This is the only active administrator account',
        },
      },
    })
    const page = await mountPage()

    page.vm.openDelete(BREWER)
    await page.vm.confirmDelete()
    await flushPromises()

    expect(page.vm.deleteError).toBe(
      'This is the only active administrator account'
    )
  })
})

describe('assigning unowned recipes and batches (#444)', () => {
  it('offers the action and reports what it assigned', async () => {
    // The live step in miniature: the install's pre-ownership rows need
    // somebody to belong to, and which user that is is chosen here rather
    // than written into a migration.
    const calls = installFetch({
      me: ADMIN,
      users: [ADMIN, BREWER],
      adopt: { recipes: 70, batches: 34 },
    })
    const page = await mountPage()

    expect(page.text()).toContain('Assign unowned data')

    page.vm.openAdopt(BREWER)
    await flushPromises()
    const dialog = document.body.textContent || ''
    expect(dialog).toContain('Assign unowned recipes and batches to alice?')
    // It must be clear that nothing already owned is touched, or no admin
    // will dare press it twice.
    expect(dialog).toContain('safe to run more than once')

    await page.vm.confirmAdopt()
    await flushPromises()

    expect(
      calls.some(
        (c) => c.method === 'POST' && c.url === '/api/users/2/adopt-unowned'
      )
    ).toBe(true)
    expect(page.vm.adoptResult).toEqual({ recipes: 70, batches: 34 })
    expect(document.body.textContent).toContain('70 recipes and 34 batches assigned')
  })

  it('says so when there was nothing left to assign', async () => {
    // The second run, which is what makes the step safe to repeat.
    installFetch({
      me: ADMIN,
      users: [ADMIN, BREWER],
      adopt: { recipes: 0, batches: 0 },
    })
    const page = await mountPage()

    page.vm.openAdopt(BREWER)
    await page.vm.confirmAdopt()
    await flushPromises()

    expect(document.body.textContent).toContain('0 recipes and 0 batches assigned')
  })

  it('is not offered to a brewer, who never sees the list at all', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    expect(page.text()).toContain('Admins only')
    expect(page.text()).not.toContain('Assign unowned data')
  })
})
