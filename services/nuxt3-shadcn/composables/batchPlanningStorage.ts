/**
 * The localStorage key under which batch planning keeps a per-batch choice
 * (mash, fermentation and water profile, yeast calculator) as a fallback for
 * the DB-backed field.
 *
 * Shared by `BatchPlanningPhase.vue` and the planning cards split out of it
 * (#66), so that every piece writes and reads the same keys as before:
 * `hoppybrew.batch.<id>.<suffix>`, with `unknown` for a batch with no id.
 */
export function planningStorageKey(
  batchId: string | number | null | undefined,
  suffix: string
): string {
  const id = batchId != null ? String(batchId) : 'unknown'
  return `hoppybrew.batch.${id}.${suffix}`
}
