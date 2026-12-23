/** Reading photos in the Tasting Journal: permission, suggestions, a tap list, several drinks at once. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ref, shallowRef } from 'vue'
import JournalConsent from '@/components/journal/JournalConsent.vue'
import JournalRead from '@/components/journal/JournalRead.vue'
import JournalReadMany from '@/components/journal/JournalReadMany.vue'
import JournalSheet from '@/components/journal/JournalSheet.vue'
import { noFields, type JournalEntry, type JournalPhoto } from '@/lib/journal/entries'
import { formOf } from '@/lib/journal/form'
import type { DrinkReading, PhotoReading } from '@/lib/journal/reading'

const journal = {
  entries: shallowRef<JournalEntry[]>([]), owner: ref(7), lastEnd: ref('done'), kept: ref(true),
  save: vi.fn(), create: vi.fn(), waitingPicture: vi.fn(),
}
vi.mock('@/composables/useJournal', () => ({ useJournal: () => journal }))

class Failed extends Error {
  constructor(readonly code: string, message: string, readonly onlyThisOne = false) { super(message) }
}
const ai = {
  enabled: ref(true), connected: ref(true), agreed: ref(true), to: ref('OpenAI'), dailyLimit: ref(50), left: ref(40),
  readings: ref<Record<string, PhotoReading>>({}), added: ref<Record<string, number[]>>({}), busy: ref<string | null>(null),
  read: vi.fn(), stop: vi.fn(), agree: vi.fn(), withdraw: vi.fn(),
}
vi.mock('@/composables/useJournalReading', () => ({
  useJournalReading: () => ai,
  get ReadingFailed() { return Failed },
}))

const slot = { template: '<div><slot /></div>' }
const global = {
  stubs: {
    Icon: { props: ['name'], template: '<i :data-icon="name" />' },
    AlertDialog: { props: ['open'], emits: ['update:open'], template: '<div v-if="open"><slot /></div>' },
    AlertDialogContent: slot, AlertDialogHeader: slot, AlertDialogFooter: slot, AlertDialogDescription: slot, AlertDialogTitle: slot,
    AlertDialogCancel: { template: '<button><slot /></button>' }, FlavourPicker: true, JournalPhotoImage: true,
  },
}
const photo = (id: string, more: Partial<JournalPhoto> = {}): JournalPhoto => ({ id, kind: 'label', thumb: null, problem: null, ...more })
const drink = (id: string, more: Partial<JournalEntry> = {}): JournalEntry => ({ ...noFields(), id, photos: [photo(`${id}1`)], waiting: false, problem: null, ...more })
const said = (...drinks: (DrinkReading['fields'] & { says?: string[] })[]): PhotoReading => ({
  drinks: drinks.map(({ says = [], ...fields }) => ({ fields, label_says: says })), more: false,
})
const id = (name: string) => `[data-testid="journal-${name}"]`
const button = (text: string) => wrapper.findAll('button').find((one) => one.text() === text)!

let wrapper: VueWrapper<any>
let answers: Record<string, PhotoReading | Error | null>
beforeEach(() => {
  vi.resetAllMocks()
  answers = {}
  Object.assign(ai.readings, { value: {} })
  Object.assign(ai.added, { value: {} })
  ai.busy.value = null
  for (const on of [ai.enabled, ai.connected, ai.agreed]) on.value = true
  ai.left.value = 40
  ai.read.mockImplementation(async (photoId: string) => {
    const answer = answers[photoId]
    if (answer instanceof Error) throw answer
    if (answer) ai.readings.value = { ...ai.readings.value, [photoId]: answer }
    return answer ?? null
  })
  journal.create.mockResolvedValue('new-id')
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

describe('JournalConsent', () => {
  it('says who receives the photo and what goes along before it asks', async () => {
    wrapper = mount(JournalConsent, { global })
    for (const part of ['OpenAI', 'leaves this server', 'people in the background', '50 AI questions']) expect(wrapper.text().replace(/\s+/g, ' ')).toContain(part)
    expect(ai.agree).not.toHaveBeenCalled()
    ai.agree.mockRejectedValueOnce(new Error('It changed.'))
    await wrapper.get(id('consent-yes')).trigger('click')
    await flushPromises()
    expect(wrapper.emitted('agreed')).toBeUndefined()
    expect(wrapper.get('[role=alert]').text()).toBe('It changed.')
    await wrapper.get(id('consent-yes')).trigger('click')
    await flushPromises()
    expect(wrapper.emitted('agreed')).toHaveLength(1)
  })
})

describe('JournalRead', () => {
  const at = { place: 'Bar', trip: 'Autumn', tasted_at: '2026-10-12T16:30:00.000Z' }
  function show(photos = [photo('p')], fields = {}) {
    wrapper = mount(JournalRead, { global, props: { photos, form: formOf({ ...noFields(), ...fields }), at } })
  }
  const start = async () => {
    await wrapper.get(id('read-start')).trigger('click')
    await flushPromises()
  }

  it('is not there without an AI or without a photo', async () => {
    show([])
    expect(wrapper.find(id('read')).exists()).toBe(false)
    await wrapper.setProps({ photos: [photo('p')] })
    expect(wrapper.find(id('read')).exists()).toBe(true)
    ai.enabled.value = false
    await flushPromises()
    expect(wrapper.find(id('read')).exists()).toBe(false)
  })

  it('says what it waits for', async () => {
    show([photo('p', { thumb: new ArrayBuffer(1) })])
    expect(wrapper.get(id('read-start')).attributes()).toHaveProperty('disabled')
    expect(wrapper.get(id('read-wait')).text()).toContain('once it is uploaded')
    ai.connected.value = false
    await flushPromises()
    expect(wrapper.get(id('read-wait')).text()).toContain('needs a connection')
  })

  it('sends nothing before a yes', async () => {
    ai.agreed.value = false
    show()
    await start()
    expect(ai.read).not.toHaveBeenCalled()
    await wrapper.get(id('consent-no')).trigger('click')
    expect(wrapper.find(id('consent')).exists()).toBe(false)
    await start()
    ai.agree.mockImplementation(async () => { ai.agreed.value = true })
    answers.p = said({ drink_name: 'Pils' })
    await wrapper.get(id('consent-yes')).trigger('click')
    await flushPromises()
    expect(ai.read).toHaveBeenCalledWith('p')
    expect(wrapper.get(id('read-drink_name')).text()).toContain('Pils')
  })

  it('asks again when the AI was changed meanwhile', async () => {
    answers.p = new Failed('consent', 'Agree first.')
    show()
    await start()
    expect(wrapper.find(id('consent')).exists()).toBe(true)
    expect(wrapper.find(id('read-failure')).exists()).toBe(false)
  })

  it('shows what was read next to what is there, and fills all the empty ones together', async () => {
    answers.p = said({ drink_name: 'Pils', brewery: 'Station', style: 'Helles', abv: 4.9, says: ['citrus', 'honey'] })
    show([photo('p')], { brewery: 'Harbour', style: 'helles' })
    await start()
    expect(wrapper.get(id('read-brewery')).text()).toContain('You have: Harbour')
    expect(wrapper.get(id('read-style')).text()).toContain('Filled in')
    expect(wrapper.get(id('label-says')).text()).toContain('citrus, honey')
    expect(wrapper.emitted('use')).toBeUndefined()
    expect(wrapper.get(id('read-all')).text()).toBe('Fill in the 2 empty ones')
    await wrapper.get(id('read-all')).trigger('click')
    await wrapper.get(`${id('read-brewery')} button`).trigger('click')
    expect(wrapper.emitted('use')).toEqual([[{ drink_name: 'Pils', abv: '4.9' }], [{ brewery: 'Station' }]])
    expect(journal.save).not.toHaveBeenCalled()
  })

  it('shows text from a photo as text', async () => {
    answers.p = said({ drink_name: '<img src=x onerror=alert(1)>' })
    show()
    await start()
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toContain('<img src=x')
  })

  it('says when nothing could be read, and why it failed', async () => {
    answers.p = said()
    show()
    await start()
    expect(wrapper.text()).toContain('Nothing could be read')
    wrapper.unmount()
    answers.q = new Failed('no_vision', 'This AI model cannot read pictures.')
    show([photo('q')])
    await start()
    expect(wrapper.get(id('read-failure')).text()).toBe('This AI model cannot read pictures.')
    expect(wrapper.find(id('read-start')).exists()).toBe(true)
  })

  it('offers the next photo when one is read, and shows the last one for nothing', async () => {
    answers = { a: said({ ibu: 30 }), b: said({ abv: 5 }) }
    show([photo('b', { kind: 'bottle' }), photo('a')], { drink_name: 'Pils' })
    expect(wrapper.get(id('read-start')).text()).toBe('Read photo 2')
    await start()
    await wrapper.get(id('read-close')).trigger('click')
    expect(wrapper.get(id('read-start')).text()).toBe('Read photo 1')
    await start()
    await wrapper.get(id('read-close')).trigger('click')
    expect(wrapper.get(id('read-start')).text()).toBe('Show what was read')
  })

  it('can be stopped', async () => {
    ai.busy.value = 'p'
    show()
    await wrapper.get(id('read-stop')).trigger('click')
    expect(ai.stop).toHaveBeenCalledOnce()
  })

  it('makes a drink of each one that is ticked on a tap list, once', async () => {
    answers.p = { ...said({ drink_name: 'Pils', abv: 5 }, { drink_name: 'Porter' }, { drink_name: 'Stout' }), more: true }
    show()
    await start()
    expect(wrapper.find(id('read-more')).exists()).toBe(true)
    expect(wrapper.get(id('read-add')).attributes()).toHaveProperty('disabled')
    const ticks = wrapper.findAll(id('read-tick'))
    expect(ticks.map((tick) => (tick.element as HTMLInputElement).checked)).toEqual([false, false, false])
    await ticks[2].setValue(true)
    await ticks[0].setValue(true)
    expect(wrapper.get(id('read-add')).text()).toBe('Add 2 drinks')
    await wrapper.get(id('read-add')).trigger('click')
    await flushPromises()
    expect(journal.create.mock.calls).toEqual([[{ ...at, drink_name: 'Pils', abv: 5 }], [{ ...at, drink_name: 'Stout' }]])
    expect(wrapper.get(id('read-added')).text()).toBe('2 drinks added to your journal.')
    expect(wrapper.findAll(id('read-tick'))).toHaveLength(1)
  })

  it('keeps the ticks of what the phone could not keep', async () => {
    answers.p = said({ drink_name: 'Pils' }, { drink_name: 'Porter' })
    journal.create.mockResolvedValueOnce('a').mockRejectedValueOnce(new Error('full'))
    show()
    await start()
    for (const tick of wrapper.findAll(id('read-tick'))) await tick.setValue(true)
    await wrapper.get(id('read-add')).trigger('click')
    await flushPromises()
    expect(wrapper.get(id('read-failure')).text()).toContain('could not keep')
    expect(wrapper.get(id('read-add')).text()).toBe('Add 1 drink')
  })

  it('takes the yes back', async () => {
    answers.p = said({ drink_name: 'Pils' })
    show()
    await start()
    await wrapper.get(id('read-withdraw')).trigger('click')
    expect(ai.withdraw).toHaveBeenCalledOnce()
  })
})

describe('JournalSheet with an AI', () => {
  it('puts what was accepted into the boxes, and saves it like typing', async () => {
    vi.useFakeTimers()
    answers.e1 = said({ drink_name: 'Pils', brewery: 'Station' })
    wrapper = mount(JournalSheet, { global, props: { open: true, entry: drink('e'), busy: null, dated: null, trips: [], places: [], styles: [] } })
    await flushPromises()
    await wrapper.get(id('read-start')).trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(500)
    expect(journal.save).not.toHaveBeenCalled()
    await wrapper.get(id('read-all')).trigger('click')
    expect((wrapper.get(id('name')).element as HTMLInputElement).value).toBe('Pils')
    await vi.advanceTimersByTimeAsync(500)
    expect(journal.save.mock.calls).toEqual([['e', { drink_name: 'Pils', brewery: 'Station' }]])
  })

  it('reads the photo that is looked at', async () => {
    const entry = drink('e', { drink_name: 'Pils', photos: [photo('a'), photo('b', { kind: 'tap_list' })] })
    wrapper = mount(JournalSheet, { global, props: { open: true, entry, busy: null, dated: null, trips: [], places: [], styles: [] } })
    await flushPromises()
    await wrapper.findAll(id('photo'))[1].trigger('click')
    await flushPromises()
    await wrapper.get(id('read-viewed')).trigger('click')
    await flushPromises()
    expect(ai.read).toHaveBeenCalledWith('b')
  })
})

describe('JournalReadMany', () => {
  async function show(entries: JournalEntry[]) {
    journal.entries.value = entries
    wrapper = mount(JournalReadMany, { global, props: { open: true, entries } })
    await flushPromises()
  }
  const start = async () => {
    await wrapper.get(id('many-start')).trigger('click')
    await flushPromises()
  }

  it('says how many go out and to whom, and sends no more than are left', async () => {
    ai.left.value = 2
    await show([drink('a'), drink('b'), drink('c')])
    expect(wrapper.get(id('many-count')).text()).toBe(
      '2 photos go to OpenAI, one of each drink. You have 2 AI questions left today, so the rest can be read tomorrow.'
    )
    expect(ai.read).not.toHaveBeenCalled()
    await start()
    expect(ai.read.mock.calls).toEqual([['a1'], ['b1']])
  })

  it('has nothing to offer when none are left', async () => {
    ai.left.value = 0
    await show([drink('a'), drink('b')])
    expect(wrapper.find(id('many-none')).exists()).toBe(true)
    expect(wrapper.get(id('many-start')).attributes()).toHaveProperty('disabled')
  })

  it('asks for permission first', async () => {
    ai.agreed.value = false
    await show([drink('a'), drink('b')])
    await start()
    expect(ai.read).not.toHaveBeenCalled()
    ai.agree.mockImplementation(async () => { ai.agreed.value = true })
    await wrapper.get(id('consent-yes')).trigger('click')
    await flushPromises()
    expect(ai.read).toHaveBeenCalledTimes(2)
  })

  it('fills in the empty fields of the ticked ones, as they are by then', async () => {
    answers = { a1: said({ drink_name: 'Pils', brewery: 'Station' }), b1: said({ drink_name: 'Porter' }), c1: said({ drink_name: 'X' }, { drink_name: 'Y' }), d1: new Failed('bad_answer', 'Not clear.', true) }
    const entries = ['a', 'b', 'c', 'd'].map((one) => drink(one))
    await show(entries)
    await start()
    expect(journal.save).not.toHaveBeenCalled()
    const rows = wrapper.findAll(id('many-row')).map((row) => row.text())
    expect(rows[2]).toContain('2 drinks on this photo.')
    expect(rows[3]).toContain('Not clear.')
    await button('Choose').trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['c']])
    await wrapper.findAll('input')[1].setValue(false)
    journal.entries.value = [drink('a', { brewery: 'Harbour' }), ...entries.slice(1)]
    await wrapper.get(id('many-fill')).trigger('click')
    await flushPromises()
    expect(journal.save.mock.calls).toEqual([['a', { drink_name: 'Pils' }]])
    expect(wrapper.emitted('filled')).toEqual([[1]])
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('ends at an error that the next photo would have too', async () => {
    answers = { a1: said({ drink_name: 'Pils' }), b1: new Failed('no_vision', 'It cannot read pictures.') }
    await show([drink('a'), drink('b'), drink('c')])
    await start()
    expect(ai.read).toHaveBeenCalledTimes(2)
    expect(wrapper.get(id('many-failure')).text()).toBe('It cannot read pictures.')
    expect(wrapper.findAll(id('many-row'))).toHaveLength(1)
  })

  it('stops when asked, and when it is closed', async () => {
    let hangUp: (value: null) => void = () => {}
    ai.read.mockImplementation(() => new Promise((resolve) => (hangUp = resolve)))
    ai.stop.mockImplementation(() => hangUp(null))
    await show([drink('a'), drink('b')])
    await start()
    expect(wrapper.get(id('many-progress')).text()).toContain('Reading photo 1 of 2')
    await wrapper.get(id('many-stop')).trigger('click')
    await flushPromises()
    expect(ai.read).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('No photo was read.')
    await wrapper.setProps({ open: false })
    await wrapper.setProps({ open: true })
    await flushPromises()
    await start()
    await wrapper.setProps({ open: false })
    await flushPromises()
    expect(ai.read).toHaveBeenCalledTimes(2)
    expect(ai.stop).toHaveBeenCalledTimes(2)
  })
})
