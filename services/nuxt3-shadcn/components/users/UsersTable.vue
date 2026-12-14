<template>
  <!-- Desktop: the table, as every other list page has. -->
  <Card class="hidden sm:block">
    <CardHeader>
      <CardTitle>Accounts</CardTitle>
      <CardDescription>
        {{ users.length }} {{ users.length === 1 ? 'account' : 'accounts' }},
        {{ activeAdminCount }}
        {{ activeAdminCount === 1 ? 'administrator' : 'administrators' }}
      </CardDescription>
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Username</TableHead>
            <TableHead>Full name</TableHead>
            <TableHead>Email</TableHead>
            <TableHead>Role</TableHead>
            <TableHead>Active</TableHead>
            <TableHead>Created</TableHead>
            <TableHead class="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <!-- The id on the row, not only in the key: a proof script
               that has to find "the Delete button of this account" by
               reading text instead matched the Card wrapping the whole
               table and deleted the first row it found. One attribute
               per row makes the row addressable. -->
          <TableRow
            v-for="row in users"
            :key="row.id"
            :data-testid="`user-row-${row.id}`"
          >
            <TableCell class="font-medium">
              {{ row.username }}
              <span
                v-if="row.id === currentUserId"
                class="text-xs text-muted-foreground"
                >(you)</span
              >
            </TableCell>
            <TableCell>{{ row.full_name }}</TableCell>
            <TableCell>{{ row.email }}</TableCell>
            <TableCell>
              <Badge :variant="row.role === 'admin' ? 'default' : 'secondary'">
                {{ roleLabel(row.role) }}
              </Badge>
            </TableCell>
            <TableCell>
              <Badge v-if="row.is_active" variant="outline">Yes</Badge>
              <Badge v-else variant="destructive">No</Badge>
            </TableCell>
            <TableCell>{{ createdLabel(row) }}</TableCell>
            <TableCell>
              <div class="flex justify-end gap-2">
                <Button variant="outline" size="sm" @click="openEdit(row)">
                  Edit
                </Button>
                <Button variant="outline" size="sm" @click="openReset(row)">
                  Reset password
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  :disabled="!canToggle(row)"
                  :title="guardNote(row) || undefined"
                  @click="toggleActive(row)"
                >
                  {{ activationLabel(row) }}
                </Button>
                <Button variant="outline" size="sm" @click="openAdopt(row)">
                  Assign unowned data
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  class="text-destructive hover:text-destructive"
                  :disabled="!canRemove(row)"
                  :title="guardNote(row) || undefined"
                  @click="openDelete(row)"
                >
                  Delete
                </Button>
              </div>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <p
        v-if="lastAdminNote"
        class="mt-4 text-sm text-amber-700"
      >
        {{ lastAdminNote }}
      </p>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * The accounts from sm up: the table, as every other list page has, with the
 * counts in the header and the single-administrator note under it. The phone
 * layout is `UserCardList`; both send the same row events up to the page.
 */
import { computed } from 'vue'
import { roleLabel } from '@/composables/useCurrentUser'
import {
  activationLabel,
  canChangeRoleOrStatus,
  canDelete,
  type ManagedUser,
} from '@/composables/useUsers'
import {
  activeAdminCountOf,
  lastAdminNoteFor,
  userCreatedLabel,
  userGuardNote,
} from '@/composables/userAdmin'

const props = defineProps<{
  users: ManagedUser[]
  /** Who this browser is signed in as; that row is marked "(you)". */
  currentUserId?: number | null
}>()

const emit = defineEmits<{
  edit: [row: ManagedUser]
  reset: [row: ManagedUser]
  toggle: [row: ManagedUser]
  adopt: [row: ManagedUser]
  delete: [row: ManagedUser]
}>()

const activeAdminCount = computed(() => activeAdminCountOf(props.users))
const lastAdminNote = computed(() => lastAdminNoteFor(activeAdminCount.value))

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
