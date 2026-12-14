<template>
  <!-- Create / edit. Full screen on a phone, a dialog from sm up (#303). -->
  <AlertDialog :open="formOpen" @update:open="closeForm">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>
          {{ editing ? `Edit ${editing.username}` : 'New user' }}
        </AlertDialogTitle>
        <AlertDialogDescription>
          {{
            editing
              ? 'Change the name, email address or role of this account.'
              : 'Create an account someone else can sign in with.'
          }}
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-4 py-4">
        <div class="space-y-2">
          <Label for="user-username">Username</Label>
          <Input
            id="user-username"
            v-model="form.username"
            class="h-11"
            autocomplete="off"
            placeholder="e.g. brewer"
          />
          <p v-if="editing" class="text-xs text-muted-foreground">
            Renaming an account signs that person out: the sign-in token is
            issued for the username.
          </p>
        </div>

        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div class="space-y-2">
            <Label for="user-first-name">First name</Label>
            <Input id="user-first-name" v-model="form.first_name" class="h-11" />
          </div>
          <div class="space-y-2">
            <Label for="user-last-name">Last name</Label>
            <Input id="user-last-name" v-model="form.last_name" class="h-11" />
          </div>
        </div>

        <div class="space-y-2">
          <Label for="user-email">Email</Label>
          <Input
            id="user-email"
            v-model="form.email"
            type="email"
            class="h-11"
            autocomplete="off"
            placeholder="name@example.com"
          />
        </div>

        <div class="space-y-2">
          <Label for="user-role">Role</Label>
          <Select v-model="form.role" :disabled="roleLocked">
            <SelectTrigger id="user-role" class="h-11">
              <SelectValue placeholder="Choose a role" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem
                v-for="option in ROLE_OPTIONS"
                :key="option.value"
                :value="option.value"
              >
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">
            {{ roleDescription }}
          </p>
          <p v-if="roleLocked" class="text-sm text-amber-700">
            {{ LAST_ADMIN_REASON }}
          </p>
        </div>

        <div v-if="!editing" class="space-y-2">
          <Label for="user-password">Initial password</Label>
          <Input
            id="user-password"
            v-model="form.password"
            type="password"
            class="h-11"
            autocomplete="new-password"
          />
          <p class="text-xs text-muted-foreground">
            At least {{ MIN_PASSWORD_LENGTH }} characters. Tell it to the
            person; they can change it on their own account page.
          </p>
        </div>

        <Alert v-if="formError" variant="destructive">
          <Icon name="lucide:circle-alert" class="h-4 w-4" />
          <AlertTitle>Not saved</AlertTitle>
          <AlertDescription>{{ formError }}</AlertDescription>
        </Alert>
      </div>

      <AlertDialogFooter>
        <AlertDialogCancel class="h-11 sm:h-10" @click="closeForm(false)">
          Cancel
        </AlertDialogCancel>
        <Button class="h-11 sm:h-10" :disabled="saving" @click="save">
          {{ saving ? 'Saving...' : editing ? 'Save changes' : 'Create user' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * New user / Edit account on the admin Users page (#436).
 *
 * The form object is the page's (`useUserForm().form`) and the inputs write
 * straight into it; closing and saving go up as events.
 */
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { ROLE_OPTIONS } from '@/composables/useCurrentUser'
import {
  LAST_ADMIN_REASON,
  MIN_PASSWORD_LENGTH,
  type ManagedUser,
} from '@/composables/useUsers'
import type { UserForm } from '@/composables/userAdmin'

defineProps<{
  formOpen: boolean
  /** The account being edited, or null for a new one. */
  editing: ManagedUser | null
  form: UserForm
  /** The role select is locked on the last administrator. */
  roleLocked: boolean
  roleDescription: string
  formError: string | null
  saving: boolean
}>()

const emit = defineEmits<{
  /** The dialog's open state changed; only `false` closes it. */
  close: [open: boolean]
  save: []
}>()

const closeForm = (open: boolean) => emit('close', open)
const save = () => emit('save')
</script>
