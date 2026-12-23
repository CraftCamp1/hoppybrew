/** The plugin that sends what the Tasting Journal still has, on any page. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const sync = vi.hoisted(() => vi.fn())
const user = ref<{ id: number } | null>(null)
const session = ref('unknown')
vi.mock('~/composables/useCurrentUser', () => ({ useCurrentUser: () => ({ user, session }) }))
vi.mock('~/composables/useJournal', () => ({ useJournal: () => ({ sync }) }))

const waits = (owner: number, count = 1) => localStorage.setItem(`hoppybrew-journal-waiting-${owner}`, String(count))

describe('the journal plugin', () => {
  const added: [EventTarget, string, any][] = []
  async function start() {
    for (const target of [window, document]) {
      const add = target.addEventListener.bind(target)
      vi.spyOn(target, 'addEventListener').mockImplementation((name: string, how: any) => { added.push([target, name, how]); add(name, how) })
    }
    const { default: plugin } = await import('@/plugins/journal.client')
    ;(plugin as any)({ runWithContext: (work: () => unknown) => work() })
    await flushPromises()
  }
  beforeEach(() => {
    localStorage.clear()
    sync.mockReset()
    user.value = null
    session.value = 'unknown'
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  })
  afterEach(() => {
    for (const [target, name, how] of added.splice(0)) target.removeEventListener(name, how)
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('remembers who signed in, and sends what waits for them', async () => {
    waits(7)
    await start()
    expect(sync).not.toHaveBeenCalled()
    user.value = { id: 7 }
    await vi.waitFor(() => expect(sync).toHaveBeenCalledWith({ afresh: false }))
    expect(localStorage.getItem('hoppybrew-journal-owner')).toBe('7')
  })

  it('sends over a new connection, and every half minute', async () => {
    localStorage.setItem('hoppybrew-journal-owner', '7')
    waits(7)
    await start()
    window.dispatchEvent(new Event('online'))
    await vi.waitFor(() => expect(sync).toHaveBeenCalledWith({ afresh: true }))
    vi.advanceTimersByTime(30_000)
    await vi.waitFor(() => expect(sync).toHaveBeenCalledTimes(2))
  })

  it('leaves the server alone when nothing waits, or nobody is signed in', async () => {
    await start()
    user.value = { id: 7 }
    await flushPromises()
    waits(7)
    session.value = 'signed-out'
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    expect(sync).not.toHaveBeenCalled()
  })
})
