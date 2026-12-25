/**
 * The New user / Edit account form on the admin Users page (#436).
 *
 * An edit sends only the fields that changed (`editedUserFields`); a create is
 * checked by `newUserProblem` before anything is sent. Either way the list is
 * re-read afterwards rather than patched in the browser.
 */
import { computed, ref, type Ref } from 'vue'
import { isLastActiveAdmin, newUserProblem, useUsers, type ManagedUser } from '@/composables/useUsers'
import {
  editedUserFields,
  emptyUserForm,
  newUserPayload,
  roleDescriptionOf,
  userFormFor,
} from '@/composables/userAdmin'
import { tx } from '@/lib/translate'

export interface UserFormDeps {
  /** The list the page holds, for the last-administrator lock. */
  users: Ref<ManagedUser[]>
  /** Who this browser is signed in as. */
  currentUserId: Ref<number | null | undefined>
  /** Shared with the other dialogs: one request in flight at a time. */
  saving: Ref<boolean>
  fetchUsers: () => Promise<void>
  /** Re-read the signed-in identity (editing yourself renames the sidebar). */
  refreshIdentity: () => Promise<unknown>
}

export const useUserForm = (deps: UserFormDeps) => {
  const { users, currentUserId, saving, fetchUsers, refreshIdentity } = deps
  const { createUser, updateUser } = useUsers()

  const formOpen = ref(false)
  const editing = ref<ManagedUser | null>(null)
  const formError = ref<string | null>(null)
  const form = ref(emptyUserForm())

  /** The role select is locked when changing it would lock everyone out. */
  const roleLocked = computed(
    () => !!editing.value && isLastActiveAdmin(editing.value, users.value)
  )

  const roleDescription = computed(() => roleDescriptionOf(form.value.role))

  const openCreate = () => {
    editing.value = null
    form.value = emptyUserForm()
    formError.value = null
    formOpen.value = true
  }

  const openEdit = (row: ManagedUser) => {
    editing.value = row
    form.value = userFormFor(row)
    formError.value = null
    formOpen.value = true
  }

  const closeForm = (open: boolean) => {
    if (open) return
    formOpen.value = false
    editing.value = null
    formError.value = null
  }

  const save = async () => {
    formError.value = null
    if (editing.value) {
      const changes = editedUserFields(form.value, editing.value)
      if (!Object.keys(changes).length) {
        closeForm(false)
        return
      }
      saving.value = true
      const { data, error: failure } = await updateUser(editing.value.id, changes)
      saving.value = false
      if (failure.value || !data.value) {
        formError.value = failure.value || tx('The account was not saved.')
        return
      }
      // Editing yourself changes the name in the sidebar too.
      if (editing.value.id === currentUserId.value) await refreshIdentity()
      closeForm(false)
      await fetchUsers()
      return
    }

    const problem = newUserProblem(form.value)
    if (problem) {
      formError.value = problem
      return
    }
    saving.value = true
    const { data, error: failure } = await createUser(newUserPayload(form.value))
    saving.value = false
    if (failure.value || !data.value) {
      formError.value = failure.value || tx('The account was not created.')
      return
    }
    closeForm(false)
    await fetchUsers()
  }

  return {
    formOpen,
    editing,
    formError,
    form,
    roleLocked,
    roleDescription,
    openCreate,
    openEdit,
    closeForm,
    save,
  }
}
