/**
 * The dashboard's first-run "Getting started" card (2.1.0).
 *
 * Shown to a brewer or an admin while the install is new: no batch yet and
 * fewer than `NEW_INSTALL_MAX_RECIPES` recipes. Starting the first batch is
 * the card's last step, so the card goes away by itself when it is done; an
 * import from Brewfather (recipes and batches) ends it at once. Hiding it is
 * remembered in this browser, per account: preferences are the install's,
 * not each user's (`useUserPreferences`), so there is nowhere per user on the
 * server to keep it.
 */

/** A new install has no batches and fewer recipes than this. */
export const NEW_INSTALL_MAX_RECIPES = 5

export const GETTING_STARTED_DISMISSED_KEY = 'hoppybrew_getting_started_dismissed'

export interface InstallCounts {
  recipes: number
  batches: number
}

/** Is this install new enough to need the Getting started card? */
export function isNewInstall(counts?: InstallCounts | null): boolean {
  if (!counts) return false
  return counts.batches === 0 && counts.recipes < NEW_INSTALL_MAX_RECIPES
}

/** The storage key for one account; `local` with sign-in off. */
export function gettingStartedKey(account: string | number | null | undefined): string {
  return `${GETTING_STARTED_DISMISSED_KEY}:${account ?? 'local'}`
}

export function isGettingStartedDismissed(account: string | number | null | undefined): boolean {
  try {
    return typeof localStorage !== 'undefined' && localStorage.getItem(gettingStartedKey(account)) === '1'
  } catch {
    return false
  }
}

export function dismissGettingStarted(account: string | number | null | undefined): void {
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(gettingStartedKey(account), '1')
  } catch {
    // Private mode or a full store: the card is hidden for this visit only.
  }
}
