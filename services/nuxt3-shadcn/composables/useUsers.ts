/**
 * Account management for the admin Users page (GitHub #436).
 *
 * The endpoints already existed and had no caller; what is here is the request
 * shapes plus the rules the page needs in order to say "no" *before* the API
 * does. Those rules are duplicated deliberately: the backend is the one that
 * enforces them, and a UI that only finds out from a 409 makes the admin
 * discover the lockout guard by tripping over it. So the same two questions --
 * "is this the last administrator?" and "is this me?" -- are asked here, in
 * pure functions over the list the page already holds, and the API answers them
 * again for anyone who gets past the screen.
 */
import type { CurrentUser, UserRoleName } from '@/composables/useCurrentUser'

/** A user row as `GET /users/` returns it. */
export type ManagedUser = CurrentUser

export interface NewUser {
  username: string
  email: string
  first_name?: string | null
  last_name?: string | null
  role: UserRoleName
  password: string
}

/** Every field is optional: only what the form changed is sent. */
export interface UserEdit {
  username?: string
  email?: string
  first_name?: string | null
  last_name?: string | null
  role?: UserRoleName
  is_active?: boolean
  password?: string
  /** Required by the API when changing *your own* password. */
  current_password?: string
}

/** The API's floor, mirrored so the form can say it before sending. */
export const MIN_PASSWORD_LENGTH = 8

/** Is this row the only administrator who could still sign in? */
export const isLastActiveAdmin = (
  user: Pick<ManagedUser, 'id' | 'role' | 'is_active'>,
  users: Pick<ManagedUser, 'id' | 'role' | 'is_active'>[]
): boolean => {
  if (user.role !== 'admin' || !user.is_active) return false
  return !users.some(
    (other) => other.id !== user.id && other.role === 'admin' && other.is_active
  )
}

/**
 * Why a row's destructive actions are refused, or `null` when they are not.
 *
 * Two different refusals, and they are not interchangeable - an admin who
 * cannot delete their own account while another admin exists needs to be told
 * something else than an admin who would be locking everyone out.
 */
export interface RowGuards {
  /** Set when demoting or deactivating this row would lock everyone out. */
  lastAdmin: string | null
  /** Set when this row is the caller's own account. */
  self: string | null
}

export const LAST_ADMIN_REASON =
  'This is the only active administrator, so HoppyBrew would be left with ' +
  'nobody who can sign in. Make another account an administrator first.'

export const SELF_DELETE_REASON =
  'This is the account you are signed in with. Another administrator has to ' +
  'delete it.'

export const rowGuards = (
  user: Pick<ManagedUser, 'id' | 'role' | 'is_active'>,
  users: Pick<ManagedUser, 'id' | 'role' | 'is_active'>[],
  currentUserId?: number | null
): RowGuards => ({
  lastAdmin: isLastActiveAdmin(user, users) ? LAST_ADMIN_REASON : null,
  self: user.id === currentUserId ? SELF_DELETE_REASON : null,
})

/** Can this row be demoted, or its active flag turned off? */
export const canChangeRoleOrStatus = (
  user: Pick<ManagedUser, 'id' | 'role' | 'is_active'>,
  users: Pick<ManagedUser, 'id' | 'role' | 'is_active'>[]
): boolean => !isLastActiveAdmin(user, users)

/** Can this row be deleted? Last admin, or your own account: no. */
export const canDelete = (
  user: Pick<ManagedUser, 'id' | 'role' | 'is_active'>,
  users: Pick<ManagedUser, 'id' | 'role' | 'is_active'>[],
  currentUserId?: number | null
): boolean =>
  !isLastActiveAdmin(user, users) && user.id !== currentUserId

/** The label of the activate/deactivate button for a row. */
export const activationLabel = (
  user: Pick<ManagedUser, 'is_active'>
): string => (user.is_active ? 'Deactivate' : 'Reactivate')

/**
 * What is wrong with a new-user form, or `null` when nothing is.
 *
 * Here rather than in the component so the "what does the form refuse"
 * question has one answer and a test can ask it without mounting anything.
 */
export const newUserProblem = (form: Partial<NewUser>): string | null => {
  if (!form.username?.trim()) return 'Enter a username.'
  if (!form.email?.trim()) return 'Enter an email address.'
  if (!form.email.includes('@')) return 'Enter a valid email address.'
  if (!form.password) return 'Enter an initial password.'
  if (form.password.length < MIN_PASSWORD_LENGTH) {
    return `The password needs at least ${MIN_PASSWORD_LENGTH} characters.`
  }
  if (!form.role) return 'Choose a role.'
  return null
}

/** The same, for the password form on My account. */
export const passwordChangeProblem = (form: {
  current_password?: string
  password?: string
  confirm?: string
}): string | null => {
  if (!form.current_password) return 'Enter your current password.'
  if (!form.password) return 'Enter a new password.'
  if (form.password.length < MIN_PASSWORD_LENGTH) {
    return `The new password needs at least ${MIN_PASSWORD_LENGTH} characters.`
  }
  if (form.password !== form.confirm) return 'The two new passwords differ.'
  if (form.password === form.current_password) {
    return 'The new password is the same as the current one.'
  }
  return null
}

/** The same, for an admin resetting someone else's password. */
export const resetPasswordProblem = (form: {
  password?: string
  confirm?: string
}): string | null => {
  if (!form.password) return 'Enter a new password.'
  if (form.password.length < MIN_PASSWORD_LENGTH) {
    return `The password needs at least ${MIN_PASSWORD_LENGTH} characters.`
  }
  if (form.password !== form.confirm) return 'The two passwords differ.'
  return null
}

export const useUsers = () => {
  const api = useApi()

  /** Every account. Admin only; a brewer gets 403. */
  const listUsers = async () => api.get<ManagedUser[]>('/users')

  /**
   * Create an account.
   *
   * `POST /auth/register` rather than a `/users` POST: self-registration was
   * closed in #217 and the endpoint became the admin's create. Its 400 for a
   * taken username or email is shown as-is.
   */
  const createUser = async (user: NewUser) =>
    api.post<ManagedUser, NewUser>('/auth/register', user, {
      toastOnError: false,
    })

  /** Change an account. The caller decides which fields it sends. */
  const updateUser = async (userId: number, changes: UserEdit) =>
    api.put<ManagedUser, UserEdit>(`/users/${userId}`, changes, {
      toastOnError: false,
    })

  /** Turn an account off (it can no longer sign in) or back on. */
  const setActive = async (userId: number, isActive: boolean) =>
    updateUser(userId, { is_active: isActive })

  /** Admin reset: no current password, because the admin does not have it. */
  const resetPassword = async (userId: number, password: string) =>
    updateUser(userId, { password })

  /** Your own password change, which needs the password you are signed in with. */
  const changeOwnPassword = async (
    userId: number,
    currentPassword: string,
    password: string
  ) => updateUser(userId, { current_password: currentPassword, password })

  /** Remove an account. Refused for the last admin and for your own. */
  const deleteUser = async (userId: number) =>
    api.delete<null>(`/users/${userId}`, { toastOnError: false })

  return {
    listUsers,
    createUser,
    updateUser,
    setActive,
    resetPassword,
    changeOwnPassword,
    deleteUser,
  }
}
