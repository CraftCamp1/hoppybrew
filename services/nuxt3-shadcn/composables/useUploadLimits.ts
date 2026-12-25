/**
 * The server's request size caps, so an upload screen can refuse a file that
 * is too large before sending it (#554).
 *
 * Without them the browser sent a file of any size and only learnt from the
 * 413 that it was too large -- after uploading all of it. The numbers come
 * from `GET /api/upload-limits`, which reads the same settings the backend
 * enforces (`utils/upload_limits.py`), env overrides included. They are read
 * once per page load and shared by every screen.
 *
 * The check is a convenience, never the guard: when the limits cannot be read
 * (offline, an older backend) it says nothing and the upload goes ahead, and
 * the server still answers 413 past its cap.
 */
import { requestApiJson } from '@/composables/useApi'
import { tx } from '@/lib/translate'

/** Every size in bytes, as `GET /api/upload-limits` sends them. */
export interface UploadLimits {
  /** Recipe photo, recipe and order attachments. */
  attachment: number
  /** BeerXML and references imports. */
  xml_import: number
  brewfather_import: number
  /** Supplier product CSV/JSON imports, and their row cap. */
  supplier_import: number
  supplier_import_rows: number
  /** Any other request body (JSON). */
  json_body: number
  /** The beer-style and ingredient-substitute bulk imports. */
  bulk_import_json: number
}

/**
 * Which cap a file is sent under. `bulk_import_json` is the beer-style CSV
 * import: the browser parses the file and sends it as JSON, so the file's
 * own size is only a first check (`requestSizeRefusal` checks what is sent).
 */
export type UploadKind =
  | 'attachment'
  | 'xml_import'
  | 'brewfather_import'
  | 'supplier_import'
  | 'bulk_import_json'

const LIMIT_KEYS: (keyof UploadLimits)[] = [
  'attachment',
  'xml_import',
  'brewfather_import',
  'supplier_import',
  'supplier_import_rows',
  'json_body',
  'bulk_import_json',
]

const MEGABYTE = 1024 * 1024

/**
 * `bytes` in MB the way the backend writes it in its 413 (Python's `:g`: six
 * significant digits, no trailing zeros), so both say "20 MB".
 */
export const formatMegabytes = (bytes: number): string =>
  `${Number((bytes / MEGABYTE).toPrecision(6))} MB`

/**
 * The sentence for a file past `limit`: word for word the backend's own 413
 * (`too_large` in utils/upload_limits.py), which `uploadRefusalMessage` shows
 * when the server refuses one.
 */
export const fileTooLargeMessage = (limit: number): string =>
  tx('File too large. The maximum size is {0}.', [formatMegabytes(limit)])

/**
 * Why a file of `size` bytes cannot be sent under `limit`, or `null` when it
 * can -- or when the limit is not known, so the server decides.
 */
export const uploadSizeRefusal = (
  size: number,
  limit: number | null | undefined
): string | null =>
  typeof limit === 'number' && limit > 0 && size > limit
    ? fileTooLargeMessage(limit)
    : null

/**
 * The sentence for a JSON request body past `limit`: word for word the
 * backend's own 413 for one (`body_too_large` in utils/upload_limits.py).
 */
export const requestTooLargeMessage = (limit: number): string =>
  tx('Request too large. The maximum size is {0}.', [formatMegabytes(limit)])

/**
 * Why `body` cannot be sent as JSON under `limit`, or `null` when it can --
 * or when the limit is not known. Counts the UTF-8 bytes the request carries.
 */
export const requestSizeRefusal = (
  body: unknown,
  limit: number | null | undefined
): string | null =>
  typeof limit === 'number' &&
  limit > 0 &&
  new TextEncoder().encode(JSON.stringify(body)).length > limit
    ? requestTooLargeMessage(limit)
    : null

const isUploadLimits = (value: unknown): value is UploadLimits =>
  !!value &&
  typeof value === 'object' &&
  LIMIT_KEYS.every(
    (key) => typeof (value as Record<string, unknown>)[key] === 'number'
  )

/** The one request per page load; cleared again when it fails. */
let pending: Promise<UploadLimits | null> | null = null

/** Forget the limits read so far (for tests). */
export const resetUploadLimits = () => {
  pending = null
}

export const useUploadLimits = () => {
  const { buildUrl } = useApiConfig()

  /**
   * The server's limits, or `null` when they cannot be read. Never rejects;
   * a failure is not remembered, so the next upload asks again.
   */
  const fetchUploadLimits = (): Promise<UploadLimits | null> => {
    if (!pending) {
      pending = requestApiJson<unknown>(buildUrl('/upload-limits'))
        .then((body) => (isUploadLimits(body) ? body : null))
        .catch((): null => null)
        .then((limits) => {
          if (!limits) pending = null
          return limits
        })
    }
    return pending
  }

  /**
   * Why `file` cannot be uploaded as `kind`, or `null` to go ahead.
   *
   *   const refusal = await checkUploadSize(file, 'xml_import')
   *   if (refusal) { error.value = refusal; return }
   */
  const checkUploadSize = async (
    file: { size: number },
    kind: UploadKind
  ): Promise<string | null> =>
    uploadSizeRefusal(file.size, (await fetchUploadLimits())?.[kind])

  return { fetchUploadLimits, checkUploadSize }
}
