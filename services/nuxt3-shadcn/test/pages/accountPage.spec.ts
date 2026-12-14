/**
 * My account: the page everyone has, whatever their role (#436).
 *
 * The point under test is the permission table, from the browser's side: a
 * brewer may change its own name, email and password, and nothing else. So the
 * page must not send `role` or `is_active` even by accident -- a form that
 * posts the whole row back would have "save my name" refused with a 403 about
 * a role the brewer never touched (GitHub #436).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'

import AccountPage from '@/pages/account.vue'
import { specGlobals } from '../utils/specGlobals'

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

function installFetch(options: {
  me: unknown
  failure?: { status: number; detail: string }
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
      if (method === 'PUT' && options.failure) {
        return {
          ok: false,
          status: options.failure.status,
          statusText: 'Error',
          json: async () => ({ detail: options.failure!.detail }),
        } as unknown as Response
      }
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => (url.includes('/auth/me') ? options.me : {}),
      } as unknown as Response
    })
  )
  return calls
}

let wrapper: VueWrapper<any> | null = null

async function mountPage() {
  wrapper = mount(AccountPage, {
    global: { stubs: { Icon: { name: 'Icon', template: '<div />' } } },
  })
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

describe('what the page shows', () => {
  it('shows the username and role as facts, not as fields', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    expect(page.text()).toContain('alice')
    expect(page.text()).toContain('Brewer')
    expect(page.text()).toContain('set by an administrator')
  })

  it('prefills the editable fields from the account', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    expect(page.vm.profileForm).toEqual({
      first_name: 'Alice',
      last_name: 'Example',
      email: 'alice@example.com',
    })
  })

  it('offers a brewer no link to other accounts', async () => {
    installFetch({ me: BREWER })
    const page = await mountPage()

    expect(page.text()).not.toContain('Manage users')
  })

  it('offers an admin the Users page', async () => {
    installFetch({ me: { ...BREWER, role: 'admin' } })
    const page = await mountPage()

    expect(page.text()).toContain('Manage users')
  })
})

describe('saving the profile', () => {
  it('sends only what changed', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.profileForm.first_name = 'Asbjoern'
    await page.vm.saveProfile()
    await flushPromises()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toBe('/api/users/2')
    // No role, no is_active, no username: all three are admin-only and all
    // three would be a 403 on this page.
    expect(put?.body).toEqual({ first_name: 'Asbjoern' })
  })

  it('sends nothing when nothing changed', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    await page.vm.saveProfile()
    await flushPromises()

    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
    expect(page.vm.profileSaved).toBe(true)
  })

  it('refuses an email address that is not one', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.profileForm.email = 'not-an-address'
    await page.vm.saveProfile()
    await flushPromises()

    expect(page.vm.profileError).toBe('Enter a valid email address.')
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
  })

  it('shows the API sentence when the address is taken', async () => {
    installFetch({
      me: BREWER,
      failure: { status: 400, detail: 'Email already registered' },
    })
    const page = await mountPage()

    page.vm.profileForm.email = 'admin@example.com'
    await page.vm.saveProfile()
    await flushPromises()

    expect(page.vm.profileError).toBe('Email already registered')
    expect(page.vm.profileSaved).toBe(false)
  })
})

describe('the controls on the page', () => {
  const buttonsLabelled = (page: VueWrapper<any>, label: string) =>
    page.findAll('button').filter((b) => b.text().trim() === label)

  it('saves the profile from the Save button', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.profileForm.last_name = 'Bordoey'
    await buttonsLabelled(page, 'Save')[0].trigger('click')
    await flushPromises()

    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
      last_name: 'Bordoey',
    })
  })

  it('changes the password from the Change password button', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.passwordForm.current_password = 'old-password'
    page.vm.passwordForm.password = 'a-new-password'
    page.vm.passwordForm.confirm = 'a-new-password'
    await buttonsLabelled(page, 'Change password')[0].trigger('click')
    await flushPromises()

    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
      current_password: 'old-password',
      password: 'a-new-password',
    })
  })

  it('takes an admin to the Users page from the Manage users button', async () => {
    installFetch({ me: { ...BREWER, role: 'admin' } })
    const page = await mountPage()

    await buttonsLabelled(page, 'Manage users')[0].trigger('click')
    await flushPromises()

    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/users')
  })
})

describe('changing your own password', () => {
  it('sends the current password with the new one', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.passwordForm.current_password = 'old-password'
    page.vm.passwordForm.password = 'a-new-password'
    page.vm.passwordForm.confirm = 'a-new-password'
    await page.vm.submitPassword()
    await flushPromises()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.body).toEqual({
      current_password: 'old-password',
      password: 'a-new-password',
    })
    expect(page.vm.passwordChanged).toBe(true)
    // The boxes are emptied, so the new password is not left on the screen.
    expect(page.vm.passwordForm).toEqual({
      current_password: '',
      password: '',
      confirm: '',
    })
  })

  it('will not send a change without the current password', async () => {
    const calls = installFetch({ me: BREWER })
    const page = await mountPage()

    page.vm.passwordForm.password = 'a-new-password'
    page.vm.passwordForm.confirm = 'a-new-password'
    await page.vm.submitPassword()
    await flushPromises()

    expect(page.vm.passwordError).toBe('Enter your current password.')
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
  })

  it('shows the API refusal when the current password is wrong', async () => {
    installFetch({
      me: BREWER,
      failure: { status: 403, detail: 'Your current password is not correct.' },
    })
    const page = await mountPage()

    page.vm.passwordForm.current_password = 'not-the-one'
    page.vm.passwordForm.password = 'a-new-password'
    page.vm.passwordForm.confirm = 'a-new-password'
    await page.vm.submitPassword()
    await flushPromises()

    expect(page.vm.passwordError).toBe('Your current password is not correct.')
    expect(page.vm.passwordChanged).toBe(false)
    // The typed values stay, so the person can correct the one that was wrong.
    expect(page.vm.passwordForm.password).toBe('a-new-password')
  })
})
