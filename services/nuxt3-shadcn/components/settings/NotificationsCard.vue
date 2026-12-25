<template>
  <Card>
    <CardHeader>
      <CardTitle>Notifications</CardTitle>
      <CardDescription>
        Optional. Push brew-day alarms and hydrometer warnings to your phone
        through your own <a
href="https://ntfy.sh" target="_blank" rel="noopener"
          class="underline">ntfy</a> server (or ntfy.sh).
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-5">
      <p v-if="loading" class="text-sm text-muted-foreground">Loading…</p>
      <template v-else>
        <div class="flex items-center space-x-2">
          <input
id="ntfy-enabled" v-model="form.enabled" type="checkbox" class="rounded h-4 w-4 pointer-coarse:h-5 pointer-coarse:w-5"
            data-testid="ntfy-enabled" />
          <Label for="ntfy-enabled" class="pointer-coarse:py-3.5">Send notifications</Label>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="ntfy-server">Server</Label>
            <Input
id="ntfy-server" v-model="form.server_url" class="h-11 font-mono text-sm"
              placeholder="https://ntfy.sh" data-testid="ntfy-server" />
          </div>
          <div class="space-y-2">
            <Label for="ntfy-topic">Topic</Label>
            <Input
id="ntfy-topic" v-model="form.topic" class="h-11 font-mono text-sm"
              placeholder="hoppybrew" data-testid="ntfy-topic" />
          </div>
        </div>

        <!-- Write-only, like a device token: the saved token is never sent
             back, so all this can say is whether one is set. -->
        <div class="space-y-2">
          <Label for="ntfy-token">Access token</Label>
          <p v-if="hasToken" class="text-xs text-muted-foreground" data-testid="ntfy-token-set">
            A token is saved (<span class="font-mono">tk_••••••••</span>). Leave the box
            empty to keep it.
          </p>
          <Input
id="ntfy-token" v-model="tokenInput" type="password" autocomplete="off"
            class="h-11 font-mono text-sm" :disabled="clearToken"
            :placeholder="hasToken ? 'Saved' : 'tk_… (needed when the server denies anonymous access)'"
            data-testid="ntfy-token" />
          <div v-if="hasToken" class="flex items-center space-x-2">
            <input
id="ntfy-clear-token" v-model="clearToken" type="checkbox" class="rounded pointer-coarse:h-5 pointer-coarse:w-5"
              data-testid="ntfy-clear-token" />
            <Label for="ntfy-clear-token" class="pointer-coarse:py-3.5">Remove the saved token</Label>
          </div>
        </div>

        <div class="space-y-2">
          <Label>Notify me about</Label>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <div v-for="event in availableEvents" :key="event.key" class="flex items-center space-x-2">
              <input
:id="`ntfy-event-${event.key}`" v-model="form.events[event.key]" type="checkbox"
                class="rounded pointer-coarse:h-5 pointer-coarse:w-5" :data-testid="`ntfy-event-${event.key}`" />
              <Label :for="`ntfy-event-${event.key}`" class="pointer-coarse:py-3.5">{{ fromServer(event.label) }}</Label>
            </div>
          </div>
        </div>

        <p v-if="error" class="text-sm text-destructive" data-testid="ntfy-error">{{ error }}</p>
        <p v-if="message" class="text-sm text-good" data-testid="ntfy-message">{{ message }}</p>
        <p v-if="lastLine" class="text-xs text-muted-foreground" data-testid="ntfy-last">
          {{ lastLine }}
        </p>

        <div class="flex flex-col gap-3 sm:flex-row">
          <Button class="h-11 sm:h-10" :disabled="busy" data-testid="ntfy-save" @click="save">
            Save
          </Button>
          <Button
variant="outline" class="h-11 sm:h-10" :disabled="busy || !canTest"
            data-testid="ntfy-test" @click="sendTest">
            Send test notification
          </Button>
        </div>
      </template>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * Per-user ntfy settings. Everything optional: with nothing saved, HoppyBrew
 * sends nothing and behaves exactly as before.
 */
import { fromServer } from '@/lib/translateServer'
import { computed, onMounted, reactive, ref } from 'vue'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { onRefused, refusalText } from '@/composables/useApi'
import { useNotifications } from '@/composables/useNotifications'
import { formatDateTime } from '@/lib/dates'
import { tx } from '@/lib/translate'

interface NotificationEvent {
  key: string
  label: string
}

interface NotificationSettings {
  enabled: boolean
  server_url: string | null
  topic: string | null
  has_token: boolean
  app_url: string | null
  events: Record<string, boolean>
  available_events: NotificationEvent[]
  last_sent_at: string | null
  last_status: string | null
  last_detail: string | null
}

const { getNotificationSettings, saveNotificationSettings, sendTestNotification } =
  useNotifications()

const loading = ref(true)
const busy = ref(false)
const error = ref('')
const message = ref('')
const hasToken = ref(false)
const tokenInput = ref('')
const clearToken = ref(false)
const availableEvents = ref<NotificationEvent[]>([])
const last = ref<{ at: string | null; status: string | null; detail: string | null }>({
  at: null,
  status: null,
  detail: null,
})
const form = reactive({
  enabled: false,
  server_url: '',
  topic: '',
  events: {} as Record<string, boolean>,
})

const canTest = computed(() => Boolean(form.server_url.trim() && form.topic.trim()))

const lastLine = computed(() => {
  if (!last.value.at) return ''
  const when = formatDateTime(last.value.at)
  return last.value.status === 'ok'
    ? tx('Last sent {0}.', [when])
    : tx('Last attempt {0} failed: {1}.', [when, last.value.detail ?? tx('unknown error')])
})

function apply(data: NotificationSettings) {
  form.enabled = data.enabled
  form.server_url = data.server_url ?? ''
  form.topic = data.topic ?? ''
  form.events = { ...data.events }
  availableEvents.value = data.available_events
  hasToken.value = data.has_token
  tokenInput.value = ''
  clearToken.value = false
  last.value = { at: data.last_sent_at, status: data.last_status, detail: data.last_detail }
}

/** A refused request: show the server's reason, carry on with `null`. */
const showRefusal = onRefused((refused): null => {
  error.value = refusalText(refused)
  return null
})

async function load() {
  loading.value = true
  try {
    const settings = await getNotificationSettings<NotificationSettings>().catch(showRefusal)
    if (settings) apply(settings)
  } catch {
    error.value = tx('Could not load the notification settings.')
  } finally {
    loading.value = false
  }
}

/** PUT the form. Returns true when saved. */
async function persist(): Promise<boolean> {
  error.value = ''
  const body: Record<string, unknown> = {
    enabled: form.enabled,
    server_url: form.server_url.trim() || null,
    topic: form.topic.trim() || null,
    events: { ...form.events },
    // Where HoppyBrew is opened from, so a notification can link to the batch.
    app_url: typeof window !== 'undefined' ? window.location.origin : null,
  }
  if (clearToken.value) body.access_token = ''
  else if (tokenInput.value.trim()) body.access_token = tokenInput.value.trim()

  const saved = await saveNotificationSettings<NotificationSettings>(body).catch(showRefusal)
  if (!saved) return false
  apply(saved)
  return true
}

async function save() {
  busy.value = true
  message.value = ''
  try {
    if (await persist()) message.value = tx('Saved.')
  } catch {
    error.value = tx('Could not save the notification settings.')
  } finally {
    busy.value = false
  }
}

/** Save what is on screen first, so the test uses what the brewer sees. */
async function sendTest() {
  busy.value = true
  message.value = ''
  try {
    if (!(await persist())) return
    const result = await sendTestNotification().catch(showRefusal)
    if (!result) return
    if (result.sent) message.value = tx('Test notification sent. Check your phone.')
    else error.value = tx('The test did not go through: {0}', [result.detail])
    last.value = {
      at: new Date().toISOString(),
      status: result.sent ? 'ok' : 'error',
      detail: result.detail,
    }
  } catch {
    error.value = tx('Could not send the test notification.')
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>
