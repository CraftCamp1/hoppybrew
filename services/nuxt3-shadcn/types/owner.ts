/**
 * The owner of a recipe or a batch, as the API sends it (#444).
 *
 * Mirrors the backend's `OwnerRef`. Three fields and no more: this is a label
 * on somebody else's recipe, so it carries no e-mail, no role and no activity
 * flag -- a viewer reading a recipe list should not learn the install's
 * roster in the process.
 */
export interface OwnerRef {
  id: number
  username: string
  /** Server-computed: both names, one of them, or the username. Never empty. */
  full_name: string
}

/** The owner fields every ownable payload carries. */
export interface Owned {
  owner_id?: number | null
  owner?: OwnerRef | null
}
