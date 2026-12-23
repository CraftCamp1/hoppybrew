/** The Tasting Journal's page: from photos to drinks, trips, finding, and what is in the address. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { reactive, ref, shallowRef } from 'vue'
import { noFields, type JournalEntry } from '@/lib/journal/entries'
import { PhotoRefused } from '@/lib/journal/photo'
import { specGlobals } from '../utils/specGlobals'

const journal = {
  entries: shallowRef<JournalEntry[]>([]), loaded: ref(true), owner: ref<number | null>(7), kept: ref(true), unsaved: shallowRef<any[]>([]),
  waiting: ref(0), lastEnd: ref<string | null>('done'), load: vi.fn(async () => {}), sync: vi.fn(), prepare: vi.fn(), addPhotos: vi.fn(),
}
vi.mock('@/composables/useJournal', () => ({ useJournal: () => journal }))
const loadStyles = vi.hoisted(() => vi.fn())
vi.mock('@/composables/useJournalStyles', () => ({ useJournalStyles: () => ({ styles: { value: [] }, loadStyles }) }))
const success = vi.hoisted(() => vi.fn())
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ success }) }))

const ai = { enabled: ref(false), connected: ref(true), readings: ref({}) }
vi.mock('@/composables/useJournalReading', () => ({ useJournalReading: () => ai }))
const chat = { newChat: vi.fn(), draft: ref(''), open: ref(false) }
vi.mock('@/composables/useAiChat', () => ({ useAiChat: () => chat }))

const NOW = new Date().toISOString()
const drink = (id: string, fields: Partial<JournalEntry> = {}): JournalEntry =>
  ({ ...noFields(), tasted_at: NOW, id, drink_name: id, photos: [], waiting: false, problem: null, ...fields })
const child = (name: string, ...props: string[]) => ({ name, props, template: `<div data-testid="${name}" />` })
const SelectStub = { name: 'SelectStub', props: ['modelValue'], emits: ['update:modelValue'], template: '<div><slot /></div>' }
const route = reactive<{ query: Record<string, string | undefined> }>({ query: {} })
const move = vi.fn(({ query }) => { route.query = query })
const router = { push: vi.fn(move), replace: vi.fn(move) }

let wrapper: VueWrapper<any>
async function open() {
  const { default: Page } = await import('@/pages/library/journal/index.vue')
  wrapper = mount(Page, { global: { stubs: {
    Icon: true, NuxtLink: { props: ['to'], template: '<a><slot /></a>' },
    JournalAdd: { ...child('add', 'same', 'busy', 'disabled'), methods: { take: vi.fn() } },
    JournalStatus: true, JournalSheet: child('sheet', 'open', 'entry', 'dated', 'trips', 'places'),
    JournalTrip: child('trip', 'entries', 'ai'), JournalReadMany: child('many', 'open', 'entries'),
    Select: SelectStub,
    SelectTrigger: { template: '<div><slot /></div>' }, SelectContent: { template: '<div><slot /></div>' }, SelectItem: true, SelectValue: true,
  } } })
  await flushPromises()
}
const part = (name: string) => wrapper.findComponent(`[data-testid="${name}"]` as any) as any
const cards = () => wrapper.findAll('[data-testid="journal-card"]').map((card) => card.find('.font-medium').text())
async function send(files: string[], how: object) {
  part('add').vm.$emit('photos', files.map((name) => new File(['x'], name)), how)
  await flushPromises()
}

beforeEach(() => {
  journal.entries.value = []
  journal.unsaved.value = []
  journal.lastEnd.value = 'done'
  ai.enabled.value = false
  ai.readings.value = {}
  route.query = {}
  vi.clearAllMocks()
  let next = 0
  journal.prepare.mockResolvedValue({ takenAt: NOW })
  journal.addPhotos.mockImplementation(async (id: string | null) => {
    const made = id ?? `n${++next}`
    if (!journal.entries.value.some((one) => one.id === made)) journal.entries.value = [...journal.entries.value, drink(made)]
    return made
  })
  specGlobals.useRoute = vi.fn(() => route)
  specGlobals.useRouter = vi.fn(() => router)
  specGlobals.definePageMeta = vi.fn()
  specGlobals.useHead = vi.fn()
})
afterEach(() => wrapper?.unmount())

describe('the Tasting Journal page', () => {
  it('asks for the styles only when the session is good', async () => {
    await open()
    expect(loadStyles).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('No drinks yet')
    wrapper.unmount()
    journal.lastEnd.value = 'signed-out'
    await open()
    expect(loadStyles).toHaveBeenCalledOnce()
  })

  it('opens the drink a photo made', async () => {
    await open()
    await send(['a.jpg'], { keep: false, each: false })
    expect(journal.addPhotos.mock.calls[0].slice(0, 3)).toEqual([null, [{ takenAt: NOW }], {}])
    expect(route.query.entry).toBe('n1')
    expect(part('sheet').props()).toMatchObject({ open: true, dated: null })
    part('sheet').vm.$emit('close')
    await flushPromises()
    expect(part('sheet').props('open')).toBe(false)
  })

  it('says which day an older photo gave the drink', async () => {
    journal.prepare.mockResolvedValue({ takenAt: '2026-10-12T12:00:00Z' })
    await open()
    await send(['a.jpg'], { keep: false, each: false })
    expect(part('sheet').props('dated')).toBe('12 Oct 2026')
  })

  it('makes one drink of several photos, or one each', async () => {
    await open()
    await send(['a.jpg', 'b.jpg'], { keep: false, each: false })
    expect(journal.addPhotos.mock.calls.map(([id]) => id)).toEqual([null, 'n1'])
    journal.addPhotos.mockClear()
    route.query = {}
    await send(['c.jpg', 'd.jpg'], { keep: false, each: true })
    expect(journal.addPhotos.mock.calls.map(([id]) => id)).toEqual([null, null])
    expect(success).toHaveBeenCalledWith('2 drinks added.')
    expect(route.query.entry).toBeUndefined()
  })

  it('goes on past a file that is no photo, and says which', async () => {
    journal.prepare.mockRejectedValueOnce(new PhotoRefused('This file is not a photo.'))
    await open()
    await send(['list.pdf', 'b.jpg'], { keep: false, each: true })
    expect(wrapper.get('[data-testid="journal-photo-refused"]').text()).toContain('list.pdf: This file is not a photo.')
    expect(journal.entries.value).toHaveLength(1)
  })

  it('opens nothing when there was no room for the photo', async () => {
    journal.addPhotos.mockResolvedValue('lost')
    await open()
    await send(['a.jpg'], { keep: false, each: false })
    expect(route.query.entry).toBeUndefined()
  })

  it('takes the place and the trip along, from the last drink or from the open one', async () => {
    journal.entries.value = [drink('a', { place: 'Bar', trip: 'Autumn' })]
    await open()
    expect(part('add').props('same')).toEqual({ place: 'Bar', trip: 'Autumn' })
    await send(['a.jpg'], { keep: true, each: false })
    expect(journal.addPhotos.mock.calls[0][2]).toEqual({ place: 'Bar', trip: 'Autumn' })
    part('sheet').vm.$emit('next', { place: 'New bar', trip: null })
    await send(['b.jpg'], { keep: true, each: false })
    expect(journal.addPhotos.mock.calls[1][2]).toEqual({ place: 'New bar', trip: null })
  })

  it('does not offer the place of last week', async () => {
    journal.entries.value = [drink('a', { place: 'Bar', tasted_at: new Date(Date.now() - 7 * 86_400_000).toISOString() })]
    await open()
    expect(part('add').props('same')).toBeNull()
  })

  it('shows a trip with its sums, its own place, and new drinks go into it', async () => {
    journal.entries.value = [drink('other', { place: 'Station bar' }), drink('a', { trip: 'Autumn' }), drink('b', { trip: 'Autumn' })]
    route.query = { trip: 'Autumn' }
    await open()
    expect(wrapper.get('h1').text()).toContain('Autumn')
    expect(cards()).toEqual(['a', 'b'])
    expect(part('trip').props('entries')).toHaveLength(2)
    expect(part('add').props('same')).toEqual({ place: null, trip: 'Autumn' })
    await send(['a.jpg'], { keep: false, each: false })
    expect(journal.addPhotos.mock.calls[0][2]).toEqual({ trip: 'Autumn' })
    expect(wrapper.get('[data-testid="journal-export"]').attributes('href')).toBe('http://localhost:8000/journal/export?trip=Autumn')
  })

  it('finds, and says so when nothing is found', async () => {
    journal.entries.value = ['Pils', 'Porter', 'Stout', 'Bock'].map((name) => drink(name, name === 'Pils' ? { drink_again: 'yes', flavours: [{ key: 'orange', strength: null }] } : {}))
    await open()
    await wrapper.get('input').setValue('port')
    await flushPromises()
    expect(cards()).toEqual(['Porter'])
    expect(wrapper.text()).toContain('1 of 4 drinks')
    await wrapper.get('input').setValue('nothing like it')
    await flushPromises()
    expect(wrapper.text()).toContain('No drinks match')
    await wrapper.findAll('button').find((button) => button.text() === 'Clear filters')!.trigger('click')
    expect(cards()).toHaveLength(4)
    for (const [index, value] of ['yes', 'orange'].entries()) {
      const select = wrapper.findAllComponents(SelectStub)[index] as any
      select.vm.$emit('update:modelValue', value)
      await flushPromises()
      expect(cards()).toEqual(['Pils'])
      select.vm.$emit('update:modelValue', 'all')
      await flushPromises()
    }
  })

  it('asks the server again when the connection is back and nothing waits', async () => {
    await open()
    window.dispatchEvent(new Event('online'))
    expect(journal.sync).not.toHaveBeenCalled()
    journal.lastEnd.value = 'offline'
    window.dispatchEvent(new Event('online'))
    expect(journal.sync).toHaveBeenCalledOnce()
    // With something to send, the plugin does it.
    journal.waiting.value = 1
    window.dispatchEvent(new Event('online'))
    expect(journal.sync).toHaveBeenCalledOnce()
    journal.waiting.value = 0
    wrapper.unmount()
    window.dispatchEvent(new Event('online'))
    expect(journal.sync).toHaveBeenCalledOnce()
  })

  it('offers to read the photos of drinks without a name, with an AI and a connection', async () => {
    const photos = (id: string) => [{ id, kind: 'label' as const, thumb: null, problem: null }]
    journal.entries.value = ['a', 'b', 'c'].map((id) => drink(id, { drink_name: null, photos: photos(`${id}1`) }))
    await open()
    const offer = () => wrapper.find('[data-testid="journal-read-unnamed"]')
    expect(offer().exists()).toBe(false)
    ai.enabled.value = true
    ai.readings.value = { a1: {} }
    await flushPromises()
    expect(offer().text()).toBe('Read the photos of 2 drinks without a name')
    ai.connected.value = false
    await flushPromises()
    expect(offer().exists()).toBe(false)
    ai.connected.value = true
    await flushPromises()
    await offer().trigger('click')
    expect(part('many').props('open')).toBe(true)
    part('many').vm.$emit('filled', 2)
    expect(success).toHaveBeenCalledWith('2 drinks filled in.')
    part('many').vm.$emit('choose', 'b')
    await flushPromises()
    expect(part('many').props('open')).toBe(false)
    expect(route.query.entry).toBe('b')
  })

  it('writes the question about a trip into the chat, and sends nothing', async () => {
    ai.enabled.value = true
    journal.entries.value = [drink('a', { trip: 'Autumn' })]
    route.query = { trip: 'Autumn' }
    await open()
    expect(part('trip').props('ai')).toBe(true)
    part('trip').vm.$emit('recipe')
    expect(chat.newChat).toHaveBeenCalledOnce()
    expect(chat.draft.value).toBe('Suggest a recipe based on what I liked on my trip "Autumn". Look in my Tasting Journal.')
    expect(chat.open.value).toBe(true)
  })

  it('warns before the page closes only while something is in its memory alone', async () => {
    await open()
    const leave = () => {
      const event = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(event)
      return event.defaultPrevented
    }
    expect(leave()).toBe(false)
    journal.unsaved.value = [{}]
    await flushPromises()
    expect(leave()).toBe(true)
    journal.unsaved.value = []
    await flushPromises()
    expect(leave()).toBe(false)
  })
})
