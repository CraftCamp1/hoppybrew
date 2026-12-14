<template>
  <!-- Phone: one card per account. A seven-column table at 390px is a
       horizontal scroll nobody reads (#303). -->
  <div class="space-y-3 sm:hidden">
    <Card
      v-for="row in users"
      :key="row.id"
      :data-testid="`user-card-${row.id}`"
    >
      <CardContent class="pt-6 space-y-3">
        <div class="flex items-start justify-between gap-3">
          <div>
            <p class="font-medium">{{ row.full_name }}</p>
            <p class="text-sm text-muted-foreground">
              {{ row.username }}
            </p>
          </div>
          <div class="flex flex-col items-end gap-1">
            <Badge :variant="row.role === 'admin' ? 'default' : 'secondary'">
              {{ roleLabel(row.role) }}
            </Badge>
            <Badge v-if="!row.is_active" variant="destructive">
              Deactivated
            </Badge>
          </div>
        </div>
        <dl class="text-sm space-y-1">
          <div class="flex justify-between gap-3">
            <dt class="text-muted-foreground">Email</dt>
            <dd class="truncate">{{ row.email }}</dd>
          </div>
          <div class="flex justify-between gap-3">
            <dt class="text-muted-foreground">Created</dt>
            <dd>{{ createdLabel(row) }}</dd>
          </div>
        </dl>
        <p v-if="guardNote(row)" class="text-sm text-amber-700">
          {{ guardNote(row) }}
        </p>
        <div class="grid grid-cols-2 gap-2 pt-1">
          <Button variant="outline" class="h-11" @click="openEdit(row)">
            Edit
          </Button>
          <Button variant="outline" class="h-11" @click="openReset(row)">
            Reset password
          </Button>
          <Button
            variant="outline"
            class="h-11"
            :disabled="!canToggle(row)"
            @click="toggleActive(row)"
          >
            {{ activationLabel(row) }}
          </Button>
          <!-- Outline, not a filled red button, and the same on the
               desktop row: Deactivate is the action an admin normally
               wants, and a scarlet Delete next to it was the loudest
               thing on the card. The destructive styling belongs on the
               confirmation, where it is what the button will do. -->
          <!-- #444: hand this user everything that has no owner. The
               install's pre-ownership recipes and batches need somebody
               to belong to, and which user that is has to be a choice
               made here rather than a name written into a migration. -->
          <Button variant="outline" class="h-11" @click="openAdopt(row)">
            Assign unowned data
          </Button>
          <Button
            variant="outline"
            class="h-11 text-destructive hover:text-destructive"
            :disabled="!canRemove(row)"
            @click="openDelete(row)"
          >
            Delete
          </Button>
        </div>
      </CardContent>
    </Card>
  </div>
</template>

<script setup lang="ts">
/**
 * The accounts on a phone, one card each (#303). The desktop table is
 * `UsersTable`; both send the same row events up to the page.
 */
import { roleLabel } from '@/composables/useCurrentUser'
import {
  activationLabel,
  canChangeRoleOrStatus,
  canDelete,
  type ManagedUser,
} from '@/composables/useUsers'
import { userCreatedLabel, userGuardNote } from '@/composables/userAdmin'

const props = defineProps<{
  users: ManagedUser[]
  /** Who this browser is signed in as. */
  currentUserId?: number | null
}>()

const emit = defineEmits<{
  edit: [row: ManagedUser]
  reset: [row: ManagedUser]
  toggle: [row: ManagedUser]
  adopt: [row: ManagedUser]
  delete: [row: ManagedUser]
}>()

const createdLabel = userCreatedLabel
const canToggle = (row: ManagedUser) => canChangeRoleOrStatus(row, props.users)
const canRemove = (row: ManagedUser) =>
  canDelete(row, props.users, props.currentUserId)
const guardNote = (row: ManagedUser) =>
  userGuardNote(row, props.users, props.currentUserId)

const openEdit = (row: ManagedUser) => emit('edit', row)
const openReset = (row: ManagedUser) => emit('reset', row)
const toggleActive = (row: ManagedUser) => emit('toggle', row)
const openAdopt = (row: ManagedUser) => emit('adopt', row)
const openDelete = (row: ManagedUser) => emit('delete', row)
</script>
