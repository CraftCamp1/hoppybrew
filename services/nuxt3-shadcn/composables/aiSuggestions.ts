/** The quick suggestions of the AI chat, for the page the user is on. */
import type { AiPage } from '@/composables/useAiChat'
import { tx } from '@/lib/translate'

export interface AiSuggestion {
  label: string
  /** The question. */
  text: string
  /** Needs the user's own words: goes into the box instead of being sent. */
  toFinish?: boolean
}

export function aiSuggestions(page: AiPage | null): AiSuggestion[] {
  const always: AiSuggestion[] = [
    { label: tx('Create a new recipe'), text: tx('Create a new recipe: '), toFinish: true },
    { label: tx('What can I brew with my stock'), text: tx('What can I brew with what I have in stock?') },
    { label: tx('Brewing basics'), text: tx('Explain the basics of brewing, step by step.') },
  ]
  if (page?.kind === 'recipe') {
    return [
      { label: tx('Modify this recipe'), text: tx('Change this recipe: '), toFinish: true },
      { label: tx('Review this recipe'), text: tx('What do you think of this recipe? Does it fit its style?') },
      ...always,
    ]
  }
  if (page?.kind === 'batch') {
    return [
      { label: tx('How is this batch doing'), text: tx('How is this batch doing?') },
      { label: tx('What is the next step'), text: tx('What is the next step for this batch, and when?') },
      ...always,
    ]
  }
  return always
}
