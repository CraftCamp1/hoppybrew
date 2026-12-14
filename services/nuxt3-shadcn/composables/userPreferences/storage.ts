/**
 * Whose preferences these are, what the screen shows, and this browser's
 * copies, each marked with the account it belongs to (#660). Moved out of
 * `useUserPreferences.ts` (#66), which still exports every name it did.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'
import { isReadOnlyUser, type CurrentUser } from '@/composables/useCurrentUser'
import { DEFAULT_PREFERENCES, type UserPreferences } from './options'

// This browser's copy of what the signed-in account last saw, marked with
// that account (#660). New key names: the pre-#660 copies say nobody's name,
// and a tab still on the old build reads the old keys as bare preferences.
export const STORAGE_KEY = 'hoppybrew-preferences-cache'
// A viewer's own choices: only the ones that differ from the install's, so
// the install's other values still reach them (#568). Marked the same way.
const OWN_CHOICES_KEY = 'hoppybrew-preferences-own'
export const LEGACY_STORAGE_KEY = 'hoppybrew-user-preferences'
export const LEGACY_OWN_CHOICES_KEY = 'hoppybrew-user-preferences-own'

/**
 * Does this signed-in user keep their choices in the browser instead of
 * changing the install's? Yes for anyone who may not write (a viewer, or a
 * role this build does not know). No when nobody is known (`null`): with auth
 * off `/auth/me` has nobody to return, and the API takes the `PUT` then.
 */
export const keepsPreferencesLocal = (
  user: Pick<CurrentUser, 'role'> | null | undefined
): boolean => isReadOnlyUser(user)

/**
 * Whose preferences these are: the signed-in account's id, or `null` when
 * nobody is (auth off, or before sign-in).
 */
export type PreferencesAccount = number | null

export const accountOf = (
  user: Pick<CurrentUser, 'id'> | null | undefined
): PreferencesAccount => user?.id ?? null

/** The install's preferences, as `GET /settings` returns them. */
export const fetchInstallPreferences = (url: string) =>
  requestApiJson<Partial<UserPreferences>>(url, {
    headers: { Accept: 'application/json' },
  })

/** Replace the install's preferences (`PUT /settings`). A writer only. */
export const sendInstallPreferences = (url: string, preferences: UserPreferences) =>
  sendApiRequest(url, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(preferences),
  })

/**
 * What the screen shows: the defaults, then this browser's copy, then the
 * install's, then a viewer's own choices (none for a writer).
 */
export const mergedPreferences = (
  local: Partial<UserPreferences>,
  install: Partial<UserPreferences>,
  own: Partial<UserPreferences> = {}
): UserPreferences => ({ ...DEFAULT_PREFERENCES, ...local, ...install, ...own })

/** The keys where `preferences` differs from what the install says. */
export const ownChoicesFrom = (
  preferences: UserPreferences,
  install: Partial<UserPreferences>
): Partial<UserPreferences> => {
  const base: UserPreferences = { ...DEFAULT_PREFERENCES, ...install }
  return Object.fromEntries(
    Object.entries(preferences).filter(
      ([key, value]) => value !== base[key as keyof UserPreferences]
    )
  ) as Partial<UserPreferences>
}

// ---------------------------------------------------------------------------
// This browser's copies, each marked with the account it belongs to (#660)
// ---------------------------------------------------------------------------

interface AccountCopy {
  account: PreferencesAccount
  value: Partial<UserPreferences>
}

const readAccountCopy = (key: string): AccountCopy | null => {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(key) || 'null')
    if (!parsed || typeof parsed !== 'object') return null
    const { account, value } = parsed as { account?: unknown; value?: unknown }
    if (!value || typeof value !== 'object') return null
    const copy = value as Partial<UserPreferences>
    if (account === null) return { account: null, value: copy }
    if (typeof account === 'number') return { account, value: copy }
    return null
  } catch {
    return null
  }
}

export const writeAccountCopy = (
  key: string,
  account: PreferencesAccount,
  value: Partial<UserPreferences>
): void => {
  try {
    localStorage.setItem(key, JSON.stringify({ account, value }))
  } catch { /* ignore quota errors */ }
}

/**
 * This browser's copy of what `account` last saw, or nothing when the copy
 * is someone else's: a writer is never started from a viewer's units (or
 * another writer's), which their next change would then send to the server.
 */
export const cachedPreferencesFor = (
  account: PreferencesAccount
): Partial<UserPreferences> => {
  const copy = readAccountCopy(STORAGE_KEY)
  return copy && copy.account === account ? copy.value : {}
}

/** A viewer's own choices in this browser, or nothing if they are someone else's. */
export const ownChoicesFor = (
  account: PreferencesAccount
): Partial<UserPreferences> => {
  const copy = readAccountCopy(OWN_CHOICES_KEY)
  return copy && copy.account === account ? copy.value : {}
}

/** Whatever this browser saw last, whoever it was: the instant first paint. */
export const lastCachedPreferences = (): AccountCopy | null => readAccountCopy(STORAGE_KEY)

export type PersistResult =
  | { where: 'local' }
  | { where: 'server' }
  | { where: 'failed'; message: string }

/**
 * Keep a change: a viewer's in this browser only (as the choices that differ
 * from the install's), anyone else's on the server, and in this browser once
 * the server has it. Never rejects: a failed `PUT` resolves `failed` with the
 * reason, for the caller to show and undo.
 */
export const persistPreferences = async (
  preferences: UserPreferences,
  { url, localOnly, install, account }: {
    url: string
    localOnly: boolean
    install: Partial<UserPreferences>
    account: PreferencesAccount
  }
): Promise<PersistResult> => {
  if (localOnly) {
    writeAccountCopy(STORAGE_KEY, account, preferences)
    writeAccountCopy(OWN_CHOICES_KEY, account, ownChoicesFrom(preferences, install))
    return { where: 'local' }
  }
  try {
    await sendInstallPreferences(url, preferences)
  } catch (e) {
    console.warn('Could not persist preferences to server.', e)
    return { where: 'failed', message: e instanceof Error ? e.message : String(e) }
  }
  writeAccountCopy(STORAGE_KEY, account, preferences)
  return { where: 'server' }
}
