<template>
  <!-- Reset someone else's password. No current password: an admin does not
       have it, which is the whole reason a reset exists. -->
  <AlertDialog :open="!!resetting" @update:open="closeReset">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none
             sm:h-auto sm:max-h-[90dvh] sm:max-w-lg sm:rounded-lg"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>
          Reset the password for {{ resetting?.username }}
        </AlertDialogTitle>
        <AlertDialogDescription>
          The old password stops working immediately. Tell the new one to
          {{ resetting?.full_name }}.
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-4 py-4">
        <div class="space-y-2">
          <Label for="reset-password">New password</Label>
          <Input
            id="reset-password"
            v-model="resetForm.password"
            type="password"
            class="h-11"
            autocomplete="new-password"
          />
        </div>
        <div class="space-y-2">
          <Label for="reset-confirm">New password again</Label>
          <Input
            id="reset-confirm"
            v-model="resetForm.confirm"
            type="password"
            class="h-11"
            autocomplete="new-password"
          />
        </div>
        <Alert v-if="resetError" variant="destructive">
          <Icon name="lucide:circle-alert" class="h-4 w-4" />
          <AlertTitle>Not changed</AlertTitle>
          <AlertDescription>{{ resetError }}</AlertDescription>
        </Alert>
      </div>

      <AlertDialogFooter>
        <AlertDialogCancel class="h-11 sm:h-10" @click="closeReset(false)">
          Cancel
        </AlertDialogCancel>
        <Button class="h-11 sm:h-10" :disabled="saving" @click="submitReset">
          {{ saving ? 'Saving...' : 'Set password' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * Reset the password of someone else's account on the admin Users page. The
 * two boxes write into the page's `resetForm`; the page sends the request.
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
import type { ManagedUser } from '@/composables/useUsers'

defineProps<{
  /** The account being reset; the dialog is open while it is set. */
  resetting: ManagedUser | null
  resetForm: { password: string; confirm: string }
  resetError: string | null
  saving: boolean
}>()

const emit = defineEmits<{
  /** The dialog's open state changed; only `false` closes it. */
  close: [open: boolean]
  submit: []
}>()

const closeReset = (open: boolean) => emit('close', open)
const submitReset = () => emit('submit')
</script>
