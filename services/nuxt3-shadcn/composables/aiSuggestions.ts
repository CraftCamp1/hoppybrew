/** The quick suggestions of the AI chat, for the page the user is on. */
import type { AiPage } from '@/composables/useAiChat'

export interface AiSuggestion {
  label: string
  /** The question. */
  text: string
  /** Needs the user's own words: goes into the box instead of being sent. */
  toFinish?: boolean
}

export function aiSuggestions(page: AiPage | null): AiSuggestion[] {
  const always: AiSuggestion[] = [
    { label: 'Create a new recipe', text: 'Create a new recipe: ', toFinish: true },
    { label: 'What can I brew with my stock', text: 'What can I brew with what I have in stock?' },
    { label: 'Brewing basics', text: 'Explain the basics of brewing, step by step.' },
  ]
  if (page?.kind === 'recipe') {
    return [
      { label: 'Modify this recipe', text: 'Change this recipe: ', toFinish: true },
      { label: 'Review this recipe', text: 'What do you think of this recipe? Does it fit its style?' },
      ...always,
    ]
  }
  if (page?.kind === 'batch') {
    return [
      { label: 'How is this batch doing', text: 'How is this batch doing?' },
      { label: 'What is the next step', text: 'What is the next step for this batch, and when?' },
      ...always,
    ]
  }
  return always
}
