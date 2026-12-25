<template>
  <DialogRoot :open="open && enabled" :modal="!beside" @update:open="open = $event">
    <DialogPortal>
      <!--
        Beside the page on a desktop, where the page stays usable (not modal);
        over it on a tablet and the whole screen on a phone. Under the app's
        dialogs (z-50), so one opened from the page is not covered by it.
      -->
      <DialogContent
        ref="panel"
        class="fixed inset-y-0 right-0 z-40 flex h-[100dvh] w-full flex-col border-border bg-background shadow-lg focus:outline-none sm:w-[26rem] sm:border-l"
        data-testid="ai-panel"
        @open-auto-focus="onOpen"
        @close-auto-focus="returnFocus"
        @interact-outside="onOutside"
        @escape-key-down="onEscape"
      >
        <header class="flex items-center gap-1 border-b border-border py-1 pl-4 pr-2">
          <DialogTitle class="flex-1 font-semibold">{{ showHistory ? 'Your chats' : 'AI chat' }}</DialogTitle>
          <Button
            variant="ghost" size="icon" aria-label="New chat" title="New chat" :disabled="busy"
            data-testid="ai-new-chat" @click="startNew"
          >
            <Icon name="lucide:plus" class="h-5 w-5" />
          </Button>
          <Button
            variant="ghost" size="icon" :aria-label="showHistory ? 'Back to the chat' : 'Your chats'"
            :title="showHistory ? 'Back to the chat' : 'Your chats'" data-testid="ai-history-toggle"
            @click="showHistory = !showHistory"
          >
            <Icon :name="showHistory ? 'lucide:arrow-left' : 'lucide:history'" class="h-5 w-5" />
          </Button>
          <DialogClose as-child>
            <Button variant="ghost" size="icon" aria-label="Close the AI chat" data-testid="ai-close">
              <Icon name="lucide:x" class="h-5 w-5" />
            </Button>
          </DialogClose>
        </header>
        <DialogDescription class="sr-only">
          Ask about brewing, your recipes and your batches. Nothing is changed unless you accept it.
        </DialogDescription>

        <div ref="scroller" class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4" tabindex="-1" @scroll="onScroll">
          <AiHistory v-if="showHistory" @open="openFromHistory" />
          <template v-else>
            <p v-if="loadingChat" class="text-sm text-muted-foreground">Loading…</p>
            <div v-else-if="!messages.length" class="space-y-4" data-testid="ai-empty">
              <p class="text-sm text-muted-foreground">
                Ask about brewing, your recipes, your batches, your stock or your Tasting Journal. The AI can suggest a recipe
                or a change to one; nothing is saved unless you accept it.
              </p>
              <div class="flex flex-col items-start gap-2">
                <Button
                  v-for="suggestion in suggestions" :key="suggestion.label" variant="outline" size="sm"
                  data-testid="ai-suggestion" @click="applySuggestion(suggestion)"
                >
                  {{ suggestion.label }}
                </Button>
              </div>
            </div>
            <div v-else class="space-y-6" data-testid="ai-messages">
              <AiMessageItem
                v-for="(message, index) in messages" :key="message.id" :message="message"
                :writing="busy && index === messages.length - 1" :activity="activity"
              />
            </div>
          </template>
        </div>

        <!-- Said once each, not letter by letter as the answer streams in. -->
        <p class="sr-only" role="status" data-testid="ai-status">{{ spoken }}</p>

        <form v-if="!showHistory" class="space-y-2 border-t border-border p-3" @submit.prevent="submit">
          <p v-if="error" class="text-sm text-destructive" role="alert" data-testid="ai-error">{{ error }}</p>
          <div v-if="page" class="flex items-center gap-2 text-xs">
            <input
              id="ai-include-page" v-model="includePage" type="checkbox"
              class="h-4 w-4 shrink-0 rounded pointer-coarse:h-5 pointer-coarse:w-5" data-testid="ai-include-page"
            >
            <label for="ai-include-page" class="min-w-0 truncate pointer-coarse:py-2.5" data-testid="ai-page">
              Look at the {{ page.kind }} {{ page.name }}
            </label>
          </div>
          <div class="flex items-end gap-2">
            <Textarea
              ref="box" v-model="draft" aria-label="Your question" placeholder="Ask a question"
              class="max-h-40 min-h-11 resize-none text-base sm:text-sm" rows="2" maxlength="4000"
              data-testid="ai-input" @keydown="onKey"
            />
            <Button
              v-if="busy" type="button" variant="outline" size="icon" class="shrink-0" aria-label="Stop"
              title="Stop" :disabled="stopping" data-testid="ai-stop" @click="stop"
            >
              <Icon name="lucide:square" class="h-4 w-4" />
            </Button>
            <Button
              v-else type="submit" size="icon" class="shrink-0" aria-label="Send" title="Send"
              :disabled="!draft.trim()" data-testid="ai-send"
            >
              <Icon name="lucide:send" class="h-4 w-4" />
            </Button>
          </div>
          <p class="text-xs text-muted-foreground" data-testid="ai-footnote">
            Your question and the data it needs go to {{ status.provider }}. The AI can be wrong.
            {{ status.used_today ?? 0 }} of {{ status.daily_limit }} questions today.
          </p>
        </form>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<script setup lang="ts">
/**
 * The AI chat's side panel (docs/ai-chat.md). Mounted once, in `app.vue`; its
 * state is in `useAiChat`, so it can close while an answer is being written.
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import {
  DialogClose, DialogContent, DialogDescription, DialogPortal, DialogRoot, DialogTitle,
} from 'radix-vue'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import AiHistory from '@/components/ai/AiHistory.vue'
import AiMessageItem from '@/components/ai/AiMessageItem.vue'
import { aiSuggestions, type AiSuggestion } from '@/composables/aiSuggestions'
import { useAiChat } from '@/composables/useAiChat'
import { useDialogFocusReturn } from '@/composables/useDialogFocusReturn'
import { tx } from '@/lib/translate'

const {
  enabled, open, status, messages, busy, stopping, activity, error, loadingChat, draft, page, includePage,
  send, stop, newChat, openChat,
} = useAiChat()

const beside = useMediaQuery('(min-width: 1024px)')
const coarse = useMediaQuery('(pointer: coarse)')
const showHistory = ref(false)
const box = ref<{ $el: HTMLTextAreaElement } | null>(null)
const panel = ref<{ $el: HTMLElement } | null>(null)
const scroller = ref<HTMLElement | null>(null)
const suggestions = computed(() => aiSuggestions(page.value))

const spoken = computed(() => {
  if (busy.value) return activity.value || tx('Writing the answer')
  const last = messages.value[messages.value.length - 1]
  if (last?.role !== 'assistant') return ''
  // An error is announced where it is shown.
  return { complete: tx('The answer is complete'), stopped: tx('The answer was stopped'), error: '' }[last.status]
})

// -- opening and closing ----------------------------------------------------

const { rememberOpener, returnFocus } = useDialogFocusReturn()
watch(open, (isOpen) => {
  if (isOpen) rememberOpener()
}, { flush: 'sync' })

function focusBox() {
  nextTick(() => box.value?.$el.focus())
}

function onOpen(event: Event) {
  event.preventDefault()
  // Not on a phone, where it would bring up the keyboard over the suggestions.
  if (coarse.value) panel.value?.$el.focus?.()
  else focusBox()
  toEnd()
}

/** Using the page beside the panel does not close it. */
function onOutside(event: Event) {
  if (beside.value) event.preventDefault()
}

/** Escape closes the panel from inside it, not from a box on the page. */
function onEscape(event: Event) {
  if (beside.value && !panel.value?.$el.contains?.(document.activeElement)) event.preventDefault()
}

// On a phone the panel covers the page a link in it leads to.
const route = useRoute()
watch(() => route.path, () => {
  if (!beside.value) open.value = false
})

// -- the conversation ---------------------------------------------------------

function submit() {
  if (busy.value) return
  const text = draft.value
  if (!text.trim()) return
  draft.value = ''
  following = true
  send(text)
}

function onKey(event: KeyboardEvent) {
  // With a touch keyboard Enter makes a new line; the button sends.
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || coarse.value) return
  event.preventDefault()
  submit()
}

function applySuggestion(suggestion: AiSuggestion) {
  if (suggestion.toFinish) {
    draft.value = suggestion.text
    focusBox()
  } else {
    send(suggestion.text)
  }
}

function startNew() {
  newChat()
  showHistory.value = false
  if (!coarse.value) focusBox()
}

async function openFromHistory(id: number) {
  showHistory.value = false
  following = true
  await openChat(id)
  toEnd()
}

// Follow the answer down, unless the reader has scrolled up to read.
let following = true
function onScroll() {
  const el = scroller.value
  if (el) following = el.scrollHeight - el.scrollTop - el.clientHeight < 60
}
function toEnd() {
  nextTick(() => {
    const el = scroller.value
    if (el && following && !showHistory.value) el.scrollTop = el.scrollHeight
  })
}
watch(messages, toEnd, { deep: true })
</script>
