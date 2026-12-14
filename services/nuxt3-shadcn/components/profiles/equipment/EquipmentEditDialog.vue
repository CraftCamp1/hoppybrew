<script setup lang="ts">
/**
 * The "Edit Equipment Profile" dialog. Extracted from
 * pages/profiles/equipment/index.vue (#66); `profile` is the page's copy of
 * the row, so the inputs write straight into it.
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
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const open = defineModel<boolean>('open', { default: false })
// `error`: why the last save was refused, shown here rather than in the
// list's place (#626).
defineProps<{ profile: EquipmentProfileRow | null; error?: string | null }>()
const emit = defineEmits<{ save: [] }>()
</script>

<template>
  <!-- Edit Dialog (simplified for brevity - similar structure to create dialog) -->
  <Dialog v-model:open="open">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>Edit Equipment Profile</DialogTitle>
        <DialogDescription
          >Update your equipment configuration</DialogDescription
        >
      </DialogHeader>

      <div v-if="profile" class="grid gap-4">
        <div>
          <Label for="edit-name">Equipment Name</Label>
          <Input id="edit-name" v-model="profile.name" />
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label for="edit-max-volume">Holds up to (L)</Label>
            <Input
              id="edit-max-volume"
              v-model.number="profile.max_volume"
              type="number"
              step="0.1"
              placeholder="e.g. 70"
            />
          </div>
          <div>
            <Label for="edit-tun-volume">Mash tun (L)</Label>
            <Input
              id="edit-tun-volume"
              v-model.number="profile.tun_volume"
              type="number"
              step="0.1"
            />
          </div>
        </div>
        <p class="text-xs text-muted-foreground">
          This describes the pot. The batch size you brew lives on the
          recipe -- the same kettle brews 25 L one day and 50 L the next.
        </p>
      </div>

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
        <Button @click="emit('save')"> Update Profile </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
