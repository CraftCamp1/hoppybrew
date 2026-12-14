/**
 * The draft that keeps a count across a reload, a locked phone or a closed tab.
 *
 * Internal to `composables/stockCount`, which re-exports what callers use.
 * This folder is not auto-imported by Nuxt (only the top level of
 * `composables/` is). Moved out of stockCount.ts unchanged (#66).
 */
import type { StockItem } from '~/composables/useInventoryLedger'
import type { StockCountEntries } from './rows'

// ---------------------------------------------------------------------------
// The draft
// ---------------------------------------------------------------------------

export const STOCK_COUNT_DRAFT_KEY = 'hoppybrew.stock-count.draft.v1'

export interface StockCountDraft {
  version: 1
  /** When the first row was counted. The count date defaults to this day. */
  startedAt: string
  updatedAt: string
  entries: StockCountEntries
  note?: string
}

type DraftStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

/** The entries worth keeping: a real item id and something typed. */
const cleanEntries = (entries: unknown): StockCountEntries => {
  const clean: StockCountEntries = {}
  if (!entries || typeof entries !== 'object' || Array.isArray(entries)) return clean
  for (const [key, value] of Object.entries(entries as Record<string, unknown>)) {
    if (!/^\d+$/.test(key)) continue
    if (typeof value !== 'string' || value.trim() === '') continue
    clean[key] = value.slice(0, 40)
  }
  return clean
}

const isoOr = (value: unknown, fallback: string): string =>
  typeof value === 'string' && !Number.isNaN(new Date(value).getTime()) ? value : fallback

/**
 * A draft out of its stored JSON, or `null` when there is nothing to resume.
 *
 * Never throws. localStorage is the one thing on this page the app does not
 * control: it can hold a draft from an older version, half a write, or
 * something another tab put there. Anything that is not a draft with at least
 * one entry is treated as no draft.
 */
export function parseStockCountDraft(
  json: string | null | undefined,
  now: Date = new Date()
): StockCountDraft | null {
  if (!json) return null
  let data: unknown
  try {
    data = JSON.parse(json)
  } catch {
    return null
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null
  const stored = data as Record<string, unknown>
  if (stored.version !== 1) return null
  const entries = cleanEntries(stored.entries)
  if (Object.keys(entries).length === 0) return null
  const fallback = now.toISOString()
  const draft: StockCountDraft = {
    version: 1,
    startedAt: isoOr(stored.startedAt, fallback),
    updatedAt: isoOr(stored.updatedAt, fallback),
    entries,
  }
  if (typeof stored.note === 'string' && stored.note.trim()) {
    draft.note = stored.note.slice(0, 500)
  }
  return draft
}

export function loadStockCountDraft(
  storage: DraftStorage | null | undefined,
  now: Date = new Date()
): StockCountDraft | null {
  if (!storage) return null
  try {
    return parseStockCountDraft(storage.getItem(STOCK_COUNT_DRAFT_KEY), now)
  } catch {
    // Storage switched off (private browsing on some phones) reads as no draft.
    return null
  }
}

/**
 * Keep the count as it is now. Returns whether it was stored.
 *
 * A count with nothing typed in it is not a draft: saving it removes the
 * stored one, so clearing the last box does not leave a "count in progress"
 * behind to be offered on the next visit.
 */
export function saveStockCountDraft(
  storage: DraftStorage | null | undefined,
  draft: { entries: StockCountEntries; startedAt?: string; note?: string },
  now: Date = new Date()
): boolean {
  if (!storage) return false
  const entries = cleanEntries(draft.entries)
  try {
    if (Object.keys(entries).length === 0) {
      storage.removeItem(STOCK_COUNT_DRAFT_KEY)
      return true
    }
    const stamp = now.toISOString()
    const stored: StockCountDraft = {
      version: 1,
      startedAt: isoOr(draft.startedAt, stamp),
      updatedAt: stamp,
      entries,
    }
    const note = (draft.note ?? '').trim()
    if (note) stored.note = note.slice(0, 500)
    storage.setItem(STOCK_COUNT_DRAFT_KEY, JSON.stringify(stored))
    return true
  } catch {
    // Full or switched off. The count goes on in memory; the page says so.
    return false
  }
}

export function clearStockCountDraft(storage: DraftStorage | null | undefined): void {
  try {
    storage?.removeItem(STOCK_COUNT_DRAFT_KEY)
  } catch {
    // Nothing to clear if it cannot be reached.
  }
}

/**
 * A draft's entries against the items that exist now.
 *
 * Between starting a count and coming back to it an item can have been
 * deleted or switched off. Its entry is dropped -- the endpoint would refuse
 * the whole count over it -- and the page says how many were.
 */
export function reconcileStockCountEntries(
  entries: StockCountEntries,
  items: Pick<StockItem, 'id'>[]
): { entries: StockCountEntries; dropped: number } {
  const known = new Set(items.map((item) => String(item.id)))
  const kept: StockCountEntries = {}
  let dropped = 0
  for (const [key, value] of Object.entries(cleanEntries(entries))) {
    if (known.has(key)) kept[key] = value
    else dropped += 1
  }
  return { entries: kept, dropped }
}
