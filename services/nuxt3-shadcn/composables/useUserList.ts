/**
 * The account list on the admin Users page: loading it, the per-row guards,
 * and Deactivate/Reactivate (GitHub #436).
 *
 * `currentUserId` is who this browser is signed in as; the guards refuse the
 * last administrator and your own account before the API has to.
 */
import { ref, type Ref } from 'vue'
import {
  canChangeRoleOrStatus,
  canDelete,
  useUsers,
  type ManagedUser,
} from '@/composables/useUsers'
import { userGuardNote } from '@/composables/userAdmin'
import { tx } from '@/lib/translate'

export const useUserList = (currentUserId: Ref<number | null | undefined>) => {
  const { listUsers, setActive } = useUsers()

  const users = ref<ManagedUser[]>([])
  const loading = ref(true)
  /** The list itself could not be read: the page shows this instead of it. */
  const error = ref<string | null>(null)
  /**
   * A Deactivate/Reactivate the API refused (#568). Separate from `error`
   * because the list is still good: putting a refused toggle into `error`
   * replaced every account with "Could not load the accounts".
   */
  const actionError = ref<string | null>(null)

  const canToggle = (row: ManagedUser) => canChangeRoleOrStatus(row, users.value)
  const canRemove = (row: ManagedUser) =>
    canDelete(row, users.value, currentUserId.value)

  /** Why a row's buttons are greyed out, in a sentence. */
  const guardNote = (row: ManagedUser): string | null =>
    userGuardNote(row, users.value, currentUserId.value)

  const fetchUsers = async () => {
    loading.value = true
    error.value = null
    // Re-read after something else succeeded: an older refusal is history.
    actionError.value = null
    const { data, error: failure } = await listUsers()
    if (failure.value) error.value = failure.value
    users.value = data.value ?? []
    loading.value = false
  }

  const toggleActive = async (row: ManagedUser) => {
    if (!canToggle(row)) return
    actionError.value = null
    const { error: failure } = await setActive(row.id, !row.is_active)
    if (failure.value) {
      actionError.value = row.is_active
        ? tx('{0} was not deactivated: {1}', [row.username, failure.value])
        : tx('{0} was not reactivated: {1}', [row.username, failure.value])
      return
    }
    await fetchUsers()
  }

  return {
    users,
    loading,
    error,
    actionError,
    canToggle,
    canRemove,
    guardNote,
    fetchUsers,
    toggleActive,
  }
}
