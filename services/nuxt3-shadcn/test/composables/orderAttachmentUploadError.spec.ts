/**
 * What an order's attachment upload says when the API refuses it (#563).
 *
 * The message was `detail || "HTTP <status>"` passed to `new Error`, which
 * turns a 422's `detail` -- a list of objects -- into "[object Object]". It
 * now goes through `errorMessageFrom`, like every other write.
 *
 * A 413 with no sentence of its own -- a reverse proxy's HTML page -- said
 * "HTTP 413"; it now says the file is too large (`uploadRefusalMessage`,
 * #554).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TOO_LARGE_MESSAGE } from '@/composables/useApi'
import { useInventoryLedger } from '@/composables/useInventoryLedger'

/** `body: undefined` is a response that is not JSON (a proxy's HTML page). */
let answer: { status: number; body: unknown }

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({
      ok: answer.status < 400,
      status: answer.status,
      json: async () => {
        if (answer.body === undefined) throw new SyntaxError('Unexpected token <')
        return answer.body
      },
    }))
  )
})

afterEach(() => vi.unstubAllGlobals())

const upload = () =>
  useInventoryLedger().uploadOrderAttachment(
    'PO-1',
    new File(['x'], 'invoice.pdf', { type: 'application/pdf' })
  )

describe('uploading an order attachment', () => {
  it('words a 422 list as a sentence, not "[object Object]"', async () => {
    answer = {
      status: 422,
      body: { detail: [{ loc: ['body', 'category'], msg: 'Field required', type: 'missing' }] },
    }
    await expect(upload()).rejects.toThrow('Category: Field required')
    await expect(upload()).rejects.not.toThrow('[object Object]')
  })

  it('passes a plain refusal through as it is', async () => {
    answer = { status: 413, body: { detail: 'File too large (max 10 MB)' } }
    await expect(upload()).rejects.toThrow('File too large (max 10 MB)')
  })

  it('says the file is too large for a proxy 413 with no sentence, not "HTTP 413"', async () => {
    answer = { status: 413, body: undefined }
    await expect(upload()).rejects.toThrow(TOO_LARGE_MESSAGE)
    answer = { status: 413, body: {} }
    await expect(upload()).rejects.toThrow(TOO_LARGE_MESSAGE)
    await expect(upload()).rejects.not.toThrow('HTTP 413')
  })

  it('falls back to the status when there is no body to read', async () => {
    answer = { status: 502, body: null }
    await expect(upload()).rejects.toThrow('HTTP 502')
    answer = { status: 502, body: undefined }
    await expect(upload()).rejects.toThrow('HTTP 502')
  })

  it('returns the stored attachment when it is accepted', async () => {
    answer = { status: 201, body: { id: 7, order_reference: 'PO-1', filename: 'invoice.pdf' } }
    await expect(upload()).resolves.toMatchObject({ id: 7, filename: 'invoice.pdf' })
  })
})
