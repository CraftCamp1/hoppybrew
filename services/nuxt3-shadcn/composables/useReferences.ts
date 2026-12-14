/**
 * The references library's XML export and import.
 *
 * Moved out of the export/import dialogs (#5) with the requests unchanged.
 * Both reject with an `ApiError` (see `useApi.ts`) on a non-2xx answer and with
 * fetch's own error when there is no answer.
 */
import { sendApiRequest } from '@/composables/useApi'

export const useReferences = () => {
  const { buildUrl } = useApiConfig()

  /** Every reference as one XML document, for the browser to download. */
  const exportReferencesXml = async (): Promise<Blob> => {
    const response = await sendApiRequest(buildUrl('/references/export'), {
      method: 'GET',
      headers: {
        Accept: 'application/xml',
      },
    })
    return await response.blob()
  }

  /**
   * Upload a references XML file. Multipart, so no Content-Type header: the
   * browser writes the boundary itself.
   */
  const importReferencesXml = async (file: Blob) => {
    const formData = new FormData()
    formData.append('file', file)
    await sendApiRequest(buildUrl('/references/import'), {
      method: 'POST',
      body: formData,
    })
  }

  return { exportReferencesXml, importReferencesXml }
}
