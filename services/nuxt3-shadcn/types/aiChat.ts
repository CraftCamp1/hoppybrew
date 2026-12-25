/**
 * The AI chat (docs/ai-chat.md) as the API answers it:
 * `services/backend/api/endpoints/ai_chat.py` and `ai_admin.py`.
 */

export interface AiStatus {
  enabled: boolean
  provider?: string
  model?: string
  daily_limit?: number
  used_today?: number
  /** This person agreed that their journal photos go to `provider`. */
  photos_agreed?: boolean
}

export interface AiPageRef {
  kind: 'recipe' | 'batch'
  id: number
  name?: string | null
}

export interface AiFigures {
  og: number | null
  fg: number | null
  abv: number | null
  ibu: number | null
  colour_ebc: number | null
}

export interface AiChange {
  group: string
  label: string
  before: string | null
  after: string | null
  kind: 'added' | 'removed' | 'changed'
}

export interface AiProposal {
  id: number
  /** `batch`: the profiles of batch `batch_id`. */
  kind: 'new' | 'change' | 'batch'
  status: 'open' | 'accepted' | 'dismissed' | 'replaced'
  recipe_id: number | null
  saved_recipe_id: number | null
  batch_id?: number | null
  stale: boolean
  name: string
  beverage_type: string
  reason: string
  figures: { before: AiFigures | null; after: Partial<AiFigures> }
  changes: AiChange[]
  facts: { label: string; text: string }[]
  ingredients: { group: string; label: string; text: string }[]
  warnings: string[]
}

export interface AiNotice {
  code: string
  message: string
}

export interface AiMessage {
  id: number
  role: 'user' | 'assistant'
  text: string
  status: 'complete' | 'stopped' | 'error'
  created_at?: string
  context?: AiPageRef | null
  tools: string[]
  notice?: AiNotice | null
  model?: string | null
  input_tokens?: number | null
  output_tokens?: number | null
  proposals: AiProposal[]
}

export interface AiChatSummary {
  id: number
  title: string
  updated_at: string
}

export interface AiChatDetail extends AiChatSummary {
  messages: AiMessage[]
}

/** One event of the answer's stream. */
export type AiEvent =
  | { type: 'start'; chat_id: number; title: string }
  | { type: 'text'; delta: string }
  | { type: 'tool'; label: string }
  | { type: 'proposal'; proposal: AiProposal }
  | { type: 'error'; code: string; message: string }
  | { type: 'done'; message: AiMessage | null }

export interface AiSettings {
  provider: string | null
  base_url: string | null
  model: string | null
  enabled: boolean
  daily_limit: number
  has_key: boolean
  key_hint: string | null
  key_from_environment: boolean
  environment_key_unused: boolean
  /** `suggested_model` is filled in when the provider is chosen. */
  providers: { key: string; label: string; recommended?: boolean; suggested_model?: string | null }[]
}

export interface AiModel {
  id: string
  name: string
  /** The provider's other names for the same model. */
  aliases?: string[]
  released?: string | null
  recommended?: boolean
}

export interface AiTestResult {
  ok: boolean
  message: string
  detail: string | null
  seconds: number
}
