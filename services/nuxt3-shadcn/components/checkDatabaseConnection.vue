<template>
  <div class="p-2">
    <!-- Compact (the folded sidebar rail): the dot alone, its word in the
         tooltip and for a screen reader. -->
    <div
      class="flex items-center gap-2"
      :class="compact ? 'justify-center' : ''"
      :title="compact ? (isConnectedToDatabase ? 'Connected' : 'Disconnected') : undefined"
      :role="compact ? 'status' : undefined"
      :aria-label="compact ? (isConnectedToDatabase ? 'Connected' : 'Disconnected') : undefined"
    >
      <div
        class="indicator"
        :class="{
          connected: isConnectedToDatabase,
          disconnected: !isConnectedToDatabase,
        }"
      ></div>
      <span v-if="!compact">{{ isConnectedToDatabase ? 'Connected' : 'Disconnected' }}</span>
      <!-- Only when nothing better is being said. The app-wide notice (#433)
           knows *why* the API is silent -- an expired Cloudflare Access
           sign-in, or the server being unreachable -- and this widget does
           not: it would add "Connection error (retry 1/3)" underneath a
           banner that has just explained it is a sign-in problem, which is a
           second, worse diagnosis of the same event. Found on the preview at
           1440x900. The red dot and "Disconnected" stay either way; those are
           true. -->
      <span
        v-if="errorMessage && !apiNotice.showing.value && !compact"
        class="text-destructive text-sm ml-2"
        >{{ errorMessage }}</span
      >
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { onRefused } from '@/composables/useApi'
import { useHealth } from '@/composables/useHealth'
import { tx } from '@/lib/translate'

defineProps({
  /** Dot only, for the folded sidebar rail. */
  compact: { type: Boolean, default: false },
})

const MAX_RETRIES = 3
const POLL_INTERVAL_MS = 30000 // 30 seconds

const { pingHealth } = useHealth()
// Whether the app-wide banner is already explaining the silence (#433).
const apiNotice = useApiNotice()
const isConnectedToDatabase = ref(false)
const errorMessage = ref('')
const pollInterval = ref(null)
const retryCount = ref(0)

// Define a method to check the database connection status
const checkDatabaseConnection = async () => {
  try {
    await pingHealth().catch(
      onRefused((error) => {
        throw new Error(`Health check failed with status: ${error.status}`)
      })
    )

    isConnectedToDatabase.value = true
    errorMessage.value = ''
    retryCount.value = 0
  } catch (error) {
    console.error('Connection check error:', error)
    isConnectedToDatabase.value = false

    retryCount.value++
    if (retryCount.value >= MAX_RETRIES) {
      errorMessage.value = tx('Connection failed after multiple retries')
    } else {
      errorMessage.value = tx('Connection error (retry {0}/{1})', [retryCount.value, MAX_RETRIES])
    }
  }
}

onMounted(() => {
  // Initial check
  checkDatabaseConnection()

  // Poll every 30 seconds
  pollInterval.value = setInterval(checkDatabaseConnection, POLL_INTERVAL_MS)
})

onUnmounted(() => {
  // Clean up interval on component unmount
  if (pollInterval.value) {
    clearInterval(pollInterval.value)
  }
})
</script>

<style scoped>
/* Define styling for the indicator */
.indicator {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

/* Define styling for connected state */
.connected {
  background-color: hsl(var(--good));
}

/* Define styling for disconnected state */
.disconnected {
  background-color: hsl(var(--bad));
}
</style>
