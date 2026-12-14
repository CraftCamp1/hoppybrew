/**
 * Per-user ntfy notification settings, a test notification, and passing a
 * brew-day alarm on to the brewer's phone.
 *
 * Moved out of `components/settings/NotificationsCard.vue` and
 * `components/batch/BrewDayWorkflow.vue` (#5) with the requests unchanged. Each rejects with an `ApiError` (see `useApi.ts`) on a
 * non-2xx answer and with fetch's own error when there is no answer.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'

export const useNotifications = () => {
  const { buildUrl } = useApiConfig()

  /** The signed-in user's settings. */
  const getNotificationSettings = async <T = unknown>() =>
    await requestApiJson<T>(buildUrl('/notifications/settings'))

  /** Save the settings. Resolves them as stored. */
  const saveNotificationSettings = async <T = unknown>(
    body: Record<string, unknown>
  ) =>
    await requestApiJson<T>(buildUrl('/notifications/settings'), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(body),
    })

  /** Send a test notification with the saved settings. */
  const sendTestNotification = async () =>
    await requestApiJson<{ sent: boolean; detail: string }>(
      buildUrl('/notifications/test'),
      {
        method: 'POST',
        headers: { Accept: 'application/json' },
      }
    )

  /**
   * Pass a brew-day timer alarm on to the brewer's ntfy server. The backend
   * decides whether to send it (not configured, event switched off) and sends
   * each `key` once per `run`. The answer's body is not read.
   */
  const relayBrewAlarm = async (
    batchId: number | string,
    alarm: { key: string; title: string; body: string; run: string | null }
  ) => {
    await sendApiRequest(buildUrl(`/batches/${batchId}/notifications/alarm`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(alarm),
    })
  }

  return {
    getNotificationSettings,
    saveNotificationSettings,
    sendTestNotification,
    relayBrewAlarm,
  }
}

