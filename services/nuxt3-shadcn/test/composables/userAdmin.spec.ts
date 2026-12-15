/**
 * The pure helpers behind the admin Users page (#66 split of pages/users.vue):
 * the account form, what a save sends, and the sentences on each row.
 */
import { describe, expect, it } from 'vitest'
import {
  activeAdminCountOf,
  editedUserFields,
  emptyUserForm,
  lastAdminNoteFor,
  newUserPayload,
  roleDescriptionOf,
  userCreatedLabel,
  userFormFor,
  userGuardNote,
} from '@/composables/userAdmin'
import { LAST_ADMIN_REASON, SELF_DELETE_REASON, type ManagedUser } from '@/composables/useUsers'

const row = (overrides: Partial<ManagedUser> = {}): ManagedUser =>
  ({
    id: 2,
    username: 'alice',
    email: 'alice@example.com',
    first_name: 'Alice',
    last_name: null,
    full_name: 'Alice',
    role: 'brewer',
    is_active: true,
    is_verified: false,
    created_at: '2026-10-25T08:00:00Z',
    ...overrides,
  }) as ManagedUser

const ADMIN = row({ id: 1, username: 'admin', role: 'admin' })
const BREWER = row()

describe('the account form', () => {
  it('opens empty as a brewer', () => {
    expect(emptyUserForm()).toEqual({
      username: '',
      first_name: '',
      last_name: '',
      email: '',
      role: 'brewer',
      password: '',
    })
  })

  it('opens an edit from the row, with blanks for missing names and no password', () => {
    expect(userFormFor(BREWER)).toEqual({
      username: 'alice',
      first_name: 'Alice',
      last_name: '',
      email: 'alice@example.com',
      role: 'brewer',
      password: '',
    })
  })
})

describe('what a save sends', () => {
  it('sends nothing when nothing changed', () => {
    expect(editedUserFields(userFormFor(BREWER), BREWER)).toEqual({})
  })

  it('sends only the changed fields, trimmed', () => {
    const form = { ...userFormFor(BREWER), email: ' new@example.com ', role: 'admin' as const }
    expect(editedUserFields(form, BREWER)).toEqual({
      email: 'new@example.com',
      role: 'admin',
    })
  })

  it('does not count surrounding spaces in the username as a change', () => {
    const form = { ...userFormFor(BREWER), username: ' alice ' }
    expect(editedUserFields(form, BREWER)).toEqual({})
  })

  it('sends a cleared name as null and a new one as text', () => {
    const form = { ...userFormFor(BREWER), first_name: '', last_name: 'Example' }
    expect(editedUserFields(form, BREWER)).toEqual({
      first_name: null,
      last_name: 'Example',
    })
  })

  it('builds the new-account body with nulls for empty names', () => {
    expect(
      newUserPayload({
        username: ' newbrewer ',
        first_name: '',
        last_name: 'Last',
        email: ' new@example.com',
        role: 'viewer',
        password: 'initial-password',
      })
    ).toEqual({
      username: 'newbrewer',
      email: 'new@example.com',
      first_name: null,
      last_name: 'Last',
      role: 'viewer',
      password: 'initial-password',
    })
  })
})

describe('the row sentences', () => {
  it('shows the created date, or Unknown', () => {
    // The app's one date format (lib/dates); the specs read it as en-GB.
    expect(userCreatedLabel(BREWER)).toBe('25 Oct 2026')
    expect(userCreatedLabel(row({ created_at: undefined }))).toBe('Unknown')
    expect(userCreatedLabel(row({ created_at: 'not a date' }))).toBe('Unknown')
  })

  it('counts only the administrators who can still sign in', () => {
    const inactiveAdmin = row({ id: 3, role: 'admin', is_active: false })
    expect(activeAdminCountOf([ADMIN, BREWER, inactiveAdmin])).toBe(1)
    expect(activeAdminCountOf([ADMIN, row({ id: 4, role: 'admin' })])).toBe(2)
  })

  it('explains the single administrator, and says nothing otherwise', () => {
    expect(lastAdminNoteFor(1)).toContain('There is one administrator')
    expect(lastAdminNoteFor(2)).toBeNull()
    expect(lastAdminNoteFor(0)).toBeNull()
  })

  it('names the reason a row is guarded', () => {
    expect(userGuardNote(ADMIN, [ADMIN, BREWER], 1)).toBe(LAST_ADMIN_REASON)
    const second = row({ id: 4, role: 'admin' })
    expect(userGuardNote(ADMIN, [ADMIN, second], 1)).toBe(SELF_DELETE_REASON)
    expect(userGuardNote(BREWER, [ADMIN, BREWER], 1)).toBeNull()
    expect(userGuardNote(BREWER, [ADMIN, BREWER], undefined)).toBeNull()
  })

  it('describes each role, and nothing for an unknown one', () => {
    expect(roleDescriptionOf('viewer')).toContain('Read-only')
    expect(roleDescriptionOf('admin')).toContain('managing accounts')
    expect(roleDescriptionOf('nobody')).toBe('')
  })
})
