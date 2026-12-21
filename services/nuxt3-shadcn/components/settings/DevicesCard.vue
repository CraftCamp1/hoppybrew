<template>
  <Card id="devices" class="scroll-mt-20">
    <CardHeader>
      <div class="flex justify-between items-center">
        <div>
          <CardTitle>External Devices</CardTitle>
          <CardDescription>Configure iSpindel, Tilt, and other monitoring
            devices</CardDescription>
        </div>
        <Button @click="emit('add')"> Add Device </Button>
      </div>
    </CardHeader>
    <CardContent>
      <div v-if="loading" class="text-center py-8">
        <p>Loading devices...</p>
      </div>
      <div v-else-if="error" class="text-center py-8 text-red-600">
        <p>Error: {{ error }}</p>
      </div>
      <div v-else-if="devices.length === 0" class="text-center py-8 text-gray-500 dark:text-gray-400">
        <p>No devices configured. Add your first device to get started.</p>
      </div>
      <div v-else class="space-y-4">
        <DeviceCard
          v-for="device in devices"
          :key="device.id"
          :device="device"
          :batches="batches"
          @edit="(d) => emit('edit', d)"
          @new-token="(d) => emit('new-token', d)"
          @toggle="(d) => emit('toggle', d)"
          @delete="(d) => emit('delete', d)"
          @assign="(d, value) => emit('assign', d, value)"
        />
      </div>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/** Settings > External Devices: the list, its loading/error/empty states. */
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import DeviceCard from '@/components/settings/DeviceCard.vue'
import type { Device } from '@/composables/useDevices'
import type { DeviceBatchOption } from '@/composables/deviceSettings'

defineProps<{
  devices: Device[]
  batches: DeviceBatchOption[]
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  add: []
  edit: [device: Device]
  'new-token': [device: Device]
  toggle: [device: Device]
  delete: [device: Device]
  assign: [device: Device, value: unknown]
}>()
</script>
