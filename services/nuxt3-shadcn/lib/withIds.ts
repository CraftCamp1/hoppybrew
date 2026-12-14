/**
 * The rows that have an id, typed as having one (#595).
 *
 * A Select offers rows by id. A row with no id was bound to `id ?? ''`, and
 * radix refuses an item whose value is `''` (it is how the Select clears).
 * A row not yet saved has nothing to pick it by, so it is left out.
 */
export function withIds<T extends { id?: number | null }>(rows: readonly T[]): Array<T & { id: number }> {
  return rows.filter((row): row is T & { id: number } => row.id != null)
}
