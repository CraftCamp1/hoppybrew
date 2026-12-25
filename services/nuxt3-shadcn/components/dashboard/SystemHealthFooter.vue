<script setup lang="ts">
/**
 * System health, in one quiet line: are the sensors reporting, will the phone
 * get an alarm, which version is running.
 */
import { computed } from 'vue'
import type { SystemHealth } from '@/composables/useDashboardSummary'
import { tx } from '@/lib/translate'

const props = defineProps<{ system: SystemHealth }>()

const ntfyText = computed(() => {
  const n = props.system.ntfy
  if (!n.configured) return tx('Phone alerts not set up')
  if (!n.enabled) return tx('Phone alerts switched off')
  if (n.last_status && n.last_status !== 'sent') return tx('Phone alerts: last send {0}', [n.last_status])
  return tx('Phone alerts on')
})
const ntfyOk = computed(() => {
  const n = props.system.ntfy
  return n.configured && n.enabled && (!n.last_status || n.last_status === 'sent')
})
const devicesOk = computed(
  () => props.system.devices_reporting === props.system.devices_assigned
)
</script>

<template>
  <footer
    class="flex flex-wrap items-center gap-x-4 gap-y-1 border-t pt-ha-sm text-xs text-muted-foreground"
    data-testid="system-health"
  >
    <span class="inline-flex items-center gap-1">
      <Icon :name="devicesOk ? 'mdi:check-circle-outline' : 'mdi:alert'" class="h-3.5 w-3.5" :class="devicesOk ? '' : 'text-warn'" />
      <template v-if="system.devices_assigned">
        {{ system.devices_reporting }} of {{ system.devices_assigned }} sensor{{ system.devices_assigned === 1 ? '' : 's' }} reporting
      </template>
      <template v-else>No sensors on a batch</template>
    </span>
    <NuxtLink to="/settings" class="inline-flex items-center gap-1 pointer-coarse:min-h-10 hover:underline">
      <Icon :name="ntfyOk ? 'mdi:check-circle-outline' : 'mdi:information-outline'" class="h-3.5 w-3.5" />
      {{ ntfyText }}
    </NuxtLink>
    <span>HoppyBrew {{ system.app_version }}</span>
  </footer>
</template>
