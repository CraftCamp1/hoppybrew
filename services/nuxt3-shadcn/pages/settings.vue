<template>
  <div>
    <header class="flex flex-col gap-4 sm:flex-row justify-between sm:items-center mb-8">
      <div>
        <h1 class="text-2xl font-semibold">Settings</h1>
        <p class="text-muted-foreground mt-2">
          Manage your external brewing devices and system settings
        </p>
      </div>
    </header>

    <div class="space-y-6">
      <SettingsLanguageCard />

      <UserPreferencesCard />

      <!-- Accounts Section (#436). -->
      <AccountCard :is-admin="isAdmin" />

      <!-- Devices and notifications are a writer's (#568): the API refuses a
           viewer even the reads, so a viewer gets neither card -- nor their
           requests -- and this note instead, like the preferences card's.
           Neither is shown until it is known who is signed in. -->
      <template v-if="showWriterCards">
        <!-- Push notifications through the brewer's own ntfy (optional). -->
        <SettingsNotificationsCard />

        <DevicesCard
          :devices="devices"
          :batches="batches"
          :loading="loading"
          :error="error"
          @add="openAddDevice"
          @edit="editDevice"
          @new-token="newToken"
          @toggle="toggleStatus"
          @delete="confirmDelete"
          @assign="assignDevice"
        />
      </template>
      <Alert v-else-if="readOnly" data-testid="settings-writer-only">
        <AlertTitle>Devices and notifications</AlertTitle>
        <AlertDescription>
          You are signed in as a viewer. External devices and push
          notifications are set up by a brewer or an administrator.
        </AlertDescription>
      </Alert>

      <!-- An admin's, like the video library's key: whose AI account is used
           and what it may cost. With sign-in switched off everybody is one. -->
      <AiChatCard v-if="userLoaded && (isAdmin || !currentUser)" />
      <Alert v-else-if="userLoaded" data-testid="settings-ai-admin-only">
        <AlertTitle>AI chat</AlertTitle>
        <AlertDescription>
          The AI chat is set up by an administrator. Once it is on, you find it
          in the menu.
        </AlertDescription>
      </Alert>

      <!-- Version, licence, source and the donation link (#357). -->
      <AboutCard />
    </div>

    <DeviceFormDialog
      :open="showAddDevice || showEditDevice"
      :device-form="deviceForm"
      :editing-device="editingDevice"
      :batches="batches"
      :error="deviceFormError"
      :saving="savingDevice"
      @close="closeDialog"
      @save="saveDevice"
    />

    <DeviceTokenDialog
      :issued-token="issuedToken"
      :issued-token-device="issuedTokenDevice"
      :url-info="urlInfo"
      @dismiss="dismissToken"
    />

    <DeviceDeleteDialog
      :open="showDeleteConfirm"
      :device="deviceToDelete"
      :error="deleteDeviceError"
      :deleting="deletingDevice"
      @close="closeDeleteDialog"
      @confirm="deleteDeviceConfirmed"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * Settings: user preferences, the account links, ntfy notifications and the
 * external devices (iSpindel) with their add/edit, token and delete dialogs.
 *
 * The device state lives here, through `useDeviceSettings`, so it survives a
 * dialog closing; the cards and dialogs only lay it out and send events.
 */
import { computed, onMounted } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import UserPreferencesCard from '@/components/settings/UserPreferencesCard.vue'
import AccountCard from '@/components/settings/AccountCard.vue'
import AiChatCard from '@/components/settings/AiChatCard.vue'
import AboutCard from '@/components/settings/AboutCard.vue'
import DevicesCard from '@/components/settings/DevicesCard.vue'
import DeviceFormDialog from '@/components/settings/DeviceFormDialog.vue'
import DeviceTokenDialog from '@/components/settings/DeviceTokenDialog.vue'
import DeviceDeleteDialog from '@/components/settings/DeviceDeleteDialog.vue'
import { useDeviceSettings } from '@/composables/useDeviceSettings'

// Whether to offer the Users link (#436), and whether this is a viewer
// (#568). Cached shared state, so this is normally already answered by the
// sidebar before this page mounts.
const {
  user: currentUser,
  isAdmin,
  readOnly,
  loaded: userLoaded,
  load: loadCurrentUser,
} = useCurrentUser()
const showWriterCards = computed(() => userLoaded.value && !readOnly.value)

const {
  batches,
  fetchBatches,
  devices,
  loading,
  error,
  showAddDevice,
  showEditDevice,
  showDeleteConfirm,
  editingDevice,
  deviceToDelete,
  issuedToken,
  issuedTokenDevice,
  urlInfo,
  deviceForm,
  deviceFormError,
  savingDevice,
  deleteDeviceError,
  deletingDevice,
  loadDevices,
  openAddDevice,
  closeDialog,
  editDevice,
  saveDevice,
  newToken,
  dismissToken,
  assignDevice,
  toggleStatus,
  confirmDelete,
  closeDeleteDialog,
  deleteDeviceConfirmed,
} = useDeviceSettings()

onMounted(async () => {
  await loadCurrentUser()
  // A viewer would only get 403s for these (#568).
  if (readOnly.value) return
  loadDevices()
  // Needed for the batch names in the assignment selects.
  fetchBatches()
})
</script>
