<template>
  <Card class="border">
    <CardContent class="pt-6">
      <!-- Stacked on a phone: side by side, the action buttons and
           the device details collide at 390px wide (#303). -->
      <div
        class="flex flex-col gap-4 sm:flex-row sm:items-start
               sm:justify-between"
      >
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-lg font-semibold">{{ device.name }}</h3>
            <Badge :variant="device.is_active ? 'default' : 'secondary'">
              {{ device.is_active ? 'Active' : 'Inactive' }}
            </Badge>
            <Badge variant="outline">{{ device.device_type }}</Badge>
          </div>
          <p v-if="device.description" class="text-sm text-gray-600 dark:text-gray-400 mt-1">
            {{ device.description }}
          </p>
          <div class="mt-3 space-y-1 text-sm text-gray-500 dark:text-gray-400">
            <p>
              <span class="font-medium">Feeding batch:</span>
              {{ batchLabel(device.batch_id) }}
            </p>
            <p>
              <span class="font-medium">Last reported:</span>
              {{ lastSeenLabel(device) }}
            </p>
            <p>
              <span class="font-medium">Gravity sent as:</span>
              {{ device.configuration?.gravity_unit === 'plato'
                ? 'degrees Plato' : 'specific gravity' }}
            </p>
            <p>
              <span class="font-medium">Token:</span>
              {{ device.has_token ? 'set' : 'not set' }}
            </p>
            <!-- Brewfather forwarding. One line: where it
                 goes, and what happened to the last reading. -->
            <p>
              <span class="font-medium">Forward to Brewfather:</span>
              {{ device.has_brewfather_url
                ? device.brewfather_url_masked : 'Off' }}
            </p>
            <p v-if="device.has_brewfather_url">
              <span class="font-medium">Last forward:</span>
              {{ forwardLabel(device) }}
            </p>
          </div>
          <!-- Reporting but with nowhere to put the readings: the one
               state a brewer has to be told about, because the
               readings are being discarded. -->
          <p
            v-if="device.last_seen_at && device.batch_id == null"
            class="mt-3 text-sm text-amber-700 dark:text-amber-400"
          >
            This device is reporting, but it is not assigned to a
            batch, so its readings are being discarded. Assign it to a
            batch below.
          </p>
          <p
            v-else-if="!device.has_token"
            class="mt-3 text-sm text-amber-700 dark:text-amber-400"
          >
            This device has no token yet, so it cannot send readings.
            Use "New token" to create one.
          </p>

          <div class="mt-4 max-w-xs space-y-2">
            <Label :for="`assign-${device.id}`">Assign to batch</Label>
            <Select
              :model-value="String(device.batch_id ?? 'none')"
              @update:model-value="(value) => assignDevice(device, value)"
            >
              <SelectTrigger :id="`assign-${device.id}`" class="h-11">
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
          </div>

          <!-- Only a floating hydrometer has a tilt to calibrate. -->
          <DeviceCalibration
            v-if="device.device_type === 'ispindel'"
            :device-id="device.id"
            :batch-id="device.batch_id ?? null"
          />
        </div>
        <div class="flex flex-wrap gap-2 sm:shrink-0">
          <Button variant="outline" class="h-11 sm:h-9" @click="editDevice(device)">
            Edit
          </Button>
          <Button variant="outline" class="h-11 sm:h-9" @click="newToken(device)">
            New token
          </Button>
          <Button variant="outline" class="h-11 sm:h-9" @click="toggleStatus(device)">
            {{ device.is_active ? 'Deactivate' : 'Activate' }}
          </Button>
          <Button variant="destructive" class="h-11 sm:h-9" @click="confirmDelete(device)">
            Delete
          </Button>
        </div>
      </div>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * One device on Settings > External Devices: what it is, where its readings
 * go, the batch select, calibration for an iSpindel, and its action buttons.
 *
 * Changes go up as events; the page's `useDeviceSettings` sends the requests.
 */
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import DeviceCalibration from '@/components/settings/DeviceCalibration.vue'
import type { Device } from '@/composables/useDevices'
import {
  deviceBatchLabel,
  deviceForwardLabel,
  deviceLastSeenLabel,
  type DeviceBatchOption,
} from '@/composables/deviceSettings'

const props = defineProps<{
  device: Device
  /** The batches it can be assigned to. */
  batches: DeviceBatchOption[]
}>()

const emit = defineEmits<{
  edit: [device: Device]
  'new-token': [device: Device]
  toggle: [device: Device]
  delete: [device: Device]
  /** The assignment select's new value: a batch id as a string, or 'none'. */
  assign: [device: Device, value: unknown]
}>()

const batchLabel = (batchId?: number | null) =>
  deviceBatchLabel(props.batches, batchId)
const lastSeenLabel = (device: Device) => deviceLastSeenLabel(device)
const forwardLabel = (device: Device) => deviceForwardLabel(device)

const assignDevice = (device: Device, value: unknown) => emit('assign', device, value)
const editDevice = (device: Device) => emit('edit', device)
const newToken = (device: Device) => emit('new-token', device)
const toggleStatus = (device: Device) => emit('toggle', device)
const confirmDelete = (device: Device) => emit('delete', device)
</script>
