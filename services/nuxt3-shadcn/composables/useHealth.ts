/**
 * The API's health check, for the connection indicator.
 *
 * `useApiConfig().checkHealth()` answers the same question as a boolean and
 * logs its own failure; the indicator needs the failure itself (to count
 * retries and log why), so it calls this instead (#5). Same request as the
 * indicator always sent.
 */
import { sendApiRequest } from '@/composables/useApi'

export const useHealth = () => {
  const { buildUrl } = useApiConfig()

  /**
   * Resolves when `/health` answers 2xx. Rejects with an `ApiError` on any
   * other status, and with fetch's own error when there is no answer.
   */
  const pingHealth = async () => {
    await sendApiRequest(buildUrl('/health'), {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
    })
  }

  return { pingHealth }
}
