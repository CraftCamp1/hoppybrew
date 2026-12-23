/**
 * The shared list of a batch's tastings, over the real request path with a
 * stubbed network.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useBatchTastings } from '@/composables/useBatchTastings'
import { specGlobals } from '../utils/specGlobals'

const row = (id: number, more = {}) => ({ id, tasted_at: null, rating: null, notes: `n${id}`, flavours: [], ...more })
const answer = (body: unknown, status = 200) => ({ ok: status < 400, status, statusText: '', json: async () => body })
const PAYLOAD = { tasted_at: null, rating: 60, notes: null, flavours: [] }

let calls: { method: string; url: string; body: unknown }[]
let respond: (method: string, url: string) => unknown

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  calls = []
  respond = () => answer([row(2), row(1)])
  specGlobals.fetch = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    calls.push({ method, url: String(url).replace(/^.*?(?=\/batches)/, ''), body: init.body ? JSON.parse(String(init.body)) : undefined })
    return respond(method, String(url))
  })
})

describe('useBatchTastings', () => {
  it('reads the list once it is asked to, the latest first', async () => {
    const one = useBatchTastings(() => 7)
    expect(one.loaded.value).toBe(false)
    expect(one.latest.value).toBeNull()
    await one.load()
    expect(calls).toEqual([{ method: 'GET', url: '/batches/7/tastings', body: undefined }])
    expect(one.loaded.value).toBe(true)
    expect(one.tastings.value.map((t) => t.id)).toEqual([2, 1])
    expect(one.latest.value?.id).toBe(2)
  })

  it('shares the list of a batch, and keeps batches apart', async () => {
    let id: number | null = 7
    await useBatchTastings(() => 7).load()
    expect(useBatchTastings(() => '7').tastings.value).toHaveLength(2)
    expect(useBatchTastings(() => 8).loaded.value).toBe(false)
    id = null
    await useBatchTastings(() => id).load()
    expect(calls).toHaveLength(1)
  })

  it('adds, changes and deletes, and reads the list again each time', async () => {
    const { save, remove, tastings } = useBatchTastings(() => 7)
    respond = (method) => (method === 'GET' ? answer([row(3)]) : answer({}))
    expect(await save(PAYLOAD)).toBeNull()
    expect(await save(PAYLOAD, 3)).toBeNull()
    expect(await remove(3)).toBeNull()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'POST /batches/7/tastings', 'GET /batches/7/tastings',
      'PUT /batches/7/tastings/3', 'GET /batches/7/tastings',
      'DELETE /batches/7/tastings/3', 'GET /batches/7/tastings',
    ])
    expect(calls[0].body).toEqual(PAYLOAD)
    expect(tastings.value.map((t) => t.id)).toEqual([3])
  })

  it('says why a write was refused and leaves the list', async () => {
    const list = useBatchTastings(() => 7)
    await list.load()
    respond = () => answer({ detail: 'Unknown flavour: unicorn' }, 422)
    expect(await list.save(PAYLOAD)).toBe('Unknown flavour: unicorn')
    expect(await list.remove(2)).toBe('Unknown flavour: unicorn')
    expect(list.tastings.value).toHaveLength(2)
    expect(list.loadError.value).toBeNull()
  })

  it('keeps what it has when it cannot be read again, and says so', async () => {
    const list = useBatchTastings(() => 7)
    await list.load()
    respond = () => answer({ detail: 'No.' }, 500)
    await list.load()
    expect(list.loadError.value).toBeTruthy()
    expect(list.tastings.value).toHaveLength(2)
  })

  it('lets a late answer not undo a newer one', async () => {
    let release: (value: unknown) => void = () => {}
    respond = () => new Promise((resolve) => (release = resolve))
    const slow = useBatchTastings(() => 7).load()
    await Promise.resolve()
    const finishSlow = release
    respond = () => answer([row(9)])
    const list = useBatchTastings(() => 7)
    await list.load()
    finishSlow(answer([row(1)]))
    await slow
    expect(list.tastings.value.map((t) => t.id)).toEqual([9])
  })
})
