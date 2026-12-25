/**
 * The three per-row dialogs on the admin Users page: reset a password, delete
 * an account, and assign unowned recipes and batches (#444).
 *
 * Each one holds the row it is open for (null when closed) and the sentence
 * the API refused it with. `saving` is the page's, shared with the account
 * form, so only one request is ever in flight from the page.
 */
import { ref, type Ref } from 'vue'
import { resetPasswordProblem, useUsers, type ManagedUser } from '@/composables/useUsers'
import { useOwner } from '@/composables/useOwner'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

/** Reset someone else's password. No current password: an admin does not have it. */
export const useUserPasswordReset = (saving: Ref<boolean>) => {
  const { resetPassword } = useUsers()

  const resetting = ref<ManagedUser | null>(null)
  const resetError = ref<string | null>(null)
  const resetForm = ref({ password: '', confirm: '' })

  const openReset = (row: ManagedUser) => {
    resetting.value = row
    resetForm.value = { password: '', confirm: '' }
    resetError.value = null
  }

  const closeReset = (open: boolean) => {
    if (open) return
    resetting.value = null
    resetError.value = null
  }

  const submitReset = async () => {
    if (!resetting.value) return
    resetError.value = null
    const problem = resetPasswordProblem(resetForm.value)
    if (problem) {
      resetError.value = problem
      return
    }
    saving.value = true
    const { error: failure } = await resetPassword(
      resetting.value.id,
      resetForm.value.password
    )
    saving.value = false
    if (failure.value) {
      resetError.value = failure.value
      return
    }
    closeReset(false)
  }

  return { resetting, resetError, resetForm, openReset, closeReset, submitReset }
}

/** Delete an account, after asking. Refused rows never open the dialog. */
export const useUserDelete = (deps: {
  saving: Ref<boolean>
  canRemove: (row: ManagedUser) => boolean
  fetchUsers: () => Promise<void>
}) => {
  const { saving, canRemove, fetchUsers } = deps
  const { deleteUser } = useUsers()

  const deleting = ref<ManagedUser | null>(null)
  const deleteError = ref<string | null>(null)

  const openDelete = (row: ManagedUser) => {
    if (!canRemove(row)) return
    deleting.value = row
    deleteError.value = null
  }

  const closeDelete = (open: boolean) => {
    if (open) return
    deleting.value = null
    deleteError.value = null
  }

  const confirmDelete = async () => {
    if (!deleting.value) return
    deleteError.value = null
    saving.value = true
    const { error: failure } = await deleteUser(deleting.value.id)
    saving.value = false
    if (failure.value) {
      deleteError.value = failure.value
      return
    }
    closeDelete(false)
    await fetchUsers()
  }

  return { deleting, deleteError, openDelete, closeDelete, confirmDelete }
}

// No guard on who it can be run for: an admin assigning the install's legacy
// recipes to the person who brewed them is the whole point, and that person
// is normally a brewer rather than an admin.

/** Assign every unowned recipe and batch to one user (#444). */
export const useUserAdopt = (saving: Ref<boolean>) => {
  const { adoptUnowned } = useOwner()

  const adopting = ref<ManagedUser | null>(null)
  const adoptError = ref<string | null>(null)
  const adoptResult = ref<{ recipes: number; batches: number } | null>(null)

  const openAdopt = (row: ManagedUser) => {
    adopting.value = row
    adoptError.value = null
    adoptResult.value = null
  }

  const closeAdopt = (open: boolean) => {
    if (open) return
    adopting.value = null
    adoptError.value = null
    adoptResult.value = null
  }

  const confirmAdopt = async () => {
    if (!adopting.value) return
    adoptError.value = null
    saving.value = true
    try {
      adoptResult.value = await adoptUnowned(adopting.value.id)
    } catch (e) {
      adoptError.value = errorMessage(e, tx('Could not assign the unowned data.'))
    } finally {
      saving.value = false
    }
  }

  return { adopting, adoptError, adoptResult, openAdopt, closeAdopt, confirmAdopt }
}
