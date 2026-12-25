<template>
  <div class="space-y-3 text-sm" data-testid="ai-history">
    <p v-if="loading" class="text-muted-foreground">Loading…</p>
    <p v-else-if="!chats.length && !error" class="text-muted-foreground">No chats yet.</p>
    <p v-if="error" class="text-destructive" role="alert">{{ error }}</p>
    <ul v-if="chats.length" class="divide-y divide-border">
      <li v-for="chat in chats" :key="chat.id" class="flex items-center gap-1">
        <button
          type="button"
          class="min-w-0 flex-1 rounded-md px-2 py-2 text-left hover:bg-accent disabled:opacity-50"
          :disabled="busy"
          data-testid="ai-history-open"
          @click="emit('open', chat.id)"
        >
          <span class="block truncate">{{ chat.title }}</span>
          <span class="block text-xs text-muted-foreground">{{ formatDateTime(chat.updated_at) }}</span>
        </button>
        <Button
          variant="ghost"
          size="icon"
          class="shrink-0"
          :aria-label="`Delete the chat ${chat.title}`"
          data-testid="ai-history-delete"
          @click="remove(chat)"
        >
          <Icon name="lucide:trash-2" class="h-4 w-4" />
        </Button>
      </li>
    </ul>
    <Button
      v-if="chats.length"
      variant="outline"
      size="sm"
      data-testid="ai-history-delete-all"
      @click="removeAll"
    >
      Delete all chats
    </Button>
    <p class="text-xs text-muted-foreground">
      Your chats are kept on this HoppyBrew server and only you can read them here.
    </p>
    <ConfirmDialog ref="confirmDialog" />
  </div>
</template>

<script setup lang="ts">
/** The user's own chats on this server: open one, delete one, delete all. */
import { onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useAiChat } from '@/composables/useAiChat'
import { formatDateTime } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import type { AiChatSummary } from '@/types/aiChat'
import { tx } from '@/lib/translate'

const emit = defineEmits<{ open: [id: number] }>()

const { listChats, deleteChat, deleteAllChats, busy } = useAiChat()
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
const chats = ref<AiChatSummary[]>([])
const loading = ref(true)
const error = ref('')

async function load() {
  try {
    chats.value = await listChats()
  } catch (e) {
    error.value = errorMessage(e, tx('The chats could not be loaded.'))
  } finally {
    loading.value = false
  }
}

async function attempt(work: () => Promise<void>) {
  error.value = ''
  try {
    await work()
  } catch (e) {
    error.value = errorMessage(e, tx('That did not work. Try again.'))
  }
  await load()
}

async function remove(chat: AiChatSummary) {
  const sure = await confirmDialog.value?.ask({
    title: tx('Delete this chat?'),
    description: chat.title,
    confirmLabel: tx('Delete'),
    destructive: true,
  })
  if (sure) await attempt(() => deleteChat(chat.id))
}

async function removeAll() {
  const sure = await confirmDialog.value?.ask({
    title: tx('Delete all your chats?'),
    description: tx('Recipes you saved from them stay.'),
    confirmLabel: tx('Delete all'),
    destructive: true,
  })
  if (sure) await attempt(deleteAllChats)
}

onMounted(load)
</script>
