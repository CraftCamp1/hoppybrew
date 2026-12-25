<template>
  <!-- A question -->
  <div v-if="message.role === 'user'" class="ml-8 space-y-1" data-testid="ai-question">
    <p class="sr-only">You asked:</p>
    <p class="whitespace-pre-line break-words rounded-lg bg-accent px-3 py-2 text-sm">{{ message.text }}</p>
    <p v-if="message.context" class="text-right text-xs text-muted-foreground">
      with the {{ message.context.kind }} {{ message.context.name }}
    </p>
  </div>

  <!-- An answer -->
  <div v-else class="space-y-3 text-sm" :aria-busy="writing" data-testid="ai-answer">
    <p class="sr-only">Answer:</p>
    <p v-if="message.tools.length" class="flex gap-1.5 text-xs text-muted-foreground">
      <Icon name="lucide:search" class="mt-0.5 h-3 w-3 shrink-0" />
      <span class="min-w-0">{{ message.tools.join(', ') }}</span>
    </p>
    <AiText v-if="message.text" :text="message.text" />
    <AiProposalCard v-for="proposal in message.proposals" :key="proposal.id" :proposal="proposal" />
    <p v-if="writing && activity" class="flex items-center gap-2 text-muted-foreground" data-testid="ai-activity">
      <Icon name="lucide:loader-2" class="h-4 w-4 animate-spin" />
      {{ activity }}…
    </p>
    <p v-if="message.status === 'stopped'" class="text-xs text-muted-foreground">Stopped.</p>
    <p
      v-if="message.notice"
      class="flex gap-2 rounded-md border border-border p-2"
      :class="message.status === 'error' ? 'text-destructive' : 'text-muted-foreground'"
      :role="message.status === 'error' ? 'alert' : undefined"
      data-testid="ai-notice"
    >
      <Icon name="lucide:alert-circle" class="mt-0.5 h-4 w-4 shrink-0" />
      <span class="min-w-0">{{ message.notice.message }}</span>
    </p>
    <p v-if="usage" class="text-xs text-muted-foreground" data-testid="ai-usage">{{ usage }}</p>
  </div>
</template>

<script setup lang="ts">
/** One question or one answer of the AI chat. */
import { computed } from 'vue'
import AiText from '@/components/ai/AiText'
import AiProposalCard from '@/components/ai/AiProposalCard.vue'
import type { AiMessage } from '@/types/aiChat'
import { uiLocale, tx } from '@/lib/translate'

const props = defineProps<{
  message: AiMessage
  /** This answer is being written right now. */
  writing?: boolean
  activity?: string
}>()

const count = new Intl.NumberFormat(uiLocale('en'))
const usage = computed(() => {
  const { input_tokens: read, output_tokens: wrote, model } = props.message
  if (read == null && wrote == null) return ''
  return [
    tx('{0} tokens read, {1} written', [count.format(read ?? 0), count.format(wrote ?? 0)]),
    model,
  ].filter(Boolean).join(' · ')
})
</script>
