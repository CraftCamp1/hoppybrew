/**
 * Two small notes about the Tasting Journal in localStorage: whose it is, for
 * opening it without a connection, and how much of it still waits, so the rest
 * of the app can tell without opening the database.
 */
const OWNER = 'hoppybrew-journal-owner'
const WAITING = 'hoppybrew-journal-waiting'

function read(key: string): number | null {
  try {
    const value = Number(localStorage.getItem(key) ?? NaN)
    return Number.isInteger(value) ? value : null
  } catch {
    return null
  }
}

function write(key: string, value: number | null) {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, String(value))
  } catch {
    // Switched off in this browser. The journal then needs a connection.
  }
}

/** The account that was last signed in on this phone. */
export const journalOwner = () => read(OWNER)
export const rememberJournalOwner = (id: number) => write(OWNER, id)
export const forgetJournalOwner = () => write(OWNER, null)

/** Entries of an account that are not, or not completely, on the server. */
export const waitingCount = (owner: number) => read(`${WAITING}-${owner}`) ?? 0
export const rememberWaiting = (owner: number, count: number) => write(`${WAITING}-${owner}`, count || null)
