/**
 * Pure helpers behind the admin Users page (GitHub #436): the
 * create/edit form, what a save sends, and the sentences on each row.
 *
 * The guard rules themselves (last administrator, your own account) are in
 * `useUsers.ts`; these only put them into words for one row.
 */
import { ROLE_OPTIONS, type UserRoleName } from '@/composables/useCurrentUser'
import {
  LAST_ADMIN_REASON,
  SELF_DELETE_REASON,
  isLastActiveAdmin,
  type ManagedUser,
  type NewUser,
  type UserEdit,
} from '@/composables/useUsers'

/** The create/edit account form. */
export interface UserForm {
  username: string
  first_name: string
  last_name: string
  email: string
  role: UserRoleName
  /** Only used when creating; an edit never sends a password. */
  password: string
}

/** The New user form as it opens. */
export const emptyUserForm = (): UserForm => ({
  username: '',
  first_name: '',
  last_name: '',
  email: '',
  role: 'brewer',
  password: '',
})

/** The Edit form as it opens for `row`. */
export const userFormFor = (row: ManagedUser): UserForm => ({
  username: row.username,
  first_name: row.first_name || '',
  last_name: row.last_name || '',
  email: row.email,
  role: row.role,
  password: '',
})

/**
 * Only what changed.
 *
 * Not cosmetic: `role`, `is_active` and `username` are admin-only fields, so a
 * form that posts the whole row back would have My account's "save my name"
 * refused with a 403 about the role it never touched. The same habit here
 * keeps an edit of someone's email out of the last-admin guard.
 */
export const editedUserFields = (form: UserForm, row: ManagedUser): UserEdit => {
  const changes: UserEdit = {}
  if (form.username.trim() !== row.username) {
    changes.username = form.username.trim()
  }
  if (form.email.trim() !== row.email) {
    changes.email = form.email.trim()
  }
  if ((form.first_name || '') !== (row.first_name || '')) {
    changes.first_name = form.first_name || null
  }
  if ((form.last_name || '') !== (row.last_name || '')) {
    changes.last_name = form.last_name || null
  }
  if (form.role !== row.role) changes.role = form.role
  return changes
}

/** The body of `POST /auth/register` for a new account. */
export const newUserPayload = (form: UserForm): NewUser => ({
  username: form.username.trim(),
  email: form.email.trim(),
  first_name: form.first_name || null,
  last_name: form.last_name || null,
  role: form.role,
  password: form.password,
})

/** When the account was created, as a date; 'Unknown' rather than a blank. */
export const userCreatedLabel = (row: ManagedUser): string => {
  if (!row.created_at) return 'Unknown'
  const created = new Date(row.created_at)
  return Number.isNaN(created.getTime())
    ? 'Unknown'
    : created.toLocaleDateString()
}

/** How many administrators could still sign in. */
export const activeAdminCountOf = (users: ManagedUser[]): number =>
  users.filter((row) => row.role === 'admin' && row.is_active).length

/** The one-line explanation under the table, when there is only one admin. */
export const lastAdminNoteFor = (activeAdminCount: number): string | null =>
  activeAdminCount === 1
    ? 'There is one administrator. Its role and its account cannot be changed ' +
      'or removed until another account is made an administrator, so nobody ' +
      'can lock themselves out of HoppyBrew.'
    : null

/** Why a row's buttons are greyed out, in a sentence. */
export const userGuardNote = (
  row: ManagedUser,
  users: ManagedUser[],
  currentUserId?: number | null
): string | null => {
  if (isLastActiveAdmin(row, users)) return LAST_ADMIN_REASON
  if (row.id === currentUserId) return SELF_DELETE_REASON
  return null
}

/** The sentence under the role select. */
export const roleDescriptionOf = (role: string): string =>
  ROLE_OPTIONS.find((option) => option.value === role)?.description || ''
