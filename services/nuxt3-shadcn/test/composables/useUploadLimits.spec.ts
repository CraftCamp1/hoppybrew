/**
 * The server's size caps, read before an upload (#554).
 *
 * The browser used to send a file of any size and learn from the 413 that it
 * was too large. `useUploadLimits` reads the caps from `GET /upload-limits`
 * once and says, in the backend's own words, why a file cannot go.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  fileTooLargeMessage,
  formatMegabytes,
  resetUploadLimits,
  uploadSizeRefusal,
  useUploadLimits,
  type UploadKind,
} from '@/composables/useUploadLimits'

const MB = 1024 * 1024

const LIMITS = {
  attachment: 20 * MB,
  xml_import: 10 * MB,
  brewfather_import: 20 * MB,
  supplier_import: 5 * MB,
  supplier_import_rows: 10000,
  json_body: MB,
  bulk_import_json: 10 * MB,
}

const answerWith = (...answers: { status: number; body: unknown }[]) => {
  const fetch = vi.fn()
  for (const { status, body } of answers) {
    fetch.mockImplementationOnce(async () => ({
      ok: status >= 200 && status < 300,
      status,
      statusText: '',
      json: async () => body,
    }))
  }
  vi.stubGlobal('fetch', fetch)
  return fetch
}

beforeEach(() => {
  resetUploadLimits()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('the refusal wording', () => {
  it("is the backend's 413 sentence, megabytes and all", () => {
    // utils/upload_limits.py: f"File too large. The maximum size is {mb:g} MB."
    expect(fileTooLargeMessage(20 * MB)).toBe('File too large. The maximum size is 20 MB.')
    expect(fileTooLargeMessage(5 * MB)).toBe('File too large. The maximum size is 5 MB.')
    expect(formatMegabytes(MB / 2)).toBe('0.5 MB')
    // Python's :g keeps six significant digits.
    expect(formatMegabytes(29010604)).toBe('27.6667 MB')
  })

  it('refuses only past the limit, and never without one', () => {
    expect(uploadSizeRefusal(100, 100)).toBeNull()
    expect(uploadSizeRefusal(101, 100)).toBe(fileTooLargeMessage(100))
    expect(uploadSizeRefusal(10 ** 12, undefined)).toBeNull()
    expect(uploadSizeRefusal(10 ** 12, null)).toBeNull()
    expect(uploadSizeRefusal(10 ** 12, 0)).toBeNull()
  })
})

describe('useUploadLimits', () => {
  it('reads the limits from /upload-limits once for every screen', async () => {
    const fetch = answerWith({ status: 200, body: LIMITS })

    expect(await useUploadLimits().fetchUploadLimits()).toEqual(LIMITS)
    expect(await useUploadLimits().fetchUploadLimits()).toEqual(LIMITS)
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0][0]).toBe('http://localhost:8000/upload-limits')
  })

  it.each<[UploadKind, string]>([
    ['brewfather_import', 'Brewfather import'],
    ['supplier_import', 'supplier CSV import (suppliers and products pages)'],
    ['xml_import', 'BeerXML and references imports'],
    ['attachment', 'recipe photo and order attachments'],
  ])('checks a %s file (%s) against its own cap', async (kind) => {
    answerWith({ status: 200, body: LIMITS })
    const { checkUploadSize } = useUploadLimits()

    expect(await checkUploadSize({ size: LIMITS[kind] }, kind)).toBeNull()
    expect(await checkUploadSize({ size: LIMITS[kind] + 1 }, kind)).toBe(
      fileTooLargeMessage(LIMITS[kind])
    )
  })

  it('lets the upload go when the limits cannot be read, and asks again next time', async () => {
    const fetch = answerWith(
      { status: 404, body: { detail: 'Not Found' } },
      { status: 200, body: { detail: 'not the limits' } },
      { status: 200, body: LIMITS }
    )
    const { checkUploadSize } = useUploadLimits()

    expect(await checkUploadSize({ size: 10 ** 12 }, 'attachment')).toBeNull()
    expect(await checkUploadSize({ size: 10 ** 12 }, 'attachment')).toBeNull()
    expect(await checkUploadSize({ size: 10 ** 12 }, 'attachment')).toBe(
      fileTooLargeMessage(LIMITS.attachment)
    )
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  it('lets the upload go when the request itself fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    expect(await useUploadLimits().checkUploadSize({ size: 10 ** 12 }, 'xml_import')).toBeNull()
  })
})
