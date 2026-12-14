<script setup lang="ts">
/**
 * What the library shows before there is anything to show (#560): no API key
 * yet, or a key but no sync yet. An admin gets the button that fixes it; anyone
 * else is told who can.
 */
import { Icon } from '#components'
import { Button } from '@/components/ui/button'

defineProps<{
  configured: boolean
  isAdmin: boolean
  syncing: boolean
}>()

const emit = defineEmits<{ settings: [] }>()
</script>

<template>
  <div class="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-12 text-center" data-testid="video-library-empty">
    <Icon name="lucide:play-circle" class="h-12 w-12 text-muted-foreground" />
    <template v-if="!configured">
      <h2 class="text-lg font-semibold">The video library is not set up yet</h2>
      <p class="max-w-md text-sm text-muted-foreground">
        HoppyBrew reads the David Heath Homebrew channel through the YouTube Data API. It needs an API key, which an admin adds
        under <strong>Library settings</strong> on this page.
      </p>
      <Button v-if="isAdmin" @click="emit('settings')">
        <Icon name="lucide:key-round" class="mr-2 h-4 w-4" />
        Add the API key
      </Button>
      <p v-else class="text-sm text-muted-foreground">Ask an admin to add it.</p>
    </template>
    <template v-else>
      <h2 class="text-lg font-semibold">{{ syncing ? 'Fetching the videos...' : 'No videos yet' }}</h2>
      <p class="max-w-md text-sm text-muted-foreground">
        {{
          syncing
            ? 'The first sync is running. This usually takes under a minute.'
            : 'The API key is saved, but nothing has been synced yet.'
        }}
      </p>
      <Button v-if="isAdmin && !syncing" @click="emit('settings')">
        <Icon name="lucide:refresh-cw" class="mr-2 h-4 w-4" />
        Open Library settings to sync
      </Button>
    </template>
  </div>
</template>
