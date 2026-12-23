/** Asking the server to read a photo: consent, the stream, stopping, whose it is. */
import { describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { ref } from 'vue'
import { ON, openStream, reply, serve, type Routes } from '../utils/aiChatApi'

const journal = { owner: ref<number | null>(7), lastEnd: ref<string | null>('done') }
vi.mock('@/composables/useJournal', () => ({ useJournal: () => journal }))

const READ = 'POST /journal/photos/p1/read?for_user=7'
const PILS = { drinks: [{ fields: { drink_name: 'Pils' }, label_says: [] }], more: false }

async function start(routes: Routes = {}, status = {}) {
  vi.resetModules()
  journal.owner.value = 7
  journal.lastEnd.value = 'done'
  const api = serve({ 'GET /ai/status': () => reply({ ...ON, photos_agreed: true, ...status }), ...routes })
  const chat = await import('@/composables/useAiChat')
  chat.resetAiChat()
  await chat.useAiChat().loadStatus()
  const { useJournalReading } = await import('@/composables/useJournalReading')
  return { api, reading: useJournalReading() }
}
const failure = (work: Promise<unknown>) => work.then(() => null, (error) => error)

describe('useJournalReading', () => {
  it('says who receives a photo, and how many can go today', async () => {
    const { reading } = await start({}, { photos_agreed: false })
    expect(reading.enabled.value).toBe(true)
    expect(reading.to.value).toBe('OpenAI')
    expect([reading.dailyLimit.value, reading.left.value]).toEqual([50, 47])
    expect(reading.agreed.value).toBe(false)
  })

  it('reads a photo once, for the person whose it is', async () => {
    const stream = openStream()
    const { api, reading } = await start({ [READ]: () => stream.response })
    const work = reading.read('p1')
    await flushPromises()
    expect(reading.busy.value).toBe('p1')
    stream.raw(': waiting\n\n')
    stream.event({ type: 'start' })
    stream.event({ type: 'done', reading: PILS })
    stream.end()
    expect(await work).toEqual(PILS)
    expect(reading.busy.value).toBeNull()
    expect(await reading.read('p1')).toEqual(PILS)
    expect(api.calls().filter((call) => call === READ)).toHaveLength(1)
    // How many are left was asked again.
    expect(api.calls().filter((call) => call === 'GET /ai/status')).toHaveLength(2)
  })

  it.each([
    [() => reply({ detail: 'First agree.' }, 428), 'consent', 'First agree.', false],
    [() => reply({ detail: 'No more today.' }, 429), 'request', 'No more today.', false],
  ])('passes on what the server refused', async (route, code, message, onlyThisOne) => {
    const { reading } = await start({ [READ]: route })
    expect(await failure(reading.read('p1'))).toMatchObject({ code, message, onlyThisOne })
  })

  it.each([['no_vision', false], ['bad_answer', true]])('knows if another photo could work: %s', async (code, onlyThisOne) => {
    const stream = openStream()
    const { reading } = await start({ [READ]: () => stream.response })
    const work = failure(reading.read('p1'))
    stream.event({ type: 'error', code, message: 'Why.' })
    stream.end()
    expect(await work).toMatchObject({ code, message: 'Why.', onlyThisOne })
    expect(reading.readings.value).toEqual({})
  })

  it.each(['end', 'fail'] as const)('says so when the connection is lost: %s', async (how) => {
    const stream = openStream()
    const { reading } = await start({ [READ]: () => stream.response })
    const work = failure(reading.read('p1'))
    stream.event({ type: 'start' })
    await flushPromises()
    stream[how]()
    expect(await work).toMatchObject({ code: 'connection' })
    expect(reading.busy.value).toBeNull()
  })

  it('hangs up when it is stopped, without an error', async () => {
    const { reading } = await start({
      [READ]: (init) => new Promise((_resolve, reject) => init!.signal!.addEventListener('abort', () => reject(new DOMException('x', 'AbortError')))),
    })
    const work = reading.read('p1')
    await flushPromises()
    reading.stop()
    expect(await work).toBeNull()
    expect(reading.busy.value).toBeNull()
  })

  it('forgets everything when somebody else signs in', async () => {
    const stream = openStream()
    const { reading } = await start({ [READ]: () => stream.response })
    const work = reading.read('p1')
    stream.event({ type: 'done', reading: PILS })
    stream.end()
    await work
    reading.added.value = { p1: [0] }
    journal.owner.value = 8
    await flushPromises()
    expect(reading.readings.value).toEqual({})
    expect(reading.added.value).toEqual({})
  })

  it('agrees to the provider that was on screen, and can take it back', async () => {
    let agreed = false
    const { api, reading } = await start({
      'GET /ai/status': () => reply({ ...ON, photos_agreed: agreed }),
      'PUT /ai/photo-consent': () => { agreed = true; return reply(null, 204) },
      'DELETE /ai/photo-consent': () => { agreed = false; return reply(null, 204) },
    })
    await reading.agree()
    expect(api.bodies('PUT /ai/photo-consent')).toEqual([{ provider: 'OpenAI' }])
    expect(reading.agreed.value).toBe(true)
    await reading.withdraw()
    expect(reading.agreed.value).toBe(false)
  })

  it('looks who receives it now when the agreement is refused', async () => {
    let provider = 'OpenAI'
    const { reading } = await start({
      'GET /ai/status': () => reply({ ...ON, provider, photos_agreed: false }),
      'PUT /ai/photo-consent': () => { provider = 'Anthropic'; return reply({ detail: 'It changed.' }, 409) },
    })
    expect(await failure(reading.agree())).toMatchObject({ message: 'It changed.' })
    expect(reading.to.value).toBe('Anthropic')
  })
})
