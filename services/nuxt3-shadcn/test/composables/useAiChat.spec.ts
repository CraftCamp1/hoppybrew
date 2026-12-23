/** The AI chat's state: asking, the stream, stopping, proposals. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { flushPromises } from '@vue/test-utils'
import { resetAiChat, useAiChat, useAiPage, type AiPage } from '@/composables/useAiChat'
import { answer, change, ON, openStream, proposal, reply, serve } from '../utils/aiChatApi'

const recipePage = (more: Partial<AiPage> = {}): AiPage => ({
  kind: 'recipe', id: 3, name: 'House Pale', ...more,
})

describe('useAiChat', () => {
  beforeEach(() => resetAiChat())
  afterEach(() => vi.useRealTimers())

  it.each([[{ enabled: false }], [[]], [null], ['<html>'], [{ enabled: 'yes' }]])(
    'is off unless the server clearly says it is on: %j',
    async (body) => {
      serve({ 'GET /ai/status': () => reply(body) })
      const chat = useAiChat()
      await chat.loadStatus()
      expect(chat.enabled.value).toBe(false)
    }
  )

  it('asks once, and is off when the question fails', async () => {
    const api = serve({ 'GET /ai/status': () => reply({}, 500) })
    const chat = useAiChat()
    await Promise.all([chat.loadStatus(), chat.loadStatus()])
    expect(chat.enabled.value).toBe(false)
    expect(api.calls()).toEqual(['GET /ai/status'])
  })

  it('stays as it was when there is no connection, and asks again', async () => {
    let connected = true
    const api = serve({ 'GET /ai/status': () => (connected ? reply(ON) : Promise.reject(new TypeError('Failed to fetch'))) })
    const chat = useAiChat()
    await chat.loadStatus()
    connected = false
    await chat.loadStatus(true)
    expect(chat.enabled.value).toBe(true)
    connected = true
    await chat.loadStatus()
    expect(api.calls()).toHaveLength(3)
  })

  it('shows an answer as it is written, then as it was stored', async () => {
    const stream = openStream()
    const api = serve({ 'GET /ai/status': () => reply(ON), 'POST /ai/chat': () => stream.response })
    const chat = useAiChat()
    await chat.loadStatus()
    const sent = chat.send('  How? ')
    await flushPromises()
    expect(chat.busy.value).toBe(true)
    expect(chat.activity.value).toBe('Thinking')
    stream.raw(': waiting\n\n')
    stream.event({ type: 'start', chat_id: 9, title: 'How?' })
    stream.event({ type: 'tool', label: 'Checking the stock' })
    await flushPromises()
    expect(chat.activity.value).toBe('Checking the stock')
    // One event in two pieces, split inside a letter of two bytes.
    const bytes = new TextEncoder().encode('data: {"type":"text","delta":"Køl"}\n\n')
    const cut = bytes.indexOf(0xc3) + 1
    stream.raw(bytes.slice(0, cut))
    await flushPromises()
    expect(chat.messages.value[1]!.text).toBe('')
    stream.raw(bytes.slice(cut))
    await flushPromises()
    expect(chat.messages.value[1]!.text).toBe('Køl')
    expect(chat.activity.value).toBe('')
    stream.event({ type: 'done', message: answer({ id: 41, text: 'Hello.' }) })
    stream.end()
    await sent
    expect(chat.busy.value).toBe(false)
    expect(chat.messages.value.map((m) => m.text)).toEqual(['How?', 'Hello.'])
    expect(chat.messages.value[1]!.output_tokens).toBe(34)
    expect(api.bodies('POST /ai/chat')).toEqual([{ text: 'How?' }])
    chat.send('And?')
    expect(api.bodies('POST /ai/chat')[1]).toEqual({ text: 'And?', chat_id: 9 })
  })

  it('sends the open page unless that is switched off', async () => {
    const api = serve({ 'GET /ai/status': () => reply(ON), 'POST /ai/chat': () => reply({}, 500) })
    const chat = useAiChat()
    const scope = effectScope()
    scope.run(() => useAiPage(() => recipePage()))
    await chat.send('a')
    chat.includePage.value = false
    await chat.send('b')
    chat.includePage.value = true
    scope.stop()
    await chat.send('c')
    expect(api.bodies('POST /ai/chat')).toEqual([
      { text: 'a', context: { kind: 'recipe', id: 3 } }, { text: 'b' }, { text: 'c' },
    ])
  })

  it('keeps the next page when the one before it goes away last', async () => {
    const chat = useAiChat()
    const first = effectScope()
    const second = effectScope()
    const page = ref<AiPage | null>(recipePage())
    first.run(() => useAiPage(() => page.value))
    second.run(() => useAiPage(() => recipePage({ kind: 'batch', id: 8, name: 'B' })))
    first.stop()
    expect(chat.page.value?.kind).toBe('batch')
    second.stop()
    await nextTick()
    expect(chat.page.value).toBeNull()
  })

  it('gives a refused question back, with the reason', async () => {
    serve({
      'GET /ai/status': () => reply(ON),
      'POST /ai/chat': () => reply({ detail: 'You have used up today\'s questions.' }, 429),
    })
    const chat = useAiChat()
    await chat.loadStatus()
    await chat.send('One more')
    expect(chat.messages.value).toEqual([])
    expect(chat.draft.value).toBe('One more')
    expect(chat.error.value).toBe('You have used up today\'s questions.')
    expect(chat.busy.value).toBe(false)
  })

  it.each(['end', 'fail'] as const)('says so when the connection is lost (%s)', async (how) => {
    const stream = openStream()
    serve({ 'GET /ai/status': () => reply(ON), 'POST /ai/chat': () => stream.response })
    const chat = useAiChat()
    const sent = chat.send('Hi')
    await flushPromises()
    stream.event({ type: 'text', delta: 'Half' })
    await flushPromises()
    stream[how]()
    await sent
    const last = chat.messages.value[1]!
    expect(last).toMatchObject({ text: 'Half', status: 'error' })
    expect(last.notice?.message).toBeTruthy()
  })

  it('stops through the server, and hangs up when that does not help', async () => {
    vi.useFakeTimers()
    const stream = openStream()
    let signal: AbortSignal | null | undefined
    const api = serve({
      'GET /ai/status': () => reply(ON),
      'POST /ai/chat': (init) => {
        signal = init?.signal
        return stream.response
      },
      'POST /ai/chats/9/stop': () => reply(null, 204),
    })
    const chat = useAiChat()
    chat.send('Hi')
    await vi.advanceTimersByTimeAsync(0)
    stream.event({ type: 'start', chat_id: 9, title: 'Hi' })
    await vi.advanceTimersByTimeAsync(0)
    chat.stop()
    await vi.advanceTimersByTimeAsync(100)
    expect(api.calls()).toContain('POST /ai/chats/9/stop')
    expect(signal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(5000)
    expect(signal?.aborted).toBe(true)
    expect(chat.busy.value).toBe(false)
    expect(chat.messages.value[1]!.status).toBe('stopped')
  })

  it('keeps one proposal per recipe, the latest', async () => {
    const stream = openStream()
    serve({ 'GET /ai/status': () => reply(ON), 'POST /ai/chat': () => stream.response })
    const chat = useAiChat()
    chat.send('Hi')
    await flushPromises()
    stream.event({ type: 'proposal', proposal: proposal({ id: 1 }) })
    stream.event({ type: 'proposal', proposal: proposal({ id: 2 }) })
    stream.event({ type: 'proposal', proposal: proposal({ id: 3, recipe_id: 5, kind: 'change' }) })
    await flushPromises()
    expect(chat.messages.value[1]!.proposals.map((p) => p.id)).toEqual([2, 3])
  })

  it('reads the open recipe again after it was updated, and only then', async () => {
    const reload = vi.fn()
    const change1 = proposal({ kind: 'change', recipe_id: 3, changes: [change()] })
    serve({
      'GET /ai/status': () => reply(ON),
      'GET /ai/chats/9': () => reply({ id: 9, title: '', updated_at: '', messages: [answer({ proposals: [change1] })] }),
      'POST /ai/proposals/7/accept': (init) =>
        reply({ ...change1, status: 'accepted', saved_recipe_id: JSON.parse(String(init?.body)).mode === 'new' ? 4 : 3 }),
    })
    const chat = useAiChat()
    const scope = effectScope()
    scope.run(() => useAiPage(() => recipePage({ reload })))
    await chat.openChat(9)
    await chat.accept(chat.messages.value[0]!.proposals[0]!, 'new')
    expect(reload).not.toHaveBeenCalled()
    expect(chat.messages.value[0]!.proposals[0]).toMatchObject({ status: 'accepted', saved_recipe_id: 4 })
    await chat.accept(change1, 'update')
    expect(reload).toHaveBeenCalledTimes(1)
    scope.stop()
  })

  it('shows a proposal as it is when accepting it is refused', async () => {
    let stale = false
    const old = proposal({ kind: 'change', recipe_id: 3 })
    serve({
      'GET /ai/chats/9': () =>
        reply({ id: 9, title: '', updated_at: '', messages: [answer({ proposals: [{ ...old, stale }] })] }),
      'POST /ai/proposals/7/accept': () => reply({ detail: 'The recipe has changed.' }, 409),
    })
    const chat = useAiChat()
    await chat.openChat(9)
    stale = true
    await expect(chat.accept(old, 'update')).rejects.toThrow('The recipe has changed.')
    expect(chat.messages.value[0]!.proposals[0]!.stale).toBe(true)
  })

  it('forgets everything with the person who was signed in', async () => {
    serve({
      'GET /ai/status': () => reply(ON),
      'GET /ai/chats/9': () => reply({ id: 9, title: '', updated_at: '', messages: [answer()] }),
    })
    const chat = useAiChat()
    await chat.loadStatus()
    await chat.openChat(9)
    chat.draft.value = 'secret'
    resetAiChat()
    expect([chat.enabled.value, chat.messages.value, chat.draft.value, chat.chatId.value]).toEqual([
      false, [], '', null,
    ])
  })
})
