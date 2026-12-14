<template>
  <!-- Assign unowned data (#444). The one-off step an install that predates
       the owner column needs, and the cleanup after an account is emptied. -->
  <AlertDialog :open="!!adopting" @update:open="closeAdopt">
    <AlertDialogContent class="sm:max-w-lg">
      <AlertDialogHeader>
        <AlertDialogTitle>
          Assign unowned recipes and batches to {{ adopting?.username }}?
        </AlertDialogTitle>
        <AlertDialogDescription>
          Every recipe and batch that currently has no owner becomes
          {{ adopting?.username }}'s. Anything that already belongs to
          someone is left alone, so this is safe to run more than once.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <Alert v-if="adoptResult">
        <AlertTitle>Done</AlertTitle>
        <AlertDescription data-testid="adopt-result">
          {{ adoptResult.recipes }}
          {{ adoptResult.recipes === 1 ? 'recipe' : 'recipes' }} and
          {{ adoptResult.batches }}
          {{ adoptResult.batches === 1 ? 'batch' : 'batches' }} assigned.
        </AlertDescription>
      </Alert>
      <Alert v-if="adoptError" variant="destructive">
        <Icon name="lucide:circle-alert" class="h-4 w-4" />
        <AlertTitle>Not assigned</AlertTitle>
        <AlertDescription>{{ adoptError }}</AlertDescription>
      </Alert>
      <AlertDialogFooter>
        <AlertDialogCancel class="h-11 sm:h-10" @click="closeAdopt(false)">
          {{ adoptResult ? 'Close' : 'Cancel' }}
        </AlertDialogCancel>
        <Button
          v-if="!adoptResult"
          class="h-11 sm:h-10"
          :disabled="saving"
          data-testid="adopt-confirm"
          @click="confirmAdopt"
        >
          {{ saving ? 'Assigning...' : 'Assign' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * "Assign unowned data" on the admin Users page (#444): confirm, then show
 * how many recipes and batches were assigned.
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
  /** The account receiving the data; the dialog is open while it is set. */
  adopting: ManagedUser | null
  adoptResult: { recipes: number; batches: number } | null
  adoptError: string | null
  saving: boolean
}>()

const emit = defineEmits<{
  /** The dialog's open state changed; only `false` closes it. */
  close: [open: boolean]
  confirm: []
}>()

const closeAdopt = (open: boolean) => emit('close', open)
const confirmAdopt = () => emit('confirm')
</script>
