<script setup lang="ts">
/**
 * The video library's settings, for an admin (#560): the YouTube Data API
 * key, the nightly sync, the channels followed, and "Sync now".
 *
 * The key is write-only. The server never sends it back, only whether one is
 * stored and its last four characters, and this form never shows what was
 * typed once it is saved. Leaving the box empty keeps the stored key.
 *
 * A sync runs on the server; while it says "running" this polls the settings
 * every two seconds (for at most three minutes) and tells the page when it is
 * done so the sections reload.
 */
import { formatDateTime } from '@/lib/dates'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/composables/useApi'
import { useVideoLibrary, type VideoAdminSettings } from '@/composables/useVideoLibrary'
import { tx } from '@/lib/translate'

const POLL_MS = 2000
const POLL_LIMIT = 90

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; synced: [] }>()

const library = useVideoLibrary()
const settings = ref<VideoAdminSettings | null>(null)
const keyInput = ref('')
const handleInput = ref('')
const busy = ref(false)
const message = ref<{ tone: 'ok' | 'error'; text: string } | null>(null)
let poll: ReturnType<typeof setTimeout> | null = null
let polls = 0

const say = (tone: 'ok' | 'error', text: string) => {
  message.value = { tone, text }
}
const failure = (error: unknown, fallback: string) =>
  say('error', error instanceof ApiError || error instanceof Error ? error.message : fallback)

const stopPolling = () => {
  if (poll) clearTimeout(poll)
  poll = null
}

const load = async () => {
  try {
    settings.value = await library.getAdminSettings()
  } catch (error) {
    failure(error, tx('Could not load the video library settings.'))
  }
}

const watchSync = () => {
  stopPolling()
  polls = 0
  const tick = async () => {
    polls += 1
    await load()
    if (settings.value?.sync.status === 'running' && polls < POLL_LIMIT) {
      poll = setTimeout(tick, POLL_MS)
      return
    }
    poll = null
    if (settings.value?.sync.status === 'ok') say('ok', settings.value.sync.detail || tx('Sync finished.'))
    else if (settings.value?.sync.status === 'failed') say('error', settings.value.sync.detail || tx('The sync failed.'))
    emit('synced')
  }
  poll = setTimeout(tick, POLL_MS)
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      message.value = null
      keyInput.value = ''
      load().then(() => {
        if (settings.value?.sync.status === 'running') watchSync()
      })
    } else {
      stopPolling()
    }
  },
  { immediate: true }
)
onBeforeUnmount(stopPolling)

const running = computed(() => settings.value?.sync.status === 'running')

const saveKey = async (clear = false) => {
  busy.value = true
  try {
    settings.value = await library.saveAdminSettings({ api_key: clear ? '' : keyInput.value.trim() })
    keyInput.value = ''
    say('ok', clear ? tx('The API key was removed.') : tx('The API key was saved. Press "Sync now" to fetch the videos.'))
  } catch (error) {
    failure(error, tx('Could not save the API key.'))
  } finally {
    busy.value = false
  }
}

const setNightly = async (event: Event) => {
  const nightly = (event.target as HTMLInputElement).checked
  try {
    settings.value = await library.saveAdminSettings({ nightly_sync: nightly })
  } catch (error) {
    failure(error, tx('Could not change the nightly sync.'))
  }
}

const syncNow = async () => {
  busy.value = true
  try {
    await library.startSync()
    say('ok', tx('Syncing with YouTube...'))
    await load()
    watchSync()
  } catch (error) {
    failure(error, tx('Could not start a sync.'))
  } finally {
    busy.value = false
  }
}

const addChannel = async () => {
  if (!handleInput.value.trim()) return
  busy.value = true
  try {
    await library.addChannel(handleInput.value.trim())
    handleInput.value = ''
    await load()
    say('ok', tx('Channel added. The next sync fetches its videos.'))
  } catch (error) {
    failure(error, tx('Could not add the channel.'))
  } finally {
    busy.value = false
  }
}

const formatWhen = (iso: string | null | undefined) => formatDateTime(iso, { empty: 'never' })
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-h-[90vh] overflow-y-auto sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>Library settings</DialogTitle>
        <DialogDescription>
          Videos come from the YouTube Data API v3 with a key from your own Google Cloud project.
        </DialogDescription>
      </DialogHeader>

      <div v-if="settings" class="space-y-6 text-sm">
        <section class="space-y-2">
          <Label for="video-api-key">YouTube Data API key</Label>
          <p class="text-muted-foreground">
            {{ settings.has_api_key ? `A key is saved (${settings.api_key_hint}).` : 'No key is saved yet.' }}
            Create one in Google Cloud under APIs &amp; Services &gt; Credentials, enable the YouTube Data API v3 and restrict
            the key to it.
            <a
              href="https://console.cloud.google.com/apis/library/youtube.googleapis.com"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 underline"
            >Open Google Cloud<Icon name="lucide:external-link" class="h-3 w-3" /></a>
          </p>
          <form class="flex flex-col gap-2 sm:flex-row" @submit.prevent="saveKey(false)">
            <Input
              id="video-api-key"
              v-model="keyInput"
              type="password"
              autocomplete="off"
              spellcheck="false"
              :placeholder="settings.has_api_key ? 'Paste a new key to replace it' : 'Paste the key'"
              class="min-w-0 flex-1"
              data-testid="video-api-key"
            />
            <Button type="submit" :disabled="busy || !keyInput.trim()">Save key</Button>
          </form>
          <Button v-if="settings.has_api_key" variant="ghost" size="sm" :disabled="busy" @click="saveKey(true)">
            Remove the saved key
          </Button>
        </section>

        <section class="space-y-2">
          <h3 class="font-medium">Sync</h3>
          <p class="text-muted-foreground">
            Last sync: {{ formatWhen(settings.sync.finished_at || settings.sync.started_at) }}
            <template v-if="settings.sync.status"> ({{ settings.sync.status }})</template>
          </p>
          <p v-if="settings.sync.detail" class="break-words text-muted-foreground">{{ settings.sync.detail }}</p>
          <label class="flex items-center gap-2">
            <input type="checkbox" class="h-4 w-4 rounded" :checked="settings.nightly_sync" @change="setNightly" />
            Sync every night (about 03:00) for new videos
          </label>
          <Button class="w-full sm:w-auto" :disabled="busy || running || !settings.has_api_key" data-testid="video-sync-now" @click="syncNow">
            <Icon name="lucide:refresh-cw" class="mr-2 h-4 w-4" :class="running ? 'animate-spin' : ''" />
            {{ running ? 'Syncing...' : 'Sync now' }}
          </Button>
        </section>

        <section class="space-y-2">
          <h3 class="font-medium">Channels</h3>
          <ul class="space-y-1">
            <li v-for="channel in settings.channels" :key="channel.id" class="break-words">
              {{ channel.title || channel.handle }}
              <span class="text-muted-foreground">{{ channel.handle }} &middot; synced {{ formatWhen(channel.last_synced_at) }}</span>
            </li>
            <li v-if="!settings.channels.length" class="text-muted-foreground">
              {{ settings.default_channel_handle }} is added by the first sync.
            </li>
          </ul>
          <form class="flex flex-col gap-2 sm:flex-row" @submit.prevent="addChannel">
            <Input v-model="handleInput" placeholder="@handle or youtube.com/@handle" aria-label="Channel handle" class="min-w-0 flex-1" />
            <Button type="submit" variant="outline" :disabled="busy || !handleInput.trim()">Add channel</Button>
          </form>
        </section>
      </div>
      <p v-else-if="!message" class="text-sm text-muted-foreground">Loading...</p>

      <p
        v-if="message"
        class="break-words rounded-md border px-3 py-2 text-sm"
        :class="message.tone === 'error' ? 'border-destructive text-destructive' : 'border-primary/40'"
        role="status"
      >
        {{ message.text }}
      </p>
    </DialogContent>
  </Dialog>
</template>
