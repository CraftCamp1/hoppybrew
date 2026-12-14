/**
 * The stale-reply guard.
 *
 * Both live-updating panels in this app -- the Tools priming tab and the
 * packaging sheet -- recalculate behind a 300 ms debounce. A debounce thins
 * the requests out; it does not order the replies. These tests pin the two
 * cases that follow from that: an older answer arriving last must be dropped,
 * and a reply that arrives after the form stopped being answerable must be
 * dropped too.
 */
import { describe, it, expect } from 'vitest'
import { useLatestRequest } from '@/composables/useLatestRequest'

/** A promise this test resolves by hand, so replies can be ordered. */
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((_resolve) => {
    resolve = _resolve
  })
  return { promise, resolve }
}

describe('useLatestRequest', () => {
  it('applies a single reply', async () => {
    const latest = useLatestRequest()

    const { value, stale, latest: isLatest } = await latest.run(
      async () => 'answer'
    )

    expect(value).toBe('answer')
    expect(stale).toBe(false)
    expect(isLatest).toBe(true)
  })

  it('drops an older reply that arrives after a newer one', async () => {
    const latest = useLatestRequest()
    const first = deferred<string>()
    const second = deferred<string>()

    const firstRun = latest.run(() => first.promise)
    const secondRun = latest.run(() => second.promise)

    // The second request answers first, which is the whole problem.
    second.resolve('19 L')
    expect(await secondRun).toEqual({ value: '19 L', stale: false, latest: true })

    first.resolve('1 L')
    expect(await firstRun).toEqual({ value: '1 L', stale: true, latest: false })
  })

  it('reports a reply worth applying while a newer request is still out', async () => {
    // A review point, and the reason `latest` is not just `!stale`.
    // Replies can arrive in order while requests overlap: this one is the
    // newest *answer* and belongs on screen, but a newer *request* is still
    // in flight, so a loading indicator cleared here would say "settled" a
    // moment before the panel changes again.
    const latest = useLatestRequest()
    const first = deferred<string>()
    const second = deferred<string>()

    const firstRun = latest.run(() => first.promise)
    const secondRun = latest.run(() => second.promise)

    first.resolve('1 L')
    expect(await firstRun).toEqual({ value: '1 L', stale: false, latest: false })

    second.resolve('19 L')
    expect(await secondRun).toEqual({ value: '19 L', stale: false, latest: true })
  })

  it('keeps replies in order when they arrive in order', async () => {
    const latest = useLatestRequest()

    expect((await latest.run(async () => 1)).stale).toBe(false)
    expect((await latest.run(async () => 2)).stale).toBe(false)
    expect((await latest.run(async () => 3)).stale).toBe(false)
  })

  it('discards everything in flight on request', async () => {
    const latest = useLatestRequest()
    const pending = deferred<string>()

    const run = latest.run(() => pending.promise)
    // The form went invalid: whatever is out there is no longer wanted.
    latest.discardInFlight()
    pending.resolve('too late')

    expect((await run).stale).toBe(true)
  })

  it('still accepts a request issued after a discard', async () => {
    const latest = useLatestRequest()
    const stalePending = deferred<string>()

    const discarded = latest.run(() => stalePending.promise)
    latest.discardInFlight()

    const fresh = await latest.run(async () => 'fresh')
    expect(fresh).toEqual({ value: 'fresh', stale: false, latest: true })

    stalePending.resolve('old')
    expect((await discarded).stale).toBe(true)
  })
})
