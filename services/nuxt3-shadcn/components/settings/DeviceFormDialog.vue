<template>
  <!-- Add/Edit Device Dialog. Full screen and scrollable on a phone (#303):
       with the Brewfather field the form is taller than 844px, and
       a plain centred modal put Cancel and Create off the bottom of the
       screen with no way to reach them. A standing complaint about
       cramped modals, found by driving it at 390x844. -->
  <AlertDialog :open="open" @update:open="closeDialog">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>
          {{ editingDevice ? 'Edit Device' : 'Add New Device' }}
        </AlertDialogTitle>
        <AlertDialogDescription>
          Configure your external brewing device settings
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-4 py-4">
        <div class="space-y-2">
          <Label for="name">Device Name *</Label>
          <Input id="name" v-model="deviceForm.name" placeholder="My iSpindel" />
        </div>

        <div class="space-y-2">
          <Label for="device_type">Device Type *</Label>
          <Select v-model="deviceForm.device_type">
            <SelectTrigger id="device_type" class="h-11">
              <SelectValue placeholder="Choose a device type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ispindel">iSpindel</SelectItem>
              <SelectItem value="other">Other (no readings)</SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-gray-500 dark:text-gray-400">
            Only an iSpindel can send readings to HoppyBrew today.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="description">Description</Label>
          <Input id="description" v-model="deviceForm.description" placeholder="Device description" />
        </div>

        <div class="space-y-2">
          <Label for="batch">Batch this device reports into</Label>
          <Select v-model="deviceForm.batch_id">
            <SelectTrigger id="batch" class="h-11">
              <SelectValue placeholder="Not assigned" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Not assigned</SelectItem>
              <SelectItem
                v-for="batch in batches"
                :key="batch.id"
                :value="String(batch.id)"
              >
                {{ batch.batch_name }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-gray-500 dark:text-gray-400">
            Readings from a device with no batch are discarded, so assign it
            before you start fermenting.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="gravity_unit">The device sends gravity as</Label>
          <Select v-model="deviceForm.gravity_unit">
            <SelectTrigger id="gravity_unit" class="h-11">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="sg">Specific gravity (1.048)</SelectItem>
              <SelectItem value="plato">Degrees Plato (12.0)</SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-gray-500 dark:text-gray-400">
            Match this to the setting on the device itself. HoppyBrew does not
            guess: a terminal gravity of 2 degrees Plato and a specific gravity
            of 1.002 are different readings.
          </p>
        </div>

        <!-- Brewfather forwarding. Write-only, like the token: the
             id inside the URL is a write password for the Brewfather
             account, so what is already saved is only ever shown masked. -->
        <div class="space-y-2">
          <Label for="brewfather_url">Forward readings to Brewfather</Label>
          <p
            v-if="editingDevice?.has_brewfather_url"
            class="text-xs text-gray-600 dark:text-gray-400"
          >
            Currently forwarding to
            <span class="font-mono">{{
              editingDevice.brewfather_url_masked
            }}</span>. Leave the box empty to keep it.
          </p>
          <Input
            id="brewfather_url"
            v-model="deviceForm.brewfather_url"
            class="h-11 font-mono text-sm"
            placeholder="http://log.brewfather.net/ispindel?id=..."
            :disabled="deviceForm.brewfather_clear"
          />
          <p class="text-xs text-gray-500 dark:text-gray-400">
            Optional. Paste the iSpindel URL from Brewfather's own settings
            page (Server Address and Server URL joined together). HoppyBrew
            then passes every reading on, so Brewfather keeps its history
            while the device reports here. Leave it empty to forward nothing.
          </p>
          <div
            v-if="editingDevice?.has_brewfather_url"
            class="flex items-center space-x-2"
          >
            <input
              id="brewfather_clear"
              v-model="deviceForm.brewfather_clear"
              type="checkbox"
              class="rounded pointer-coarse:h-5 pointer-coarse:w-5"
            />
            <Label for="brewfather_clear" class="pointer-coarse:py-3.5">Stop forwarding to Brewfather</Label>
          </div>
        </div>

        <div class="flex items-center space-x-2">
          <input id="is_active" v-model="deviceForm.is_active" type="checkbox" class="rounded pointer-coarse:h-5 pointer-coarse:w-5" />
          <Label for="is_active" class="pointer-coarse:py-3.5">Active</Label>
        </div>
      </div>

      <!-- A refused save stays in the dialog with the server's reason (#568).
           It used to close first and say so in an alert(), and everything
           typed was gone. -->
      <Alert v-if="error" variant="destructive" data-testid="device-form-error">
        <AlertTitle>{{ editingDevice ? 'Not updated' : 'Not created' }}</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>

      <AlertDialogFooter>
        <AlertDialogCancel @click="closeDialog">Cancel</AlertDialogCancel>
        <!-- A plain Button, not AlertDialogAction: that one closes the dialog
             the moment it is clicked, before the request has an answer. The
             page closes it once the save succeeds. -->
        <Button :disabled="saving" @click="saveDevice">
          {{ editingDevice ? 'Update' : 'Create' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The Add/Edit Device dialog on Settings.
 *
 * The form object is the page's (`useDeviceSettings().deviceForm`) and the
 * inputs write straight into it, so what Create/Update sends is exactly what
 * is on screen. Close and save go up as events; the page closes the dialog
 * only after a successful save, and shows a refusal here as `error`.
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import type { Device } from '@/composables/useDevices'
import type { DeviceBatchOption, DeviceForm } from '@/composables/deviceSettings'

defineProps<{
  open: boolean
  deviceForm: DeviceForm
  /** The device being edited, or null when adding one. */
  editingDevice: Device | null
  batches: DeviceBatchOption[]
  /** Why the last save was refused, or null. */
  error?: string | null
  /** A save is in flight: the button is disabled until it answers. */
  saving?: boolean
}>()

const emit = defineEmits<{
  close: []
  save: []
}>()

const closeDialog = () => emit('close')
const saveDevice = () => emit('save')
</script>
