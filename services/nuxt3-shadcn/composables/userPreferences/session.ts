/**
 * The preferences the app shares, and whose they are: loading them for the
 * signed-in account, saving a change, and dropping them on sign-out (#660).
 * Moved out of `useUserPreferences.ts` (#66), which still exports every
 * name it did.
 */
import type { Ref } from 'vue'
import type { ToastApi } from '@/composables/useToast'
import type { CurrentUser } from '@/composables/useCurrentUser'
import { DEFAULT_PREFERENCES, type UserPreferences } from './options'
import {
  LEGACY_OWN_CHOICES_KEY,
  LEGACY_STORAGE_KEY,
  STORAGE_KEY,
  accountOf,
  cachedPreferencesFor,
  fetchInstallPreferences,
  keepsPreferencesLocal,
  mergedPreferences,
  ownChoicesFor,
  persistPreferences,
  writeAccountCopy,
  type PersistResult,
  type PreferencesAccount,
} from './storage'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Whose preferences the shared state holds (#660)
// ---------------------------------------------------------------------------

/** The shared state the functions below read and write. */
export interface PreferencesState {
  preferences: Ref<UserPreferences>
  /** The install's preferences as the server last confirmed them. */
  install: Ref<Partial<UserPreferences>>
}

// The account the state was loaded for, `undefined` until it is: shared by
// every useUserPreferences() call, like the state itself. It replaces a
// once-per-page-load flag that signing out never cleared, so the next person
// to sign in kept the last one's preferences (#660).
let syncedFor: PreferencesAccount | undefined
// Bumped by every reset and load, and by every save, so an answer that
// arrives after the account changed, or after a newer save, is not applied.
let syncRun = 0
let saveRun = 0

/** The account the shared state was loaded for, `undefined` until it is. */
export const preferencesLoadedFor = (): PreferencesAccount | undefined => syncedFor

/** Drop the loaded preferences: on sign-out, and before loading someone else's. */
export const resetPreferencesState = (state: PreferencesState): void => {
  syncedFor = undefined
  syncRun++
  saveRun++
  state.preferences.value = { ...DEFAULT_PREFERENCES }
  state.install.value = {}
}

/**
 * Load `current`'s preferences: this browser's copy of theirs at once, then
 * the install's from the server. Does nothing if they are already loaded;
 * someone else's are dropped first.
 */
export const syncPreferences = async (
  state: PreferencesState,
  current: Pick<CurrentUser, 'id' | 'role'> | null,
  url: string
): Promise<void> => {
  const account = accountOf(current)
  if (syncedFor === account) return
  if (syncedFor !== undefined) resetPreferencesState(state)
  syncedFor = account
  const run = ++syncRun
  // The copies kept before #660 say nobody's name: never seed anyone from them.
  try {
    localStorage.removeItem(LEGACY_STORAGE_KEY)
    localStorage.removeItem(LEGACY_OWN_CHOICES_KEY)
  } catch { /* storage unavailable */ }
  const local = cachedPreferencesFor(account)
  const own = keepsPreferencesLocal(current) ? ownChoicesFor(account) : {}
  state.preferences.value = mergedPreferences(local, {}, own)
  try {
    const server = (await fetchInstallPreferences(url)) || {}
    if (run !== syncRun) return
    state.install.value = server
    state.preferences.value = mergedPreferences(local, server, own)
    writeAccountCopy(STORAGE_KEY, account, state.preferences.value)
  } catch (e) {
    // Offline or backend unavailable — keep this account's local copy.
    console.warn('Could not sync preferences from server; using local copy.', e)
  }
}

/**
 * Keep `snapshot` for `current`. A writer's refused or failed save puts the
 * screen back on what the server has (the next page load would show the
 * same) and says so; a viewer's never leaves the browser. Nothing is kept
 * or sent unless the state was loaded for `current`, so units loaded for
 * someone else can never be saved as theirs.
 */
export const savePreferencesFor = async (
  state: PreferencesState,
  snapshot: UserPreferences,
  current: Pick<CurrentUser, 'id' | 'role'> | null,
  { url, toast }: { url: string; toast: Pick<ToastApi, 'error'> }
): Promise<PersistResult | null> => {
  const account = accountOf(current)
  if (syncedFor !== account) {
    console.warn('Preferences not saved: they were not loaded for this account.')
    return null
  }
  const run = ++saveRun
  const result = await persistPreferences(snapshot, {
    url,
    localOnly: keepsPreferencesLocal(current),
    install: state.install.value,
    account,
  })
  // A newer save, a sign-out or another account has taken over the screen.
  const latest = run === saveRun && syncedFor === account
  if (result.where === 'server' && latest) {
    state.install.value = snapshot
  }
  if (result.where === 'failed') {
    if (latest) {
      state.preferences.value = mergedPreferences(
        cachedPreferencesFor(account),
        state.install.value
      )
    }
    toast.error(tx('{0} The saved units are shown again.', [result.message]), {
      title: tx('Preferences not saved'),
    })
  }
  return result
}

/**
 * Who is signed in changed (`useCurrentUser`): a sign-out (identity cleared)
 * drops the loaded preferences, and a different account gets its own.
 */
export const onIdentityChange = (
  state: PreferencesState,
  user: Pick<CurrentUser, 'id'> | null,
  loaded: boolean,
  reload: () => void
): void => {
  if (!loaded) {
    if (user === null && syncedFor !== undefined) resetPreferencesState(state)
    return
  }
  if (accountOf(user) !== syncedFor) reload()
}
