<template>
  <ListPage
    title="Water Profiles"
    icon="lucide:droplets"
    description="Manage source and target water chemistry profiles"
    :count="`${filteredProfiles.length} of ${plural(profiles.length, 'profile')}`"
    :loading="loading"
    loading-label="Loading water profiles…"
    :error="error"
    :empty="profiles.length === 0"
    :no-matches="filteredProfiles.length === 0"
    empty-icon="lucide:droplets"
    empty-title="No water profiles yet"
    empty-description="Add your tap water or a target profile to get started"
    no-matches-title="No water profiles match"
    no-matches-description="There are no profiles of this type yet."
    @clear-filters="filterType = null"
  >
    <template #actions>
      <Button @click="openCreateDialog">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        New Profile
      </Button>
    </template>

    <!-- A refused delete: said above the table, which stays (#626). -->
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

    <!-- Filter Tabs -->
    <template #toolbar>
      <Tabs v-model="tab" class="w-full">
        <TabsList>
          <TabsTrigger value="all">All Profiles</TabsTrigger>
          <TabsTrigger value="source">Source Water</TabsTrigger>
          <TabsTrigger value="target">Target Profiles</TabsTrigger>
        </TabsList>
      </Tabs>
    </template>

    <template #empty-action>
      <Button @click="openCreateDialog">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        Create First Profile
      </Button>
    </template>

    <WaterProfilesTable
      :profiles="filteredProfiles"
      @view="viewProfile"
      @apply="applyProfile"
      @edit="editProfile"
      @delete="deleteProfile"
    />

    <template #dialogs>
      <WaterProfileFormDialog
        v-model:open="dialogOpen"
        :form="formData"
        :is-editing="isEditing"
        :saving="saving"
        :error="formError"
        @save="saveProfile"
      />

      <WaterProfileViewDialog
        v-model:open="viewDialogOpen"
        v-model:style-key="selectedStyleKey"
        :profile="selectedProfile"
        :style-targets="styleTargets"
        :target="selectedTarget"
      />
    </template>
  </ListPage>
</template>

<script setup lang="ts">
/**
 * Water Profiles.
 *
 * Split into components (components/profiles/water/) and composables (#66):
 * `useWaterProfilesPage` holds the list, the filter, the dialogs and the
 * actions; the pure helpers are in `waterProfilePage.ts`. Laid out by the
 * shared list-page scaffold (#122).
 */
import { computed } from 'vue'
import { plural } from '~/lib/plural'
import { Button } from '@/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import ListPage from '@/components/list/ListPage.vue'
import WaterProfileFormDialog from '@/components/profiles/water/WaterProfileFormDialog.vue'
import WaterProfilesTable from '@/components/profiles/water/WaterProfilesTable.vue'
import WaterProfileViewDialog from '@/components/profiles/water/WaterProfileViewDialog.vue'
import { useWaterProfilesPage } from '@/composables/useWaterProfilesPage'

const {
  profiles,
  loading,
  error,
  formError,
  actionError,
  dialogOpen,
  viewDialogOpen,
  saving,
  isEditing,
  selectedProfile,
  filterType,
  filteredProfiles,
  styleTargets,
  selectedStyleKey,
  selectedTarget,
  formData,
  openCreateDialog,
  viewProfile,
  editProfile,
  applyProfile,
  saveProfile,
  deleteProfile,
} = useWaterProfilesPage()

// The tabs follow the filter both ways, so Clear filters shows "All Profiles"
// again and a tab picked with the arrow keys filters too (it only changed on
// a click before).
const tab = computed({
  get: () => filterType.value ?? 'all',
  set: (value: string) => {
    filterType.value = value === 'source' || value === 'target' ? value : null
  },
})
</script>
