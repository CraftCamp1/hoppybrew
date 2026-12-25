<template>
  <Card data-testid="ai-settings">
    <CardHeader>
      <CardTitle>AI chat</CardTitle>
      <CardDescription>
        Optional. A chat that knows your recipes, batches and stock, through an AI account of your own
        or a model on your own computer. Off until you set it up here.
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-5">
      <p v-if="loading" class="text-sm text-muted-foreground">Loading…</p>
      <template v-else-if="saved">
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div class="space-y-2">
            <Label for="ai-provider">Provider</Label>
            <select
              id="ai-provider" v-model="form.provider" data-testid="ai-provider"
              class="h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 text-sm"
              @change="providerChanged"
            >
              <option value="">Choose one</option>
              <option v-for="choice in saved.providers" :key="choice.key" :value="choice.key">
                {{ choice.recommended ? `${choice.label} (recommended)` : choice.label }}
              </option>
            </select>
            <p v-if="!form.provider" class="text-xs text-muted-foreground" data-testid="ai-recommendation">
              No preference? We suggest Mistral: a European company, with one model for the chat and
              for reading photos.
            </p>
          </div>
          <div v-if="form.provider === 'compatible'" class="space-y-2">
            <Label for="ai-address">Address</Label>
            <Input
              id="ai-address" v-model="form.base_url" class="h-11 font-mono text-sm" autocomplete="off"
              placeholder="http://192.168.1.10:11434/v1" aria-describedby="ai-address-help" data-testid="ai-address"
            />
            <p id="ai-address-help" class="text-xs text-muted-foreground">
              For Ollama, LM Studio, OpenRouter and others. HoppyBrew runs in a container, so
              "localhost" is not your computer: use its address on your network.
            </p>
          </div>
        </div>

        <div v-if="form.provider === 'mistral'" class="rounded-md border border-border p-3 text-sm" data-testid="ai-mistral-setup">
          <ol class="list-decimal space-y-1 pl-5">
            <li>
              In the
              <a href="https://admin.mistral.ai" target="_blank" rel="noopener" class="underline">Mistral admin panel</a>,
              add credit under Billing, then switch on pay-as-you-go under Subscription. The free plan does not
              include this kind of use, and may not list the newest models.
            </li>
            <li>
              There, under Privacy, switch off the use of your data to improve their models, if you do not
              want that. It may be on until you do.
            </li>
            <li>
              Make a key under
              <a href="https://console.mistral.ai/api-keys" target="_blank" rel="noopener" class="underline">API keys</a>
              and paste it here.
            </li>
          </ol>
        </div>

        <!-- Write-only: a saved key is never sent back, only its last characters. -->
        <div v-if="form.provider" class="space-y-2">
          <Label for="ai-key">Key</Label>
          <p v-if="saved.key_from_environment && !moved" class="text-sm" data-testid="ai-key-environment">
            The key comes from HOPPYBREW_AI_KEY on the server
            (<span class="font-mono">{{ saved.key_hint }}</span>). A key typed here is not used.
          </p>
          <template v-else>
            <p v-if="saved.has_key && moved" class="text-xs text-warn" data-testid="ai-key-moved">
              The saved key was entered for another provider or address. Saving removes it.
            </p>
            <p v-else-if="saved.has_key" class="text-xs text-muted-foreground" data-testid="ai-key-set">
              A key is saved (<span class="font-mono">{{ saved.key_hint }}</span>). Leave the box empty to
              keep it.
            </p>
            <Input
              id="ai-key" v-model="keyInput" type="password" autocomplete="off" class="h-11 font-mono text-sm"
              :disabled="clearKey" :placeholder="keyPlaceholder" data-testid="ai-key"
            />
            <div v-if="saved.has_key && !moved" class="flex items-center space-x-2">
              <input
                id="ai-clear-key" v-model="clearKey" type="checkbox"
                class="rounded pointer-coarse:h-5 pointer-coarse:w-5" data-testid="ai-clear-key"
              >
              <Label for="ai-clear-key" class="pointer-coarse:py-3.5">Remove the saved key</Label>
            </div>
            <p v-if="saved.environment_key_unused" class="text-xs text-muted-foreground" data-testid="ai-key-unused">
              HOPPYBREW_AI_KEY is set on the server but not for this provider or address, so it is not
              used. HOPPYBREW_AI_KEY_FOR says which one it is for.
            </p>
          </template>
        </div>

        <div v-if="form.provider" class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div class="space-y-2">
            <Label for="ai-model">Model</Label>
            <div class="flex gap-2">
              <!-- Not a <datalist>: that only offers what matches the name already in the box. -->
              <select
                v-if="pickModel" id="ai-model" v-model="form.model" data-testid="ai-model"
                class="h-11 min-w-0 flex-1 rounded-md border border-input bg-card dark:bg-secondary px-3 text-sm"
              >
                <option v-if="!form.model" value="">Choose one</option>
                <option v-for="model in modelChoices" :key="model.id" :value="model.id">
                  {{ model.recommended ? `${model.name} – recommended` : model.name }}
                </option>
              </select>
              <Input
                v-else id="ai-model" v-model="form.model" class="h-11 min-w-0 flex-1 font-mono text-sm" autocomplete="off"
                placeholder="Name of the model" data-testid="ai-model"
              />
              <Button variant="outline" class="h-11 shrink-0" :disabled="!!busy" data-testid="ai-load-models" @click="loadModels">
                {{ busy === 'models' ? 'Loading…' : 'Get list' }}
              </Button>
            </div>
            <p class="text-xs text-muted-foreground" data-testid="ai-models-help">
              {{ models.length
                ? 'What we recommend is first, then the newest. The model must be able to use tools.'
                : 'Get the list from the provider, or type a name. The model must be able to use tools.' }}
            </p>
            <p v-if="notOffered" class="text-xs text-warn" data-testid="ai-model-missing">
              The provider does not list {{ form.model.trim() }} for this key. It may need a paid plan or
              credit first, or it no longer exists.
            </p>
            <Button
              v-if="models.length" variant="link" class="h-11 px-0 sm:h-8" data-testid="ai-model-switch"
              @click="typeModel = !typeModel"
            >
              {{ typeModel ? 'Choose from the list' : 'Type a name instead' }}
            </Button>
          </div>
          <div class="space-y-2">
            <Label for="ai-limit">Questions per person per day</Label>
            <Input
              id="ai-limit" v-model="form.daily_limit" type="number" inputmode="numeric" min="1" max="1000"
              class="h-11 w-32" data-testid="ai-limit"
            />
            <p class="text-xs text-muted-foreground">Applies to every account, yours included.</p>
          </div>
        </div>

        <div class="flex items-center space-x-2">
          <input
            id="ai-enabled" v-model="form.enabled" type="checkbox"
            class="h-4 w-4 rounded pointer-coarse:h-5 pointer-coarse:w-5" data-testid="ai-enabled"
          >
          <Label for="ai-enabled" class="pointer-coarse:py-3.5">Switch the AI chat on for everyone who can sign in</Label>
        </div>

        <div class="space-y-2 rounded-md border border-border p-3 text-sm" data-testid="ai-what-is-sent">
          <p class="font-medium">What is sent, and to whom</p>
          <p>
            Each question goes to {{ destination }}, with what is needed to answer it: the open recipe or
            batch with its readings and notes, and whatever the AI looks up among your recipes, batches, stock,
            ingredients and the Tasting Journal of the person who asks. A photo of a drink goes there only when that
            person asks to have it read, and has agreed to it. Names and email addresses of users, prices, suppliers, orders and device tokens are never sent.
          </p>
          <p v-if="form.provider === 'compatible'">
            If that is a service on the internet, it bills whoever the key belongs to.
          </p>
          <p v-else>The provider bills whoever the key belongs to, for every question anyone here asks.</p>
          <p>
            <a
              href="https://github.com/hoppybrew/hoppybrew/blob/main/docs/ai-chat.md" target="_blank" rel="noopener"
              class="underline"
            >Set-up, costs and limits</a>
          </p>
        </div>

        <p v-if="error" class="text-sm text-destructive" role="alert" data-testid="ai-settings-error">{{ error }}</p>
        <p v-if="message" class="text-sm text-good" role="status" data-testid="ai-settings-message">
          {{ message }}
        </p>

        <div class="flex flex-col gap-3 sm:flex-row">
          <Button class="h-11 sm:h-10" :disabled="!!busy" data-testid="ai-save" @click="save">Save</Button>
          <Button
            variant="outline" class="h-11 sm:h-10" :disabled="!!busy || !form.provider || !form.model.trim()"
            data-testid="ai-test" @click="test"
          >
            {{ busy === 'test' ? 'Testing…' : 'Save and test' }}
          </Button>
        </div>
      </template>
      <p v-else class="text-sm text-destructive" role="alert">{{ error }}</p>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * Settings, AI chat (docs/ai-chat.md): the provider, key, model, limit and
 * switch. For an admin only; the API refuses everybody else.
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAiChat } from '@/composables/useAiChat'
import { useAiSettings, type AiSettingsUpdate } from '@/composables/useAiSettings'
import { errorMessage } from '@/lib/errors'
import type { AiModel, AiSettings } from '@/types/aiChat'
import { tx } from '@/lib/translate'

const { getSettings, saveSettings, listModels, testSettings } = useAiSettings()
const { loadStatus } = useAiChat()

const loading = ref(true)
const busy = ref<'' | 'save' | 'models' | 'test'>('')
const error = ref('')
const message = ref('')
const saved = ref<AiSettings | null>(null)
const models = ref<AiModel[]>([])
const typeModel = ref(false)
const keyInput = ref('')
const clearKey = ref(false)
const form = reactive({
  provider: '',
  base_url: '',
  model: '',
  enabled: false,
  daily_limit: 50 as number | string,
})

const moved = computed(
  () =>
    form.provider !== (saved.value?.provider ?? '') ||
    (form.provider === 'compatible' && form.base_url.trim() !== (saved.value?.base_url ?? ''))
)
const keyPlaceholder = computed(() => {
  if (saved.value?.has_key && !moved.value) return tx('Saved')
  return form.provider === 'compatible' ? tx('Only if the server asks for one') : tx('Paste the key')
})
const pickModel = computed(() => models.value.length > 0 && !typeModel.value)
const notOffered = computed(() => {
  const chosen = form.model.trim()
  return !!chosen && models.value.length > 0 &&
    !models.value.some((m) => m.id === chosen || m.aliases?.includes(chosen))
})
/** The provider's list, with the chosen model in it even when the provider leaves it out. */
const modelChoices = computed<AiModel[]>(() => {
  const chosen = form.model.trim()
  return !chosen || models.value.some((m) => m.id === chosen)
    ? models.value
    : [{ id: chosen, name: notOffered.value ? tx('{0} (not in the list)', [chosen]) : chosen }, ...models.value]
})
const destination = computed(() => {
  if (form.provider === 'compatible') return form.base_url.trim() || tx('the address above')
  const choice = saved.value?.providers.find((p) => p.key === form.provider)
  return choice?.label ?? tx('the provider you choose')
})

function apply(settings: AiSettings) {
  saved.value = settings
  form.provider = settings.provider ?? ''
  form.base_url = settings.base_url ?? ''
  form.model = settings.model ?? ''
  form.enabled = settings.enabled
  form.daily_limit = settings.daily_limit
  keyInput.value = ''
  clearKey.value = false
}

/** Another provider has other models, and another key. */
function providerChanged() {
  form.model = saved.value?.providers.find((p) => p.key === form.provider)?.suggested_model ?? ''
  models.value = []
  keyInput.value = ''
  clearKey.value = false
}

async function persist(enabled = form.enabled) {
  const body: AiSettingsUpdate = {
    provider: form.provider || null,
    model: form.model.trim() || null,
    enabled,
    daily_limit: Number(form.daily_limit),
  }
  if (form.provider === 'compatible') body.base_url = form.base_url.trim()
  if (clearKey.value) body.api_key = ''
  else if (keyInput.value.trim()) body.api_key = keyInput.value.trim()
  apply(await saveSettings(body))
  loadStatus(true)
}

async function run(what: 'save' | 'models' | 'test', work: () => Promise<void>) {
  busy.value = what
  error.value = message.value = ''
  try {
    await work()
  } catch (e) {
    error.value = errorMessage(e, tx('That did not work. Try again.'))
  } finally {
    busy.value = ''
  }
}

const save = () =>
  run('save', async () => {
    await persist()
    message.value = form.enabled
      ? tx('Saved. The AI chat is on.')
      : tx('Saved. The AI chat is off: tick "Switch the AI chat on" and save to use it.')
  })

/** The provider is asked with what is saved, so what is on screen is saved first. */
const loadModels = () =>
  run('models', async () => {
    const wanted = form.enabled
    // Nothing can be switched on before a model is chosen.
    await persist(wanted && !!form.model.trim())
    form.enabled = wanted
    models.value = await listModels()
    typeModel.value = false
    // Another name of a model in the list: the same model, so show it as that one.
    const same = models.value.find((m) => m.aliases?.includes(form.model.trim()))
    if (same) form.model = same.id
    if (!models.value.length) error.value = tx('The provider lists no models. Type the name of one.')
  })

const test = () =>
  run('test', async () => {
    await persist()
    const result = await testSettings()
    if (result.ok) message.value = `${result.message} (${result.seconds < 1 ? tx('under 1') : result.seconds} s)`
    else error.value = result.detail ? tx('{0} It said: {1}', [result.message, result.detail]) : result.message
  })

onMounted(async () => {
  try {
    const settings = await getSettings()
    // A server that is older than this page, say.
    if (!Array.isArray(settings?.providers)) throw new Error(tx('The AI settings could not be read.'))
    apply(settings)
  } catch (e) {
    error.value = errorMessage(e, tx('The AI settings could not be loaded.'))
  } finally {
    loading.value = false
  }
})
</script>
