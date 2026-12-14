<template>
  <div class="w-full py-6 space-y-6">
    <header class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 class="text-2xl font-semibold sm:text-3xl">Users</h1>
        <p class="text-muted-foreground mt-1">
          Who can sign in to HoppyBrew, and what they are allowed to do.
        </p>
      </div>
      <Button v-if="isAdmin" class="h-11 sm:h-10" @click="openCreate">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        New user
      </Button>
    </header>

    <UsersAdminsOnlyCard
      v-if="identityKnown && !isAdmin"
      :user="user"
      @account="goToAccount"
    />

    <template v-else-if="isAdmin">
      <div v-if="loading" class="flex justify-center py-12">
        <Icon name="lucide:loader-circle" class="h-8 w-8 animate-spin text-primary" />
      </div>

      <Alert v-else-if="error" variant="destructive">
        <Icon name="lucide:circle-alert" class="h-4 w-4" />
        <AlertTitle>Could not load the accounts</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>

      <template v-else>
        <!-- A refused Deactivate/Reactivate (#568): said above the list,
             which stays, rather than in place of it. -->
        <Alert v-if="actionError" variant="destructive" data-testid="user-action-error">
          <Icon name="lucide:circle-alert" class="h-4 w-4" />
          <AlertTitle>Not changed</AlertTitle>
          <AlertDescription>{{ actionError }}</AlertDescription>
        </Alert>
        <UserCardList
          :users="users"
          :current-user-id="currentUserId"
          @edit="openEdit"
          @reset="openReset"
          @toggle="toggleActive"
          @adopt="openAdopt"
          @delete="openDelete"
        />
        <UsersTable
          :users="users"
          :current-user-id="currentUserId"
          @edit="openEdit"
          @reset="openReset"
          @toggle="toggleActive"
          @adopt="openAdopt"
          @delete="openDelete"
        />
      </template>
    </template>

    <UserFormDialog
      :form-open="formOpen"
      :editing="editing"
      :form="form"
      :role-locked="roleLocked"
      :role-description="roleDescription"
      :form-error="formError"
      :saving="saving"
      @close="closeForm"
      @save="save"
    />

    <UserResetPasswordDialog
      :resetting="resetting"
      :reset-form="resetForm"
      :reset-error="resetError"
      :saving="saving"
      @close="closeReset"
      @submit="submitReset"
    />

    <UserDeleteDialog
      :deleting="deleting"
      :delete-error="deleteError"
      :saving="saving"
      @close="closeDelete"
      @confirm="confirmDelete"
    />

    <UserAdoptDialog
      :adopting="adopting"
      :adopt-result="adoptResult"
      :adopt-error="adoptError"
      :saving="saving"
      @close="closeAdopt"
      @confirm="confirmAdopt"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The admin Users page (GitHub #436).
 *
 * Admin-only, and that is said three times over on purpose:
 *
 * 1. the sidebar link is only rendered for an admin;
 * 2. this page shows "Admins only" to anyone else and fires no request;
 * 3. the API answers 403 to `GET /users/` whatever the browser believes.
 *
 * Only (3) is a permission; the first two are courtesy, so that a brewer who
 * types the URL reads a sentence rather than an empty table.
 *
 * Deactivate, not delete, is the normal way to end someone's access: it is
 * reversible and it keeps the row that T15's recipe/batch ownership will point
 * at. Delete stays available for an account created by mistake.
 *
 * The state lives here, through the composables below, so it survives a
 * dialog closing; the list and the dialogs only lay it out and send events.
 */
import { ref, computed, onMounted } from 'vue'
import UsersAdminsOnlyCard from '@/components/users/UsersAdminsOnlyCard.vue'
import UserCardList from '@/components/users/UserCardList.vue'
import UsersTable from '@/components/users/UsersTable.vue'
import UserFormDialog from '@/components/users/UserFormDialog.vue'
import UserResetPasswordDialog from '@/components/users/UserResetPasswordDialog.vue'
import UserDeleteDialog from '@/components/users/UserDeleteDialog.vue'
import UserAdoptDialog from '@/components/users/UserAdoptDialog.vue'
import { useUserList } from '@/composables/useUserList'
import { useUserForm } from '@/composables/useUserForm'
import {
  useUserAdopt,
  useUserDelete,
  useUserPasswordReset,
} from '@/composables/useUserRowDialogs'

const { user, isAdmin, loaded: identityKnown, load: loadIdentity, refresh: refreshIdentity } =
  useCurrentUser()
const currentUserId = computed(() => user.value?.id)

// One request in flight from any of the dialogs at a time.
const saving = ref(false)

const {
  users,
  loading,
  error,
  actionError,
  canToggle,
  canRemove,
  guardNote,
  fetchUsers,
  toggleActive,
} = useUserList(currentUserId)

const {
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
} = useUserForm({ users, currentUserId, saving, fetchUsers, refreshIdentity })

const { resetting, resetError, resetForm, openReset, closeReset, submitReset } =
  useUserPasswordReset(saving)

const { deleting, deleteError, openDelete, closeDelete, confirmDelete } =
  useUserDelete({ saving, canRemove, fetchUsers })

// Assign unowned recipes and batches to one user (#444).
const { adopting, adoptError, adoptResult, openAdopt, closeAdopt, confirmAdopt } =
  useUserAdopt(saving)

const goToAccount = () => navigateTo('/account')

onMounted(async () => {
  await loadIdentity()
  if (isAdmin.value) await fetchUsers()
  else loading.value = false
})
</script>
