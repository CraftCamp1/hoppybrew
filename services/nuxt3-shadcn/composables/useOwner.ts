/**
 * Who a recipe or a batch belongs to (#444).
 *
 * Before this, nothing in the schema referenced `user.id`: the install had
 * accounts and it had brewing data, and no column connected them.
 *
 * **Why the API sends a name and not just an id.** #436 made `GET /users/`
 * admin-only, so a brewer looking at somebody else's recipe has no way to turn
 * an `owner_id` into a person. The backend therefore embeds `owner` on the
 * recipe and batch payloads, and this module never tries to resolve an id
 * itself -- for a non-admin that request would 403, and the page would show a
 * number where a name belongs.
 *
 * Reassignment is admin-only on the server (`require_admin`). The guards here
 * only decide what to *render*; every call is checked again by the API.
 */

import type { Ref } from 'vue'
import type { OwnerRef } from '~/types/owner'
import type { Recipe } from '~/types/recipe'
import { tx } from '@/lib/translate'

/** What the pages print when a row has no owner. */
export const UNASSIGNED_OWNER_LABEL = tx('Unassigned')

/**
 * The owner's name for display, or "Unassigned".
 *
 * Never an id and never a bare blank: a missing owner is a real state -- every
 * row that predates #444 has one until an admin adopts them -- and it has to
 * read as a sentence rather than as an empty cell that looks like a bug. The
 * house rule that a missing value is never shown as `0` is the same rule.
 *
 * `full_name` is computed by the server (both names, one of them, or the
 * username), so it is never empty; the fallback to `username` here is for a
 * payload from an older backend rather than for a user with no name.
 */
export const ownerLabel = (owner?: OwnerRef | null): string => {
  if (!owner) return UNASSIGNED_OWNER_LABEL
  return owner.full_name || owner.username || UNASSIGNED_OWNER_LABEL
}

export const useOwner = () => {
  const api = useApi()

  /**
   * Unwrap `useApi`'s `{ data, loading, error }` envelope, raising the error.
   *
   * Every method on `useApi` answers that envelope rather than the body, and
   * it never throws -- a failed call comes back with `error.value` set and
   * `data.value` null. The three calls here are all driven from a dialog or a
   * small inline control that wants to show the server's own sentence and
   * stop, so a rejected promise is the shape their `try/catch` needs.
   */
  const unwrap = async <T>(call: Promise<{ data: Ref<T | null>; error: Ref<string | null> }>) => {
    const { data, error } = await call
    if (error.value) throw new Error(error.value)
    return data.value
  }

  /** Reassign a recipe's owner. `null` un-owns it. Admin only. */
  const setRecipeOwner = async (recipeId: number | string, ownerId: number | null) =>
    unwrap(api.patch<Recipe>(`/recipes/${recipeId}/owner`, { owner_id: ownerId }))

  /**
   * Reassign a batch's owner. `null` un-owns it. Admin only.
   *
   * The server moves the batch's `is_batch` recipe snapshot with it; there is
   * no second call to make from here.
   */
  const setBatchOwner = async (batchId: number | string, ownerId: number | null) =>
    unwrap(api.patch(`/batches/${batchId}/owner`, { owner_id: ownerId }))

  /**
   * Give every unowned recipe and batch to one user, and report the counts.
   *
   * This is how an install that predates #444 says who its existing data
   * belongs to. Safe to repeat: the server matches only `owner_id IS NULL`, so
   * a second run assigns nothing.
   */
  const adoptUnowned = async (
    userId: number,
  ): Promise<{ recipes: number; batches: number } | null> =>
    unwrap(
      api.post<{ recipes: number; batches: number }>(
        `/users/${userId}/adopt-unowned`,
        {},
        { toastOnError: false },
      ),
    )

  return { setRecipeOwner, setBatchOwner, adoptUnowned }
}
