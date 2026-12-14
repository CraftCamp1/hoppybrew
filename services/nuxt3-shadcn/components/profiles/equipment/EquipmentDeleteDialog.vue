<script setup lang="ts">
/**
 * The "Delete Equipment Profile" confirmation. Extracted from
 * pages/profiles/equipment/index.vue (#66).
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

const open = defineModel<boolean>('open', { default: false })
// `error`: why the last delete was refused, shown here rather than in the
// list's place (#626).
defineProps<{ name?: string; error?: string | null }>()
const emit = defineEmits<{ confirm: [] }>()
</script>

<template>
  <!-- Delete Confirmation Dialog -->
  <Dialog v-model:open="open">
    <DialogContent>
      <DialogHeader>
        <DialogTitle>Delete Equipment Profile</DialogTitle>
        <DialogDescription>
          Are you sure you want to delete "{{ name }}"?
          This action cannot be undone.
        </DialogDescription>
      </DialogHeader>

      <p
        v-if="error"
        role="alert"
        data-testid="dialog-error"
        class="text-sm text-destructive"
      >
        {{ error }}
      </p>

      <DialogFooter>
        <Button variant="outline" @click="open = false">
          Cancel
        </Button>
        <Button variant="destructive" @click="emit('confirm')">
          Delete Profile
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
