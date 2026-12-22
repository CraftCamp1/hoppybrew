<template>
  <button
    v-if="enabled"
    type="button"
    :class="
      bar
        ? 'flex items-center justify-center h-10 w-10 rounded-md hover:bg-accent'
        : [
          'flex w-full items-center gap-3 text-sm rounded-md transition-colors pointer-coarse:min-h-10 text-muted-foreground hover:bg-accent hover:text-accent-foreground',
          rail ? 'justify-center px-0 py-1.5' : 'px-3 py-2',
        ]
    "
    :aria-label="bar || rail ? 'AI chat' : undefined"
    :title="rail ? 'AI chat' : undefined"
    :aria-expanded="open"
    aria-haspopup="dialog"
    :data-testid="bar ? 'ai-chat-bar-button' : 'ai-chat-button'"
    @click="open = !open"
  >
    <Icon name="lucide:message-circle" :class="bar ? 'w-6 h-6' : 'w-4 h-4 shrink-0'" />
    <span v-if="!bar && !rail" class="truncate">AI chat</span>
  </button>
</template>

<script setup lang="ts">
/**
 * Opens the AI chat: in the phone's bar (`bar`) and in the desktop sidebar.
 * While the chat is off it is nothing at all: no button and no gap.
 */
import { computed, inject, type Ref } from 'vue'
import { useAiChat } from '@/composables/useAiChat'

defineProps<{ bar?: boolean }>()

const { enabled, open } = useAiChat()
const railRef = inject<Ref<boolean> | undefined>('sidebarRail', undefined)
const rail = computed(() => railRef?.value ?? false)
</script>
