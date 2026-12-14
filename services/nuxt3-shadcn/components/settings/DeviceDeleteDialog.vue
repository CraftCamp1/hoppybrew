<template>
  <!-- Delete Confirmation Dialog -->
  <AlertDialog :open="open" @update:open="emit('close')">
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>Delete Device</AlertDialogTitle>
        <AlertDialogDescription>
          Are you sure you want to delete "{{ device?.name }}"? This
          action cannot be undone.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <!-- A refused delete stays in the dialog with the server's reason (#568),
           as a refused save does in DeviceFormDialog. -->
      <Alert v-if="error" variant="destructive" data-testid="device-delete-error">
        <AlertTitle>Not deleted</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        <!-- A plain Button, not AlertDialogAction: that one closes the dialog
             the moment it is clicked, before the request has an answer. The
             page closes it once the delete succeeds. -->
        <Button variant="destructive" :disabled="deleting" @click="emit('confirm')">
          Delete
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/** "Delete Device" on Settings: asks once, then the page deletes. */
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import type { Device } from '@/composables/useDevices'

defineProps<{
  open: boolean
  /** The device the dialog asks about. */
  device: Device | null
  /** Why the last delete was refused, in the server's words. */
  error?: string | null
  /** A delete is in flight: the button waits for its answer. */
  deleting?: boolean
}>()

const emit = defineEmits<{
  /** Cancel, Escape or a click outside. Delete itself does not close it. */
  close: []
  confirm: []
}>()
</script>
