<template>
  <!-- Delete. Deactivate is the normal action; this one says what it does. -->
  <AlertDialog :open="!!deleting" @update:open="closeDelete">
    <AlertDialogContent class="sm:max-w-lg">
      <AlertDialogHeader>
        <AlertDialogTitle>Delete {{ deleting?.username }}?</AlertDialogTitle>
        <AlertDialogDescription>
          The account is removed and cannot sign in again. Its Tasting
          Journal is deleted with it, photos included. Nothing else is: if
          this user owns any recipes or batches the
          delete is refused, and you are told how many - reassign them
          first, or use Deactivate, which stops someone signing in and can
          be undone.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <Alert v-if="deleteError" variant="destructive">
        <Icon name="lucide:circle-alert" class="h-4 w-4" />
        <AlertTitle>Not deleted</AlertTitle>
        <AlertDescription>{{ deleteError }}</AlertDescription>
      </Alert>
      <AlertDialogFooter>
        <AlertDialogCancel class="h-11 sm:h-10" @click="closeDelete(false)">
          Cancel
        </AlertDialogCancel>
        <Button
          variant="destructive"
          class="h-11 sm:h-10"
          :disabled="saving"
          @click="confirmDelete"
        >
          {{ saving ? 'Deleting...' : 'Delete account' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/** Delete an account on the admin Users page, after saying what it does. */
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import type { ManagedUser } from '@/composables/useUsers'

defineProps<{
  /** The account to delete; the dialog is open while it is set. */
  deleting: ManagedUser | null
  deleteError: string | null
  saving: boolean
}>()

const emit = defineEmits<{
  /** The dialog's open state changed; only `false` closes it. */
  close: [open: boolean]
  confirm: []
}>()

const closeDelete = (open: boolean) => emit('close', open)
const confirmDelete = () => emit('confirm')
</script>
