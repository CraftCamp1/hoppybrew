<script setup lang="ts">
/**
 * Equipment Profiles.
 *
 * Split into components (components/profiles/equipment/) and composables
 * (#66): `useEquipmentProfilesPage` holds the list, the forms, the dialogs
 * and the actions; the pure helpers are in `equipmentProfilePage.ts`.
 * Laid out by the shared list-page scaffold (#122).
 */
import { plural } from '~/lib/plural'
import { Button } from '@/components/ui/button'
import ListPage from '@/components/list/ListPage.vue'
import EquipmentDeleteDialog from '@/components/profiles/equipment/EquipmentDeleteDialog.vue'
import EquipmentEditDialog from '@/components/profiles/equipment/EquipmentEditDialog.vue'
import EquipmentNewProfileDialog from '@/components/profiles/equipment/EquipmentNewProfileDialog.vue'
import EquipmentProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import { useEquipmentProfilesPage } from '@/composables/useEquipmentProfilesPage'

const {
  equipment,
  selectedEquipment,
  editDialogOpen,
  deleteDialogOpen,
  loading,
  error,
  formError,
  actionError,
  newEquipmentDialog,
  newEquipment,
  fetchEquipment,
  createEquipment,
  updateEquipment,
  deleteEquipment,
  duplicateEquipment,
  applyMeasured,
  openEditDialog,
  openDeleteDialog,
} = useEquipmentProfilesPage()
</script>

<template>
  <ListPage
    title="Equipment Profiles"
    icon="lucide:settings"
    description="Manage your brewing equipment configurations and volume calculations"
    :count="plural(equipment.length, 'profile')"
    :loading="loading"
    loading-label="Loading equipment profiles…"
    :error="error"
    :empty="equipment.length === 0"
    empty-icon="lucide:settings"
    empty-title="No equipment profiles"
    empty-description="Create your first equipment profile to get started"
  >
    <template #actions>
      <EquipmentNewProfileDialog
        v-model:open="newEquipmentDialog"
        :form="newEquipment"
        :error="formError"
        @create="createEquipment"
      />
    </template>

    <!-- A refused duplicate: said above the list, which stays (#626). -->
    <template #notices>
      <p
        v-if="actionError"
        role="alert"
        data-testid="action-error"
        class="text-sm text-destructive"
      >
        {{ actionError }}
      </p>
    </template>

    <template #error-action>
      <Button variant="outline" @click="fetchEquipment()">Try Again</Button>
    </template>

    <template #empty-action>
      <Button @click="newEquipmentDialog = true">
        <Icon name="lucide:plus" class="h-4 w-4 mr-2" />
        Create First Profile
      </Button>
    </template>

    <!-- Equipment Cards -->
    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <EquipmentProfileCard
        v-for="equipmentItem in equipment"
        :key="equipmentItem.id"
        :equipment-item="equipmentItem"
        @duplicate="duplicateEquipment"
        @edit="openEditDialog"
        @delete="openDeleteDialog"
        @apply-measured="applyMeasured"
      />
    </div>

    <template #dialogs>
      <EquipmentEditDialog
        v-model:open="editDialogOpen"
        :profile="selectedEquipment"
        :error="formError"
        @save="updateEquipment"
      />

      <EquipmentDeleteDialog
        v-model:open="deleteDialogOpen"
        :name="selectedEquipment?.name"
        :error="formError"
        @confirm="deleteEquipment"
      />
    </template>
  </ListPage>
</template>
