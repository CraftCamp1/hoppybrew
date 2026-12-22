/** The admin's side of the AI chat: `api/endpoints/ai_admin.py`. */
import { requestApiJson } from '@/composables/useApi'
import type { AiModel, AiSettings, AiTestResult } from '@/types/aiChat'

/** What the card sends. The key only when one is typed, or "" to remove it. */
export interface AiSettingsUpdate {
  provider?: string | null
  base_url?: string | null
  api_key?: string
  model?: string | null
  enabled?: boolean
  daily_limit?: number
}

export function useAiSettings() {
  const { buildUrl } = useApiConfig()
  return {
    getSettings: () => requestApiJson<AiSettings>(buildUrl('/ai/admin/settings')),
    saveSettings: (body: AiSettingsUpdate) =>
      requestApiJson<AiSettings>(buildUrl('/ai/admin/settings'), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    listModels: () => requestApiJson<AiModel[]>(buildUrl('/ai/admin/models')),
    testSettings: () =>
      requestApiJson<AiTestResult>(buildUrl('/ai/admin/test'), { method: 'POST' }),
  }
}
